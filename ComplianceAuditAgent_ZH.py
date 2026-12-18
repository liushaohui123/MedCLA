import asyncio

import Querys


def query_batch(query_texts: list, model_name: str = None) -> list:
    ""
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    for i in range(5):
        try:
            res = []
            for i in range(len(query_texts) // 10 + 1):
                batch_res = loop.run_until_complete(
                    Querys.async_process_queries(query_texts[i * 10:(i + 1) * 10], model_name))
                res.extend(batch_res)

            return res
        except Exception as e:
            print(e, model_name)
            continue
    return ["connect error", model_name]


import re
import pandas as pd
import json


class ComplianceAuditAgent:
    def __init__(self, audit_prompt_path, restriction_file, model_name, failure_threshold=0.3):
        with open(audit_prompt_path, 'r', encoding='utf-8') as f:
            self.audit_prompt_template = f.read()
        book = pd.ExcelFile(restriction_file)
        sheet = "Restriction" if "Restriction" in book.sheet_names else "Sheet1"
        self.restriction_df = pd.read_excel(restriction_file, sheet_name=sheet)
        self.model_name = model_name
        self.failure_threshold = failure_threshold

    def _get_restriction_info(self, restriction_key):
        name_col = 'restriction' if 'restriction' in self.restriction_df.columns else '功能点名称'
        rule_col = 'executable rules' if 'executable rules' in self.restriction_df.columns else '功能点解释'
        row = self.restriction_df[self.restriction_df[name_col].astype(str).str.strip() == str(restriction_key).strip()]
        if row.empty: return None, None

        keywords = []

        explanation = row[rule_col].values[0]
        return keywords, explanation

    def _normalize_cite_tag(self, tag):
        """Normalize citation tags; invalid tags become a None citation."""
        s = str(tag).strip()

        if re.fullmatch(r"\[片段\s+\d+(?:\s*,\s*\d+)*\]", s):
            return s

        m = re.fullmatch(r"\[segment\s+(\d+(?:\s*,\s*\d+)*)\]", s, re.IGNORECASE)
        if m:
            nums = re.findall(r"\d+", m.group(1))
            return f"[片段 {', '.join(nums)}]"

        return "[片段 None]"

    def _clean_for_compare(self, text):
        if not text: return ""
        return re.sub(r'[^a-zA-Z0-9\u4e00-\u9fa5]', '', str(text)).lower()

    def _extract_numbers(self, text):
        return set(re.findall(r"[-+]?\d*\.\d+|\d+", str(text)))

    def _compress_citations(self, citations_set):
        if not citations_set: return ""
        has_cn = any("片段" in str(c) for c in citations_set)
        tag = "片段" if has_cn else "segment"
        nums, has_none = [], False
        for cite in citations_set:
            s = str(cite)
            n = re.findall(r"\d+", s)
            if n:
                nums.extend(n)
            elif re.search(r"(?:None|Unknown)", s, re.IGNORECASE):
                has_none = True
        if nums:
            return f"[{tag} {', '.join(sorted(set(nums), key=int))}]"
        if has_none:
            return f"[{tag} None]"
        return ""

    def _strip_citations(self, text):
        return re.sub(r"\[(?:片段|segment).*?\]", "", str(text), flags=re.IGNORECASE)

    def _parse_result(self, text, restriction):
        """Parse the Chinese audit conclusion with conservative fallbacks."""
        if not text: return None

        conclusion_pattern = rf"(我们可以得出患者\s*(是|不是)\s*{re.escape(restriction)}\s*患者的结论|结论：(不违规|违规|不符合|符合))"
        match = re.search(conclusion_pattern, text)

        summary_area = ""
        summary_match = re.search(r"(综上所述|总结|综合分析).*", text, re.DOTALL)
        if summary_match:
            summary_area = summary_match.group(0).replace("*", "").replace("[", "")

        if match:

            full_hit = match.group(0)
            if "不是" in full_hit or "不符合" in full_hit or "不违规" in full_hit:
                res = "Non-Compliance"
            else:
                res = "Compliance"
            return {"result": res, "analysis_detail": text.strip()}

        if summary_area:
            negatives = ["无法得出", "无法直接得出", "不能确定", "无法确定", "无法确认", "不是", "不符合", "违规",
                         "不违规"]
            found_neg = any(n in summary_area for n in negatives)

            return {
                "result": "Non-Compliance" if found_neg else "Compliance",
                "analysis_detail": text.strip()
            }

        return None

    def _verify_faithfulness_batch(self, pairs):
        if not pairs: return []
        prompts = [f"[任务] 判断病历原文是否支持推理子句。\n[原文] {e}\n[子句] {c}\n仅回答：'支撑'、'矛盾'或'无关'。"
                   for e, c in pairs]
        return query_batch(prompts, self.model_name)

    def _verify_valid_batch(self, pairs):
        ""
        if not pairs: return []
        prompts = []
        for evidence, conclusion in pairs:
            prompt = f"""[任务] 判断以下医疗摘要中是否包含重要的临床实体（如病史、症状、诊断名称、检查项目和结果、化验指标、手术、治疗经过等）。
[医疗摘要] {conclusion}
[要求] 仅回答：'包含'、'不包含'。"""
            prompts.append(prompt)

        results = query_batch(prompts, self.model_name)
        return results

    def _insert_citations(self, clause, tags):
        if isinstance(tags, str):
            tags = [tags]
        cite_str = self._compress_citations(tags)
        if not cite_str:
            return clause
        punc_match = re.search(r"([.,;，。；!！?？]+)$", clause)
        if punc_match:
            punc = punc_match.group(1)
            body = clause[:-len(punc)].rstrip()
            return f"{body} {cite_str}{punc}"
        return f"{clause.strip()} {cite_str}"

    def _check_completeness_and_repair(self, text, orig_pools):
        ""
        prompt = f"""请从以下文本中提取关键临床事实（如确诊的诊断名称、化验指标、手术/给药日期）。
        摘要内容：{text}
        要求：严格提取原文，不要进行任何修改，仅以 JSON 列表格式输出，例如 ["HbA1c 8.5%", "确诊为2型糖尿病"]。不要输出任何解释说明。"""

        ie_res = query_batch([prompt], self.model_name)[0]
        try:
            assertions = json.loads(re.search(r'\[.*\]', ie_res, re.DOTALL).group())
        except:
            assertions = []

        split_pattern = r"([\n。！!？?；;，]|(?<!\d)\.(?!\d)|(?<=\d)\.(?=\s|$))"
        parts = re.split(split_pattern, text)
        processed_parts = []
        orphan_count = 0
        orphan_assertions = []

        for i in range(0, len(parts), 2):
            clause = parts[i]
            sep = parts[i + 1] if i + 1 < len(parts) else ""
            if not clause.strip():
                processed_parts.append(clause + sep)
                continue

            has_cite = bool(re.search(r"\[(?:片段|segment).*?\]", clause))
            clause_assertions = [a for a in assertions if str(a) in clause]

            if clause_assertions and not has_cite:
                found_strong = found_weak = False
                for a in clause_assertions:
                    clean_a = self._clean_for_compare(a)
                    for pool in orig_pools:
                        if clean_a in pool['clean']:
                            if pool['tag'] == "[片段 None]":
                                found_weak = True
                                break
                            cite_str = self._compress_citations([pool['tag']])
                            if cite_str:
                                clause = clause.strip() + f" {cite_str}"
                                found_strong = True
                                break
                    if found_strong: break

                if found_strong:
                    pass
                elif found_weak:

                    clause = self._insert_citations(clause.strip(), ["[片段 None]"])
                else:
                    clause = self._insert_citations(clause.strip(), ["[片段 None]"])
                    orphan_count += 1
                    orphan_assertions.extend(clause_assertions)

            processed_parts.append(clause + sep)

        score = (len(assertions) - orphan_count) / len(assertions) if assertions else 1.0

        orphan_assertions = list(set(orphan_assertions))
        return "".join(processed_parts), score, len(assertions), orphan_assertions

    def _map_citations_back_comprehensive(self, llm_response, original_abstract):

        cite_regex = r"\[(?:片段|segment).*?\]"
        sent_split = r"([\n。！!？?；;]|(?<!\d)\.(?!\d)|(?<=\d)\.(?=\s|$))"
        orig_sents = re.split(sent_split, original_abstract)
        orig_pools = []

        for i in range(0, len(orig_sents), 2):
            s = orig_sents[i]
            if not s.strip(): continue
            s_clean = re.sub(cite_regex, "", s)
            if not self._clean_for_compare(s_clean): continue
            tags = re.findall(cite_regex, s)
            tag = self._normalize_cite_tag(tags[0]) if tags else "[片段 None]"
            orig_pools.append({
                "tag": tag,
                "clean": self._clean_for_compare(s_clean),
                "nums": self._extract_numbers(s),
                "raw": s
            })

        clause_split = r"([\n。！!？?；;，,]|(?<!\d)\.(?!\d)|(?<=\d)\.(?=\s|$))"
        lines = llm_response.split('\n')
        grounded_lines = []
        nli_queue = []

        for line in lines:
            parts = re.split(clause_split, line)
            line_processed = []
            for j in range(0, len(parts), 2):
                clause = parts[j]
                sep = parts[j + 1] if j + 1 < len(parts) else ""
                if len(clause.strip()) < 4:
                    line_processed.append(clause + sep);
                    continue

                current_cites = set()
                c_clean = self._clean_for_compare(clause)
                c_nums = self._extract_numbers(clause)
                quotes = re.findall(r'[“"‘\'\'](.*?)[”"’\'\']', clause)

                for pool in orig_pools:
                    if any(self._clean_for_compare(q) in pool['clean'] for q in quotes if len(q) > 1):
                        current_cites.add(pool['tag'])
                    # elif c_nums and c_nums.issubset(pool['nums']):
                    elif c_nums and c_nums & pool['nums']:
                        current_cites.add(pool['tag'])
                    # elif len(c_clean) > 8 and (c_clean in pool['clean'] or pool['clean'] in c_clean):
                    elif len(c_clean) > 3 and (c_clean in pool['clean'] or pool['clean'] in c_clean):
                        current_cites.add(pool['tag'])

                if current_cites:
                    cite_str = self._compress_citations(current_cites)
                    line_processed.append(f"{self._strip_citations(clause)} {cite_str}{sep}")
                    for t in current_cites:
                        match_ev = next((p['raw'] for p in orig_pools if p['tag'] == t), "")
                        nli_queue.append(
                            {"ev": match_ev, "cl": clause, "line_idx": len(grounded_lines), "clause_idx": j // 2,
                             "tag": t})
                else:
                    line_processed.append(clause + sep)
            grounded_lines.append(line_processed)

        faith_count = 0
        contradict_count = 0
        if nli_queue:

            nli_results = self._verify_valid_batch([(x['ev'], x['cl']) for x in nli_queue])
            valid_nli_queue = [item for item, res in zip(nli_queue, nli_results) if "不包含" not in res]
            results = self._verify_faithfulness_batch([(x['ev'], x['cl']) for x in valid_nli_queue])
            valid_map = {}
            for item, res in zip(valid_nli_queue, results):
                key = (item['line_idx'], item['clause_idx'])
                if key not in valid_map: valid_map[key] = set()
                if "支撑" in res:
                    valid_map[key].add(item['tag'])
                    faith_count += 1
                elif "矛盾" in res:
                    contradict_count += 1

            for (l_idx, c_idx), tags in valid_map.items():
                raw_c = self._strip_citations(grounded_lines[l_idx][c_idx])
                grounded_lines[l_idx][c_idx] = self._insert_citations(raw_c, tags) if tags else raw_c

        intermediate_text = "\n".join(["".join(l) for l in grounded_lines])

        final_text, comp_score, assertions_num, orphan_assertions = self._check_completeness_and_repair(
            intermediate_text, orig_pools)

        faith_score = faith_count / (faith_count + contradict_count) if (faith_count + contradict_count) > 0 else 1.0
        total_score = faith_score * 0.5 + comp_score * 0.5

        return final_text, {"total_score": total_score, "faithfulness_score": faith_score,
                            "completeness_score": comp_score, "citation_num": faith_count + contradict_count,
                            "assertions_num": assertions_num}, orphan_assertions

    def audit(self, EMR_data, restriction):
        # Phase 3 (A_CR) + Phase 4 (A_TV): reason over the abstract, preserve
        # quoted facts, and iteratively prune unsupported anchors.
        if isinstance(EMR_data, str):
            abstract = EMR_data
            explanation = self._get_restriction_info(restriction)[1] or "无具体标准"
        else:
            explanation = EMR_data["restriction_info"]["criteria"]
            abstract = EMR_data["abstract"].strip()

        base_prompt = self.audit_prompt_template.format(
            restriction=restriction, criteria=explanation, abstract=self._strip_citations(abstract)
        )

        attempts = []
        last_orphan_assertions = []
        last_output_raw = ""

        for attempt in range(3):

            if attempt == 0:
                current_prompt = base_prompt
            else:

                error_tips = ""
                if last_orphan_assertions:
                    assertion_str = "、".join([f"“{a}”" for a in last_orphan_assertions])
                    error_tips = f"\n\n【上一轮修正建议】：\n你在上一轮生成的审核中提及的 {assertion_str} 未能在原始病历信息（即上述摘要）中找到任何对应证据。请在这一轮中：\n1. 如果这些信息确实不存在，请将其从推理过程中删除，不要凭空想象。\n2. 如果你认为病历中有类似信息，请务必严格使用双引号照抄摘要原词。\n\n以下是上一轮生成的带有错误的审核结果，请参考并进行修正：\n{last_output_raw}"

                current_prompt = base_prompt + "\n\n注意：以下是已经生成的一个审核结果，但是存在溯源错误，请对如下审核推理过程进行修改，使其更加符合上述要求，同时解决存在的错误。" + error_tips

            print(f"审核生成尝试 {attempt + 1}/3...")
            raw_output = query_batch([current_prompt], self.model_name)[0]
            if raw_output == "connect error": continue

            final_detail, score, orphan_assertions = self._map_citations_back_comprehensive(raw_output, abstract)

            parsed = self._parse_result(raw_output, restriction)
            if parsed:
                parsed["analysis_detail"] = final_detail
                parsed["score"] = score
                attempts.append(parsed)

                last_orphan_assertions = orphan_assertions
                last_output_raw = raw_output

                if score["total_score"] >= 0.90:
                    print(f"成功 (得分: {score['total_score']:.2f})")
                    return parsed

        if not attempts:
            return {"result": "Error", "analysis_detail": "Failed to parse"}

        best = max(attempts, key=lambda x: x["score"]["total_score"])
        return best
