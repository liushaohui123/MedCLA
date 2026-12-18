import pandas as pd
import re
import json
import asyncio
import Querys
import tqdm


def query_batch(query_texts: list, model_name: str = None) -> list:
    """
    Asynchronously invoke the Large Language Model (LLM) in batches.
    :param query_texts: List of input prompts.
    :param model_name: Name of the target LLM.
    :return: List of model responses.
    """
    loop = asyncio.get_event_loop()
    for i in range(5):
        try:
            res = []
            for j in range(len(query_texts) // 10 + 1):
                batch_texts = query_texts[j * 10:(j + 1) * 10]
                if not batch_texts: continue
                batch_res = loop.run_until_complete(
                    Querys.async_process_queries(batch_texts, model_name))
                res.extend(batch_res)
            return res
        except Exception as e:
            print(f"LLM Error: {e}")
            continue
    return ["connect error"] * len(query_texts)


class ComplianceAuditAgent:
    """
    Compliance Reasoning Agent (A_CR) & Traceability Verification Agent (A_TV)
    Evaluates EMR compliance by integrating executable rules with Evidence-Traceability Abstracts,
    enforcing a strict chain-of-thought (CoT) reasoning process anchored to verified indices.
    """

    def __init__(self, audit_prompt_path, restriction_file, model_name):
        with open(audit_prompt_path, 'r', encoding='utf-8') as f:
            self.audit_prompt_template = f.read()
        self.restriction_df = pd.read_excel(restriction_file, sheet_name="Restriction")
        self.model_name = model_name

    def _get_restriction_info(self, restriction_key):
        """Retrieve pre-constructed executable rules (R_exec)."""
        row = self.restriction_df[self.restriction_df['restriction'] == restriction_key]
        if row.empty: return None
        return row['executable rules'].values[0]

    # ================= Basic Cleaning and Regex Utilities =================
    STOPWORDS = {
        "a", "an", "the",
        "of", "in", "on", "at", "to", "for", "from", "by", "as",
        "and", "or", "but", "if", "then", "than", "so",
        "is", "are", "was", "were", "be", "been", "being",
        "am", "do", "does", "did", "has", "have", "had",
        "it", "its", "this", "that", "these", "those",
        "he", "she", "they", "we", "you", "i",
        "his", "her", "their", "our", "your", "my",
        "with", "without",
        "there", "here",
        "which", "who", "whom", "whose",
        "will", "would", "can", "could", "may", "might", "should",
        "also", "very", "such",
    }
    KEEP_WORDS = {
        "no", "not", "none", "never", "without", "denies", "denied",
        "negative", "absent", "absence", "free", "ruled", "rule",
        "normal", "unremarkable", "non",
    }

    def _clean_for_compare(self, text):
        if not text:
            return ""

        text = str(text)

        # 1. 先按英文词边界剔除停用词（不误伤单词内部）
        def _drop_stopword(m):
            w = m.group(0)
            return "" if w.casefold() in self.STOPWORDS and w.casefold() not in self.KEEP_WORDS else w

        text = re.sub(r"[A-Za-z]+", _drop_stopword, text)

        # 2. 再做原有字符清洗：只保留英文、数字、中文
        return re.sub(r"[^a-zA-Z0-9\u4e00-\u9fa5]", "", text).lower()

    def _extract_numbers(self, text):
        return set(re.findall(r"[-+]?\d*\.\d+|\d+", str(text)))

    def _compress_citations(self, citations_set):
        """Compress multiple segment citations, e.g., [segment 1], [segment 2] -> [segment 1, 2]"""
        if not citations_set: return ""
        indices = []
        tag = "segment"
        for cite in citations_set:
            indices.extend(re.findall(r"\d+", str(cite)))
        if not indices: return ""
        unique_indices = sorted(list(set(indices)), key=int)
        return f"[{tag} {', '.join(unique_indices)}]"

    def _strip_citations(self, text):
        return re.sub(r"\[(?:segment).*?\]", "", str(text), flags=re.IGNORECASE)

    # ================= Compliance Status Parsing =================
    def _parse_result(self, text, restriction):
        """Enhanced parsing logic for English audit results (Extract Compliance Status)"""
        if not text: return None

        # 1. Regex matching for conclusion sentences
        escaped_restriction = re.escape(restriction)
        conclusion_pattern = rf"(we can conclude that the patient\s*(is|is not)\s*{escaped_restriction}\s*patient|Conclusion:\s*(compliant|non-compliant|does not meet|meets))"
        match = re.search(conclusion_pattern, text, re.IGNORECASE)

        # 2. Extract the summary area
        summary_area = ""
        summary_match = re.search(r"(in summary|conclusion|comprehensive analysis).*", text, re.DOTALL | re.IGNORECASE)
        if summary_match:
            summary_area = summary_match.group(0).replace("*", "").replace("[", "")

        # Logic check
        if match:
            # If a clear conclusion sentence is matched
            full_hit = match.group(0).lower()
            if "is not" in full_hit or "does not meet" in full_hit or "non-compliant" in full_hit:
                res = "Non-Compliance"
            else:
                res = "Compliance"
            return {"result": res, "analysis_detail": text.strip()}

        if summary_area:
            # Check for negative terms in the summary area
            negatives = ["cannot conclude", "cannot directly conclude", "cannot determine", "unable to determine",
                         "unable to confirm", "is not", "does not meet", "violation"]
            found_neg = any(n in summary_area.lower() for n in negatives)
            # Assumption: If negative terms appear, default to Non-Compliance for safety
            return {
                "result": "Non-Compliance" if found_neg else "Compliance",
                "analysis_detail": text.strip()
            }

        return None

    def _parse_result_en(self, text, restriction):
        """Enhanced parsing logic for English audit results (Specific phrasing fallback)"""
        escaped_restriction = re.escape(restriction)

        # Extract conclusion part
        conclusion_part = ""
        if "we can conclude that" in text.lower():
            matches = re.findall(r"we can conclude that.+", text, re.DOTALL | re.IGNORECASE)
            conclusion_part = matches[0] if matches else ""
        elif "in summary" in text.lower():
            matches = re.findall(r"in summary.+", text, re.DOTALL | re.IGNORECASE)
            conclusion_part = matches[0] if matches else ""

        if not conclusion_part:
            # Fallback: check for descriptions indicating uncertainty
            if re.search(r"cannot conclude|unable to determine|insufficient", text, re.IGNORECASE):
                return {"result": "Non-Compliance", "analysis_detail": text.strip()}
            return None

        # Match is / is not
        pattern = rf"patient\s+(is|is not)\s+(?:a|an|the)?\s*"
        match = re.search(pattern, conclusion_part, re.IGNORECASE)

        if match:
            status = match.group(1).lower()
            return {
                "result": "Non-Compliance" if "not" in status else "Compliance",
                "analysis_detail": text.strip()
            }

        # Compatibility check: satisfies / does not satisfy
        if re.search(r"satisfies|meets|complies", conclusion_part, re.IGNORECASE):
            return {"result": "Compliance", "analysis_detail": text.strip()}
        if re.search(r"does not satisfy|fails|violate", conclusion_part, re.IGNORECASE):
            return {"result": "Non-Compliance", "analysis_detail": text.strip()}

        return None

    # ================= Tri-axis Verification: Faithfulness & Validity =================
    def _verify_faithfulness_batch(self, pairs):
        """
        Faithfulness verification: NLI Evaluator judges semantic entailment.
        Determines if the raw source segment entails the synthesized CoT clause.
        """
        if not pairs: return []
        prompts = [
            f"[Task] Determine whether the original medical record supports the reasoning clause.\n[Original Text] {e}\n[Clause] {c}\nAnswer only with: 'Entail', 'Contradict', or 'Neutral'."
            for e, c in pairs]
        return query_batch(prompts, self.model_name)

    def _verify_valid_batch(self, pairs):
        """
        Validity verification: Evaluates whether a CoT deduction step contains substantive clinical assertions,
        pruning indices from trivial or empty statements.
        """
        if not pairs: return []
        prompts = []
        for evidence, conclusion in pairs:
            prompt = f"""[Task] Determine whether the following medical abstract contains substantive clinical entities (e.g., medical history, symptoms, diagnoses, examination results, laboratory indicators, surgeries, treatment courses)., etc.).
[Medical Abstract] {conclusion}
[Requirement] Answer only with: 'Contains', 'Does not contain'."""
            prompts.append(prompt)

        results = query_batch(prompts, self.model_name)
        return results

    # ================= Completeness Verification & Missing Anchor Detection =================
    def _insert_citations(self, clause, tags):
        cite_str = self._compress_citations(tags)
        # 2. Identify trailing punctuation
        punc_match = re.search(r"([.,;!?'\"]+)$", clause)

        if punc_match:
            punc = punc_match.group(1)
            # Extract main body before punctuation
            body = clause[:-len(punc)].rstrip()
            # Combine: body + space + citation + punctuation
            return f"{body} {cite_str}{punc}"
        else:
            return clause

    def _check_completeness_and_repair(self, text, orig_pools):
        """
        Completeness verification: Extracts core clinical assertions -> Identifies missing anchors
        -> Retrieves unreferenced orphan assertions (potential reasoning hallucinations).
        Returns: Processed text, completeness score, total assertions, and list of orphan assertions.
        """
        prompt = f"""Extract key clinical facts from the following text (e.g., confirmed diagnoses, laboratory indicators, dates of surgery or medication administration).
        Abstract content: {text}
        Requirement: Strictly extract exact phrases from the original text without any modifications. Output only in a JSON list format, e.g., ["HbA1c 8.5%", "Diagnosed with Type 2 Diabetes"]. Do not include any additional explanations."""

        ie_res = query_batch([prompt], self.model_name)[0]
        try:
            assertions = json.loads(re.search(r'\[.*\]', ie_res, re.DOTALL).group())
        except:
            assertions = []

        split_pattern = r"([\n!?;,]|(?<!\d)\.(?!\d)|(?<=\d)\.(?=\s|$))"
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

            has_cite = bool(re.search(r"\[(?:segment).*?\]", clause))
            clause_assertions = [a for a in assertions if str(a) in clause]

            if clause_assertions and not has_cite:
                found = False
                for a in clause_assertions:
                    clean_a = self._clean_for_compare(a)
                    for pool in orig_pools:
                        if clean_a in pool['clean']:
                            clause = clause.strip() + f" {self._compress_citations([pool['tag']])}"
                            found = True
                            break
                    if found: break

                if not found:
                    tag = "segment"
                    clause = self._insert_citations(clause.strip(), [f"{tag} None"])
                    orphan_count += 1
                    # Record untraceable assertions missing from the Evidence-Traceability Abstract
                    orphan_assertions.extend(clause_assertions)

            processed_parts.append(clause + sep)

        score = (len(assertions) - orphan_count) / len(assertions) if assertions else 1.0
        # Deduplicate
        orphan_assertions = list(set(orphan_assertions))
        return "".join(processed_parts), score, len(assertions), orphan_assertions

    # ================= Unified Tri-axis Validation Pipeline Controller for CoT =================
    def _map_citations_back_comprehensive(self, llm_response, original_abstract):
        # 1. Prepare original evidence pool from A_trace
        cite_regex = r"\[(?:segment).*?\]"
        sent_split = r"([\n!?;]|(?<!\d)\.(?!\d)|(?<=\d)\.(?=\s|$))"
        orig_sents = re.split(sent_split, original_abstract)
        orig_pools = []
        for i in range(0, len(orig_sents), 2):
            s = orig_sents[i]
            if not s.strip(): continue
            if not self._clean_for_compare(re.sub(cite_regex, "", s)): continue
            orig_pools.append({
                "tag": (re.findall(cite_regex, s) or ["segment Unknown"])[0],
                "clean": self._clean_for_compare(re.sub(cite_regex, "", s)),
                "nums": self._extract_numbers(s),
                "raw": s
            })

        # 2. Clause-level three-track matching for CoT deduction steps
        clause_split = r"([\n!?;,]|(?<!\d)\.(?!\d)|(?<=\d)\.(?=\s|$))"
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
                    line_processed.append(clause + sep)
                    continue

                current_cites = set()
                c_clean = self._clean_for_compare(clause)
                c_nums = self._extract_numbers(clause)
                quotes = re.findall(r'[“"‘\'\'](.*?)[”"’\'\']', clause)

                for pool in orig_pools:
                    if any(self._clean_for_compare(q) in pool['clean'] for q in quotes if len(q) > 1):
                        current_cites.add(pool['tag'])
                    elif c_nums and c_nums.issubset(pool['nums']):
                        current_cites.add(pool['tag'])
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

        # 3. Faithfulness & Validity Filtering via NLI Evaluator
        faith_count = 0
        contradict_count = 0
        if nli_queue:
            nli_results = self._verify_valid_batch([(x['ev'], x['cl']) for x in nli_queue])
            valid_nli_queue = [item for item, res in zip(nli_queue, nli_results) if "Does not contain" not in res]

            results = self._verify_faithfulness_batch([(x['ev'], x['cl']) for x in valid_nli_queue])
            valid_map = {}
            for item, res in zip(valid_nli_queue, results):
                key = (item['line_idx'], item['clause_idx'])
                if key not in valid_map: valid_map[key] = set()
                if "Entail" in res:
                    valid_map[key].add(item['tag'])
                    faith_count += 1
                elif "Contradict" in res:
                    contradict_count += 1

            for (l_idx, c_idx), tags in valid_map.items():
                raw_c = self._strip_citations(grounded_lines[l_idx][c_idx])
                grounded_lines[l_idx][c_idx] = self._insert_citations(raw_c, tags) if tags else raw_c

        intermediate_text = "\n".join(["".join(l) for l in grounded_lines])

        # 4. Completeness verification & Retrieval of unreferenced orphan assertions
        final_text, comp_score, assertions_num, orphan_assertions = self._check_completeness_and_repair(
            intermediate_text, orig_pools)

        # Calculate Verification Score S_TV
        faith_score = faith_count / (faith_count + contradict_count) if (faith_count + contradict_count) > 0 else 1.0
        total_score = faith_score * 0.5 + comp_score * 0.5

        return final_text, {"total_score": total_score, "faithfulness_score": faith_score,
                            "completeness_score": comp_score, "citation_num": faith_count,
                            "assertions_num": assertions_num}, orphan_assertions

    # ================= Compliance Reasoning Iteration Loop (Phase 3) =================
    def audit(self, abstract_with_cites, restriction):
        # Phase 3 (A_CR) + Phase 4 (A_TV): generate anchored reasoning, validate
        # it, and use verifier feedback for subsequent attempts.
        """
        Executes the Iterative Generation and Feedback Loop for Compliance Reasoning.
        Dynamically prunes unsupported assertions and enforces strict index pass-through.
        """
        explanation = self._get_restriction_info(restriction)
        if not explanation: return {"result": "Error", "reason": f"Restriction '{restriction}' missing"}
        if abstract_with_cites == "Insufficient evidence found in EMR":
            return {"result": "Non-Compliance", "reason": "No evidence found."}

        # 1. Strip indices from the abstract to prevent context disruption during CoT generation
        clean_abstract = self._strip_citations(abstract_with_cites)

        base_prompt = self.audit_prompt_template.format(
            restriction=restriction, criteria=explanation, abstract=clean_abstract
        )

        attempts = []
        last_orphan_assertions = []
        last_output_raw = ""

        # N=3 Iterative Feedback Optimization
        for attempt in range(3):
            if attempt == 0:
                current_prompt = base_prompt
            else:
                # Dynamic generation of semantic error feedback F_cot^(t-1)
                error_tips = ""
                if last_orphan_assertions:
                    assertion_str = ", ".join([f"'{a}'" for a in last_orphan_assertions])
                    error_tips = (
                        f"\n\nIn the [previous_audit_detail] you generated, the mentioned {assertion_str} could not find any corresponding evidence in the original [Abstract] information. Please address the following in this round: "
                        f"\n1. If this information does not exist, remove it from the reasoning process—do not fabricate details."
                        f"\n2. If you believe similar information exists in the [Abstract], ensure that you strictly use double quotation marks to quote the exact words from the [Abstract]."
                        f"\n\nBelow is the previously generated audit result containing errors:\n{last_output_raw}")

                current_prompt = base_prompt + "\n\n[Note]: Below is the previous audit result that contains traceability errors. Please modify the reasoning process to better align with the described requirements and fix identified errors.\n\n" + error_tips

            print(f"Compliance CoT generation attempt {attempt + 1}/3...")
            raw_output = query_batch([current_prompt], self.model_name)[0]
            if raw_output == "connect error": continue

            # Execute comprehensive Traceability Verification pipeline
            final_detail, score, orphan_assertions = self._map_citations_back_comprehensive(raw_output,
                                                                                            abstract_with_cites)

            # Extract Compliance Status from the refined CoT C^(t)
            parsed = self._parse_result(raw_output, restriction) or self._parse_result_en(raw_output, restriction)
            if parsed:
                parsed["analysis_detail"] = final_detail
                parsed["score"] = score
                attempts.append(parsed)

                # Record states for subsequent feedback iterations
                last_orphan_assertions = orphan_assertions
                last_output_raw = raw_output

                # Early stopping condition if S_TV satisfies the high-confidence threshold to accelerate the execution
                if score["total_score"] >= 0.90:
                    print(f"Success! Traceability verified (S_TV Score: {score['total_score']:.2f})")
                    return parsed

        if not attempts:
            return {"result": "Error", "analysis_detail": "Failed to parse"}

        # Retain the Evidence-Traceability CoT version C* that maximizes the verification score
        best = max(attempts, key=lambda x: x["score"]["total_score"])
        return best


