import re
import json
import hashlib
import unicodedata
from evidence_utils import mark_negated_sentences
import pandas as pd
from GenerateAbstractAgent_ZH import GenerateAbstractAgent
from ComplianceAuditAgent_ZH import ComplianceAuditAgent
import emr_to_str


class MedCLA:
    ""

    def __init__(
            self,
            restriction_file="resource/NRDL-zh.xlsx",
            abstract_summary_prompt_file="resource/summary_abstract_grounded4.txt",
            audit_prompt_path="resource/audit_prompt.txt",
            model_name="Qwen2.5-7b-instruct"
    ):
        ""
        self.model_name = model_name

        book = pd.ExcelFile(restriction_file)
        restriction_sheet = "Restriction" if "Restriction" in book.sheet_names else "Sheet1"
        self.restriction_df = pd.read_excel(restriction_file, sheet_name=restriction_sheet)
        medicine_sheet = "Medicine" if "Medicine" in book.sheet_names else None
        self.medicine_df = pd.read_excel(restriction_file,
                                         sheet_name=medicine_sheet) if medicine_sheet else pd.DataFrame()

        self.abstract_agent = GenerateAbstractAgent(
            restriction_file=restriction_file,
            abstract_summary_prompt_file=abstract_summary_prompt_file,
            model_name=model_name,
        )
        self.audit_agent = ComplianceAuditAgent(
            audit_prompt_path=audit_prompt_path,
            restriction_file=restriction_file,
            model_name=model_name,
        )

    def _get_restriction_info(self, restriction_key):
        ""
        name_col = "restriction" if "restriction" in self.restriction_df.columns else "限制条件名称"
        rule_col = "executable rules" if "executable rules" in self.restriction_df.columns else "限制条件-可执行规则"
        keyword_col = "keywords" if "keywords" in self.restriction_df.columns else "相关关键词"
        row = self.restriction_df[self.restriction_df[name_col].astype(str).str.strip() == str(restriction_key).strip()]
        if row.empty:
            return None, None, []

        restriction_name = row[name_col].values[0]
        executable_rule = row[rule_col].values[0]

        keywords_raw = str(row[keyword_col].values[0])
        keywords = [
            k.strip()
            for k in re.split(r"[，,；;、\s]+", keywords_raw)
            if k.strip()
        ]
        llm_rules = str(row["rules"].values[0])
        return restriction_name, executable_rule, keywords, llm_rules

    def _retrieve_evidence(self, emr_text, keywords, llm_rules=None):
        # Phase 2 source extraction: retain matching lines plus local context;
        # normalization and hashing below keep the anchor set stable.
        ""
        if not emr_text or not keywords:
            return ""

        lines = emr_text.split("\n")
        lines = [line.strip() for line in lines]

        keep_indices = set()

        for idx, line in enumerate(lines):
            if not line:
                continue

            for span in re.finditer(llm_rules, line) if llm_rules else []:
                if span:

                    for offset in [-1, 0, 1]:
                        target_idx = idx + offset
                        if 0 <= target_idx < len(lines):
                            keep_indices.add(target_idx)
                    break

            for kw in keywords:
                if kw and kw in line:

                    for offset in [-1, 0, 1]:
                        target_idx = idx + offset
                        if 0 <= target_idx < len(lines):
                            keep_indices.add(target_idx)
                    break

        evidence_lines = []
        seen_hashes = set()
        for idx in sorted(keep_indices):
            if not lines[idx]:
                continue
            line = unicodedata.normalize("NFKC", lines[idx])
            line = re.sub(r"[\r\n\t ]+", " ", line).strip()
            # Mark only sentences containing both a restriction keyword and a
            # negation cue; unrelated context sentences stay unmarked.
            line = mark_negated_sentences(
                line, self._contains_negation, "[包含阴性描述]", keywords)
            digest = hashlib.sha256(self._normalize_evidence(line).encode("utf-8")).hexdigest()
            if digest not in seen_hashes:
                seen_hashes.add(digest)
                evidence_lines.append(line)

        return "\n".join(evidence_lines)

    @staticmethod
    def _normalize_evidence(text):
        text = unicodedata.normalize("NFKC", str(text))
        text = re.sub(r"\s+", " ", text)
        return text.strip()

    @classmethod
    def _contains_negation(cls, text):
        # Chinese clinical negation cues plus common English cues in imported EMR.
        cues = ("无", "未见", "未发现", "否认", "否定", "排除", "未提示", "未检出", "正常", "阴性", "鉴别", "风险提示",
                "no", "not", "without", "denies", "negative", "absent", "ruled out")
        value = cls._normalize_evidence(text).casefold()
        return any(cue.casefold() in value for cue in cues)

    def _medicine_info(self, medicine):
        if isinstance(medicine, dict):
            return dict(medicine)
        if self.medicine_df.empty:
            raise KeyError("Medicine sheet is unavailable")
        col = "Drug Name"
        rows = self.medicine_df[self.medicine_df[col].astype(str).str.strip() == str(medicine).strip()]
        if rows.empty:
            raise KeyError(f"药品未在 Medicine sheet 中找到: {medicine}")
        return rows.iloc[0].where(pd.notna(rows.iloc[0]), "").to_dict()

    @staticmethod
    def _split_logic(logic):
        return [x.strip() for x in re.split(r"[∨∪∧∩]", str(logic or ""), flags=re.I) if x.strip()]

    def audit_medicine(self, EMR, medicine):
        # Medicine-level aggregation happens after every restriction audit;
        # the workbook's Restriction logic is the source of truth.
        info = self._medicine_info(medicine)
        restrictions = self._split_logic(info.get("Restriction logic", ""))
        audited = {r: self.audit_restriction(EMR, r) for r in restrictions}
        expression = str(info.get("Restriction logic", "") or "").replace("∨", " or ").replace("∪", " or ").replace("∧",
                                                                                                                    " and ").replace(
            "∩", " and ")
        for r in sorted(audited, key=len, reverse=True):
            expression = expression.replace(r, "True" if audited[r].get("audit_result") == "Compliance" else "False")
        try:
            decision = bool(eval(expression, {"__builtins__": None}, {}))
            final = {"is_compliant": decision, "decision_label": "合规" if decision else "违规",
                     "logic_evaluated": expression}
        except Exception as exc:
            final = {"is_compliant": False, "decision_label": "逻辑解析错误", "logic_evaluated": expression,
                     "error": str(exc)}
        return {"medicine": info.get("Drug Name", medicine), "drug_info": info, "restrictions": audited,
                "final_medicine_audit": final}

    def _generate_abstract(self, evidence_text, restriction):
        # Phase 2 A_EA hand-off. The abstract agent owns iterative generation
        # and traceability verification for the extracted evidence.
        ""
        return self.abstract_agent.generate(evidence_text, restriction)

    def _audit_abstract(self, abstract, restriction):
        # Phase 3/4 A_CR + A_TV hand-off for anchored reasoning and verification.
        ""
        return self.audit_agent.audit(abstract, restriction)

    def audit_restriction(self, origin_emr, restriction):
        ""

        restriction_name, executable_rule, keywords, llm_rules = self._get_restriction_info(restriction)
        if restriction_name is None:
            return {
                "restriction": restriction,
                "error": f"Restriction {restriction} not found in Excel",
            }

        if isinstance(origin_emr, str):
            emr_text = origin_emr
        else:
            content_list = emr_to_str.get_content_list(origin_emr)
            emr_text = "\n".join(content_list)

        evidence_text = self._retrieve_evidence(emr_text, keywords, llm_rules)

        if not evidence_text.strip():
            return {
                "restriction": restriction,
                "restriction_info": {
                    "criteria": executable_rule,
                    "keywords": keywords,
                },
                "evidence": "",
                "evidence_map": {},
                "abstract": "无证据",
                "abstract_score": {},
                "audit_result": "Non-Compliance",
                "audit_detail": "依据病历信息无法提取到支持该功能点的有效证据。",
                "audit_score": {"total_score": 0},
            }

        abstract_input = {
            "evidence": evidence_text,
            "restriction_info": {
                "criteria": executable_rule,
                "restriction": restriction_name,
            },
        }

        evidence_map, abstract, abstract_score = self._generate_abstract(
            abstract_input, restriction
        )

        audit_input = {
            "abstract": abstract,
            "restriction_info": {
                "criteria": executable_rule,
            },
        }
        audit_decision = self._audit_abstract(audit_input, restriction)

        return {
            "restriction": restriction,
            "restriction_info": {
                "criteria": executable_rule,
                "keywords": keywords,
                "restriction_name": restriction_name,
            },
            "evidence": evidence_text,
            "evidence_map": evidence_map,
            "abstract": abstract,
            "abstract_score": abstract_score,
            "audit_result": audit_decision.get("result", "Error"),
            "audit_detail": audit_decision.get("analysis_detail", ""),
            "audit_score": audit_decision.get("score", {}),
        }


def audit_restriction(EMR, restriction, **kwargs):
    """Audit one restriction using the default NRDL workbook."""
    return MedCLA(**kwargs).audit_restriction(EMR, restriction)


def audit_medicine(EMR, medicine, **kwargs):
    """Audit all medicine restrictions and evaluate Medicine.Restriction logic."""
    return MedCLA(**kwargs).audit_medicine(EMR, medicine)


if __name__ == "__main__":

    model_name = "Qwen2.5-7b-instruct"
    # model_name = "Qwen3-8B"
    # model_name = "Llama-3.1-8B-Instruct"
    agent = MedCLA(
        restriction_file="resource/NRDL-zh.xlsx",
        abstract_summary_prompt_file="resource/summary_abstract_grounded4.txt",
        audit_prompt_path="resource/audit_prompt.txt",
        model_name=model_name
    )

    data = json.load(open("data/example_ZH.json", encoding="utf-8"))
    for medicine, cases in data.items():
        for case in cases:
            res = agent.audit_medicine(case, medicine)
            print(json.dumps(res, ensure_ascii=False, indent=2))
