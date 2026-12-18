import os.path

import pandas as pd
import re
import json

import Querys


def query_batch(query_texts: list, model_name: str = None) -> list:
    import asyncio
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
            print(f"LLM Error: {e}")
            print(query_texts[i * 10:(i + 1) * 10])
            continue
    return ["connect error"] * len(query_texts)


class GenerateAbstractAgent:
    def __init__(self, restriction_file, abstract_summary_prompt_file, model_name, failure_threshold=0.2):
        book = pd.ExcelFile(restriction_file)
        sheet = "Restriction" if "Restriction" in book.sheet_names else "Sheet1"
        self.restriction_df = pd.read_excel(restriction_file, sheet_name=sheet)
        self.model_name = model_name
        self.failure_threshold = failure_threshold
        with open(abstract_summary_prompt_file, 'r', encoding='utf-8') as f:
            self.prompt_template = f.read()

    def _get_restriction_info(self, restriction_key):
        name_col = 'restriction' if 'restriction' in self.restriction_df.columns else '功能点名称'
        rule_col = 'executable rules' if 'executable rules' in self.restriction_df.columns else '功能点解释'
        row = self.restriction_df[self.restriction_df[name_col].astype(str).str.strip() == str(restriction_key).strip()]
        if row.empty: return None, None
        keywords = []
        explanation = row[rule_col].values[0]
        return keywords, explanation

    def _clean_for_compare(self, text):
        if not text: return ""
        return re.sub(r'[^a-zA-Z0-9\u4e00-\u9fa5]', '', str(text)).lower()

    def _extract_numbers(self, text):
        return set(re.findall(r"[-+]?\d*\.\d+|\d+", str(text)))

    def _compress_citations(self, citations_set):
        if not citations_set: return ""
        indices = []
        tag = "片段" if any("片段" in str(cite) for cite in citations_set) else "segment"
        for cite in citations_set:
            indices.extend(re.findall(r"\d+", str(cite)))
        if not indices: return ""
        unique_indices = sorted(list(set(indices)), key=int)
        return f"[{tag} {', '.join(unique_indices)}]"

    def _verify_faithfulness_batch(self, pairs):
        ""
        if not pairs: return []
        prompts = []
        for evidence, conclusion in pairs:
            prompt = f"""[任务] 判断"病历原文"是否在逻辑上完全支撑"摘要结论"。
[病历原文] {evidence}
[摘要结论] {conclusion}
[要求] 仅回答：'支撑'、'矛盾' 或 '无关'。"""
            prompts.append(prompt)

        results = query_batch(prompts, self.model_name)
        return results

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

    def _check_completeness_and_repair(self, abstract, evidence_map):
        ""

        prompt = f"""请从以下摘要内容中提取关键临床事实（如诊断名称、化验指标、手术/给药日期）。
        摘要内容：{abstract}
        要求：严格提取原文，不要进行任何修改，仅以 JSON 列表格式输出，例如 ["HbA1c 8.5%", "确诊为2型糖尿病"]。不要输出任何解释说明。"""

        ie_res = query_batch([prompt], self.model_name)[0]
        try:

            json_str = re.search(r'\[.*\]', ie_res, re.DOTALL).group()
            assertions = json.loads(json_str)
        except:
            assertions = []

        tag = "片段" if any("片段" in str(k) for k in evidence_map.keys()) else "segment"
        none_tag = f"[{tag} None]"

        split_pattern = r"([\n。！!？?；;])"
        parts = re.split(split_pattern, abstract)

        repaired_parts = []
        total_assertions = len(assertions)
        orphan_count = 0
        orphan_assertions = []

        for i in range(0, len(parts), 2):
            sent_content = parts[i]
            separator = parts[i + 1] if i + 1 < len(parts) else ""

            if not sent_content.strip():
                repaired_parts.append(sent_content + separator)
                continue

            has_citation = bool(re.search(r"\[(?:片段|segment).*?\]", sent_content))

            contained_assertions = [a for a in assertions if str(a) in sent_content]

            if contained_assertions:
                if not has_citation:

                    found_match = False
                    for assertion in contained_assertions:
                        clean_a = self._clean_for_compare(assertion)
                        for idx, ev_content in evidence_map.items():
                            if clean_a in self._clean_for_compare(ev_content):
                                sent_content = sent_content.strip() + f" [{idx}]"
                                found_match = True
                                break
                        if found_match: break

                    if not found_match:
                        sent_content = sent_content.strip() + f" {none_tag}"
                        orphan_count += len(contained_assertions)

                        orphan_assertions.extend(contained_assertions)
                else:

                    pass

            repaired_parts.append(sent_content + separator)

        completeness_score = (total_assertions - orphan_count) / total_assertions if total_assertions > 0 else 1.0

        repaired_abstract = "".join(repaired_parts)

        orphan_assertions = list(set(orphan_assertions))
        return repaired_abstract, completeness_score, total_assertions, orphan_assertions

    def verify_grounding_comprehensive(self, abstract, evidence_map):
        ""

        split_pattern = r"([\n。！!？?；;]|(?<!\d)\.(?!\d)|(?<=\d)\.(?=\s|$))"
        parts = re.split(split_pattern, abstract)
        processed_parts = parts[:]

        nli_queue = []

        for i in range(0, len(parts), 2):
            unit_text = parts[i]
            if not unit_text or not unit_text.strip(): continue

            unit_citations = set()
            clean_unit = self._clean_for_compare(unit_text)
            unit_nums = self._extract_numbers(unit_text)
            quotes = re.findall(r'[“"‘\'\'](.*?)[”"’\'\']', unit_text)

            for tag, content in evidence_map.items():
                ev_clean = self._clean_for_compare(content)
                ev_nums = self._extract_numbers(content)

                if any(self._clean_for_compare(q) in ev_clean for q in quotes if len(q) > 1):
                    unit_citations.add(tag)
                elif len(clean_unit) > 8 and (clean_unit in ev_clean or ev_clean in clean_unit):
                    unit_citations.add(tag)
                elif unit_nums and unit_nums.issubset(ev_nums):
                    unit_citations.add(tag)

            if unit_citations:
                for cite_tag in unit_citations:
                    nli_queue.append({
                        "evidence": evidence_map[cite_tag],
                        "conclusion": re.sub(r"\[.*?\]", "", unit_text).strip(),
                        "part_idx": i,
                        "tag": cite_tag
                    })

        faithfulness_score = 1.0
        faith_count = 0
        if nli_queue:
            nli_results = self._verify_valid_batch([(x['evidence'], x['conclusion']) for x in nli_queue])
            valid_nli_queue = []
            for i, (item, result) in enumerate(zip(nli_queue, nli_results)):
                if "不包含" not in result:
                    valid_nli_queue.append(item)

            nli_results = self._verify_faithfulness_batch([(x['evidence'], x['conclusion']) for x in valid_nli_queue])

            valid_cites_per_part = {}  # {part_idx: set(tags)}
            contradict_count = 0

            for item, result in zip(valid_nli_queue, nli_results):
                idx = item['part_idx']
                if idx not in valid_cites_per_part: valid_cites_per_part[idx] = set()

                if "支撑" in result:
                    valid_cites_per_part[idx].add(item['tag'])
                    faith_count += 1
                elif "矛盾" in result:
                    contradict_count += 1

            for i, processed_part in enumerate(processed_parts):
                processed_parts[i] = re.sub(r",", "，", processed_part)

            for idx, tags in valid_cites_per_part.items():
                clean_line = re.sub(r"\[(?:片段|segment).*?\]", "", processed_parts[idx]).strip()
                clean_line = re.sub(r",", "，", clean_line)
                if tags:
                    processed_parts[idx] = f"{clean_line} {self._compress_citations(tags)}"
                else:
                    processed_parts[idx] = clean_line

            faithfulness_score = faith_count / (faith_count + contradict_count) if (
                                                                                               faith_count + contradict_count) > 0 else 1.0

        base_abstract = "".join(processed_parts)

        final_abstract, completeness_score, assertions_num, orphan_assertions = self._check_completeness_and_repair(
            base_abstract, evidence_map)

        total_score = (faithfulness_score * 0.5) + (completeness_score * 0.5)

        return final_abstract, {
            "total_score": total_score,
            "faithfulness_score": faithfulness_score,
            "completeness_score": completeness_score,
            "citation_num": faith_count,
            "assertions_num": assertions_num
        }, orphan_assertions

    def generate(self, EMR, restriction):
        # Phase 2 (A_EA): extract restriction-related spans and iteratively
        # produce an Evidence-Traceability Abstract.
        tag = "片段"
        if isinstance(EMR, str):
            search_keys, explanation = self._get_restriction_info(restriction)
            evidence = EMR
            if not explanation:
                return {}, "Abstract Generate Error", {}
        else:
            evidence = EMR["evidence"].strip()
            explanation = EMR["restriction_info"]["criteria"]
        explanation = re.sub("如果满足.+", "", explanation)

        evidence_map = {}
        for idx, frag in enumerate(re.split("\n", evidence)):
            if frag.strip():
                evidence_map[f"{tag} {idx + 1}"] = frag

        if not evidence_map:
            return "无证据", "证据不足", "无法提取证据"

        evidence_input_text = "\n".join([f"[{k}] {v}" for k, v in evidence_map.items()])

        base_prompt = self.prompt_template.format(criteria=explanation, EMR=evidence_input_text[:30960])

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
                    error_tips = f"\n\n【上一轮修正建议】：\n你在上一轮生成的摘要中提及的 {assertion_str} 未能在原始病历信息（即上述证据）中找到任何对应证据。请在这一轮中：\n1. 如果这些信息确实不存在，请将其从摘要中删除，不要凭空想象。\n2. 如果你认为病历中有类似信息，请务必严格使用双引号照抄证据原词。\n\n以下是上一轮生成的带有错误的摘要，请参考并进行修正：\n{last_output_raw}"

                current_prompt = base_prompt + "\n\n注意：以下是已经生成的一个摘要结果，但是存在溯源错误，请对如下摘要内容进行修改，使其更加符合上述要求，同时解决存在的错误。" + error_tips

            print(f"正在生成并校验摘要, 尝试 {attempt + 1}/3...")
            # The verifier feedback is carried into the next attempt, preserving
            # the paper's dynamic self-correction loop.
            raw_abstract = query_batch([current_prompt], self.model_name)[0][:3000]

            if raw_abstract == "connect error": continue

            final_res, score, orphan_assertions = self.verify_grounding_comprehensive(raw_abstract, evidence_map)

            attempts.append({"abstract": final_res, "score": score})

            last_orphan_assertions = orphan_assertions
            last_output_raw = raw_abstract

            if score['total_score'] >= 0.90:
                print(
                    f"成功 (校验总分: {score['total_score']:.2f}，真实性：{score['faithfulness_score']:.2f} {score['citation_num']}，完整性：{score['completeness_score']:.2f} {score['assertions_num']})")
                return evidence_map, final_res, score

        if not attempts:
            print(current_prompt)
            return evidence_map, "Abstract Generate Error", {}

        best_attempt = max(attempts, key=lambda x: x['score']['total_score'])
        print(
            f"已达最大尝试次数。返回最优结果 (总分: {best_attempt['score']['total_score']:.2f}, 真实性：{best_attempt['score']['faithfulness_score']:.2f} {best_attempt['score']['citation_num']}，完整性：{best_attempt['score']['completeness_score']:.2f} {best_attempt['score']['assertions_num']})")
        return evidence_map, best_attempt['abstract'], best_attempt['score']
