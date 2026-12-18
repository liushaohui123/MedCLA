"""English MedCLA pipeline.

The module connects the evidence abstraction and compliance audit agents and
provides restriction-level and medicine-level audit APIs.
"""
import re
from typing import Any, Dict, Iterable, List, Optional

import pandas as pd

class MedCLA:
    """Run evidence generation, restriction auditing, and medicine aggregation."""

    def __init__(self, restriction_file: str = "resource/PA-mimic.xlsx",
                 abstract_summary_prompt_file: str = "resource/summary_abstract_grounded4_en.txt",
                 audit_prompt_path: str = "resource/audit_prompt_en.txt",
                 model_name: str = "Qwen2.5-7b-instruct"):
        self.restriction_file = restriction_file
        self.model_name = model_name
        # Import lazily so the medicine-logic utilities remain usable in
        # environments where the optional LLM client is not installed.
        from GenerateAbstractAgent_EN import GenerateAbstractAgent
        from ComplianceAuditAgent_EN import ComplianceAuditAgent
        self.medicine_df = pd.read_excel(restriction_file, sheet_name="Medicine")
        self.abstract_agent = GenerateAbstractAgent(
            restriction_file, abstract_summary_prompt_file, model_name)
        self.audit_agent = ComplianceAuditAgent(
            audit_prompt_path, restriction_file, model_name)

    @staticmethod
    def _as_agent_emr(emr: Any) -> Any:
        """Convert plain text or common note formats to the agent's input format."""
        if isinstance(emr, str):
            return {"notes": [{"text": emr}]}
        return emr

    def _medicine_info(self, medicine: Any) -> Dict[str, Any]:
        if isinstance(medicine, dict):
            return dict(medicine)
        name = str(medicine).strip()
        rows = self.medicine_df[self.medicine_df["Drug Name"].astype(str).str.strip() == name]
        if rows.empty:
            # Case-insensitive fallback is useful for prescription spelling variants.
            rows = self.medicine_df[self.medicine_df["Drug Name"].astype(str).str.lower().str.strip() == name.lower()]
        if rows.empty:
            raise KeyError(f"Medicine not found in Medicine sheet: {medicine}")
        return rows.iloc[0].where(pd.notna(rows.iloc[0]), "").to_dict()

    @staticmethod
    def _restrictions_from_logic(logic: Any) -> List[str]:
        text = "" if logic is None else str(logic)
        # Logic cells use ∨/∧.  Newlines and accidental repeated separators are tolerated.
        parts = re.split(r"[∨∧]", text, flags=re.I)
        return [p.strip() for p in parts if p and p.strip()]

    def audit_restriction(self, EMR: Any, restriction: str) -> Dict[str, Any]:
        """Audit one restriction using GenerateAbstractAgent_EN then ComplianceAuditAgent_EN."""
        restriction = str(restriction).strip()
        emr = self._as_agent_emr(EMR)
        evidence, abstract, generation_report = self.abstract_agent.generate(emr, restriction)
        search_keys, explanation = self.abstract_agent.get_restriction_info(restriction)

        result: Dict[str, Any] = {
            "restriction": restriction,
            "restriction_info": {
               "criteria": explanation,
                "keywords": search_keys,
                "restriction_name": restriction
            },
            "evidence": evidence,
            "abstract": abstract,
            "generate_report": generation_report,
        }
        if not abstract or "insufficient evidence" in str(abstract).lower() or "generation failed" in str(abstract).lower():
            result.update({"audit_result": "Non-Compliance", "audit_detail": "Insufficient evidence"})
            return result
        try:
            decision = self.audit_agent.audit(abstract, restriction) or {}
            result.update({"audit_result": decision.get("result", "Error"),
                           "audit_detail": decision.get("analysis_detail", ""),
                           "audit_score": decision.get("score", {})})
        except Exception as exc:
            result.update({"audit_result": "Error", "audit_detail": str(exc)})
        return result

    def audit_medicine(self, EMR: Any, medicine: Any) -> Dict[str, Any]:
        """Audit every restriction for a medicine and evaluate its Medicine-sheet logic."""
        info = self._medicine_info(medicine)
        restrictions = self._restrictions_from_logic(info.get("Restriction logic", ""))
        audited = {}

        for restriction in restrictions:
            audited[restriction] = self.audit_restriction(EMR, restriction)
        raw_logic = str(info.get("Restriction logic", "") or "")
        expression = raw_logic.replace("∨", " or ").replace("∧", " and ")
        expression = re.sub(r"\s+(OR|AND)\s+", lambda m: " " + m.group(1).lower() + " ", expression, flags=re.I)
        # Replace longer names first so one restriction cannot alter another name.
        evaluated = expression
        for name in sorted(audited, key=len, reverse=True):
            value = "True" if audited[name].get("audit_result") == "Compliance" else "False"
            evaluated = evaluated.replace(name, value)
        final = {"is_compliant": False, "decision_label": "逻辑解析错误", "logic_evaluated": evaluated}
        if not restrictions:
            final = {"is_compliant": False, "decision_label": "逻辑解析错误", "error": "Medicine has no restrictions"}
        else:
            try:
                value = bool(eval(evaluated, {"__builtins__": None}, {}))
                final = {"is_compliant": value, "decision_label": "Compliant" if value else "Non-Compliant",
                         "logic_evaluated": evaluated}
            except Exception as exc:
                final["error"] = str(exc)
        return {"medicine": info.get("Drug Name", medicine), "drug_info": info,
                "restrictions": audited, "final_medicine_audit": final}

if __name__ == "__main__":
    import json
    import sys
    data = json.load(open("data/example_EN.json", encoding="utf-8"))
    pipeline = MedCLA(model_name="Qwen2.5-7b-instruct")
    # pipeline = MedCLA(model_name="Llama-3.1-8B-Instruct")
    for medicine, cases in data.items():
        for case in cases:
            res = pipeline.audit_medicine(case, medicine)
            print(json.dumps(res,ensure_ascii=False,indent=2))
