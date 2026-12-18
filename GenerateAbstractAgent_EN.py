import pandas as pd
import re
import json
import asyncio
import hashlib
import unicodedata
from evidence_utils import split_sentences, mark_negated_sentences
import Querys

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


class GenerateAbstractAgent:
    """
    Evidence Abstraction Agent (A_EA)
    Distills lengthy records into concise, citation-backed Evidence-Traceability Abstracts.
    """
    # Kept deliberately conservative: these cues indicate that the span
    # contains a negated clinical assertion and should remain evidence.
    NEGATION_CUES = (
        "no", "not", "none", "never", "without", "denies", "denied",
        "negative for", "free of", "absent", "absence of", "ruled out",
        "rule out", "unremarkable", "normal", "non-smoker",
    )

    def __init__(self, restriction_file, abstract_summary_prompt_file, model_name):
        self.restriction_df = pd.read_excel(restriction_file, sheet_name="Restriction")
        self.model_name = model_name
        with open(abstract_summary_prompt_file, 'r', encoding='utf-8') as f:
            self.prompt_template = f.read()

    def get_restriction_info(self, restriction_key):
        row = self.restriction_df[self.restriction_df['restriction'] == restriction_key]
        if row.empty: return None, None
        keywords = [k.strip() for k in re.split(r'[，,；;]', str(row['keywords'].values[0])) if k.strip()]
        explanation = row['executable rules'].values[0]
        return keywords, explanation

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
        return set(re.findall(r"[-+]?\d*\.\d+|\d+", text))

    def _quote_matches_pool(self, quote, pool):
        """Match exact quotes or concise quoted phrases in a source sentence."""
        quote_clean = self._clean_for_compare(quote)
        if len(quote_clean) > 1 and quote_clean in pool["clean"]:
            return True
        tokens = re.findall(r"[a-z0-9]+", str(quote).lower())
        if len(tokens) < 2:
            return False
        # Concise quotes may combine facts from neighboring extracted spans.
        # Accept a source pool when it contains at least two quote tokens and
        # covers a meaningful fraction of the quote.
        overlap = sum(token in pool["clean"] for token in tokens)
        return overlap >= 2 and overlap / len(tokens) >= 0.40

    def _compress_citations(self, citations_set):
        """Compress multiple segment citations, e.g., [Segment 1], [Segment 2] -> [Segment 1, 2]"""
        if not citations_set: return ""
        indices = []
        tag = "segment"
        for cite in citations_set:
            if "片段" in cite: tag = "片段"
            indices.extend(re.findall(r"\d+", cite))
        if not indices: return ""
        unique_indices = sorted(list(set(indices)), key=int)
        return f"[{tag} {', '.join(unique_indices)}]"

    def _strip_citations(self, text):
        return re.sub(r"\[(?:segment|片段).*?\]", "", str(text), flags=re.IGNORECASE)

    def _insert_citations(self, clause, tags):
        cite_str = self._compress_citations(tags)
        punc_match = re.search(r"([.,;!?'\"]+)$", clause)

        if punc_match:
            punc = punc_match.group(1)
            body = clause[:-len(punc)].rstrip()
            return f"{body} {cite_str}{punc}"
        else:
            return f"{clause.strip()} {cite_str}"

    # ================= Tri-axis Verification: Faithfulness & Validity =================
    def _verify_faithfulness_batch(self, pairs):
        """
        Faithfulness verification: NLI Evaluator judges semantic entailment.
        Determines if the raw source segment entails the synthesized claim.
        """
        if not pairs: return []
        prompts = [
            f"[Task] Determine whether the original medical record supports the generated clause.\n[Original Text] {e}\n[Clause] {c}\nAnswer only with: 'Entail', 'Contradict', or 'Neutral'."
            for e, c in pairs]
        return query_batch(prompts, self.model_name)

    def _verify_valid_batch(self, pairs):
        """
        Validity verification: Evaluates whether a sentence contains substantive clinical assertions.
        """
        if not pairs: return []
        prompts = []
        for evidence, conclusion in pairs:
            prompt = f"""[Task] Determine whether the following medical abstract contains important clinical entities (e.g., mmedical history, symptoms, diagnoses, examination results, laboratory indicators, surgeries, treatment courses, etc.).
[Medical Abstract] {conclusion}
[Requirement] Answer only with: 'Contains', 'Does not contain'."""
            prompts.append(prompt)
        return query_batch(prompts, self.model_name)

    # ================= Completeness Verification & Missing Anchor Detection =================
    def _check_completeness_and_repair(self, text, orig_pools):
        """
        Completeness verification: Extracts core clinical assertions using LLM -> Reverses match with evidence pools ->
        Identifies missing anchors (Orphan Assertions) representing potential hallucinations.
        """
        prompt = f"""Extract key clinical facts from the following text (e.g., confirmed diagnoses, laboratory indicators, dates of surgery or medication administration).
        Abstract content: {text}
        Requirement: Strictly extract exact phrases from the original text without any modifications. Output only in a JSON list format, e.g., ["HbA1c 8.5%", "Diagnosed with Type 2 Diabetes"]. Do not include any additional explanations."""

        ie_res = query_batch([prompt], self.model_name)[0]
        try:
            assertions = json.loads(re.search(r'\[.*\]', ie_res, re.DOTALL).group())
        except:
            assertions = []

        split_pattern = r"([\n!?;]|(?<!\d)\.(?!\d)|(?<=\d)\.(?=\s|$))"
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

            has_cite = bool(re.search(r"\[(?:segment|片段).*?\]", clause))
            clause_assertions = [a for a in assertions if str(a) in clause]

            if clause_assertions and not has_cite:
                found = False
                for a in clause_assertions:
                    clean_a = self._clean_for_compare(a)
                    tags = []
                    for pool in orig_pools:
                        if clean_a in pool['clean']:
                            tags.append(pool['tag'])
                            found = True
                            break
                    clause = clause.strip() + f" {self._compress_citations(tags)}"

                if not found:
                    tag = "segment" if orig_pools and "segment" in orig_pools[0].get("tag", "segment") else "片段"
                    clause = self._insert_citations(clause.strip(), [f"{tag} None"])
                    orphan_count += 1
                    orphan_assertions.extend(clause_assertions)

            processed_parts.append(clause + sep)

        score = (len(assertions) - orphan_count) / len(assertions) if assertions else 1.0
        orphan_assertions = list(set(orphan_assertions))
        return "".join(processed_parts), score, len(assertions), orphan_assertions

    # ================= Unified Tri-axis Validation Pipeline Controller =================
    def _map_citations_back_comprehensive(self, llm_response, evidence_map):
        # 1. Format raw source evidence into the standard evidence pool (E_src)
        orig_pools = []
        for tag, raw_text in evidence_map.items():
            if not raw_text.strip(): continue
            orig_pools.append({
                "tag": tag,
                "clean": self._clean_for_compare(raw_text),
                "nums": self._extract_numbers(raw_text),
                "raw": raw_text
            })

        if not orig_pools:
            return llm_response, {"total_score": 0.0}, []

        # 2. Clause-level segmentation and Quotation-based Generation-and-Matching
        clause_split = r"([\n!?;]|(?<!\d)\.(?!\d)|(?<=\d)\.(?=\s|$))"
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

                for citation in re.findall(r"\[segment\s+([^\]]+)\]", clause, re.IGNORECASE):
                    for number in re.findall(r"\d+", citation):
                        current_cites.add(f"segment {number}")

                for pool in orig_pools:
                    # Semantic anchoring via quotation marks
                    if any(self._quote_matches_pool(q, pool) for q in quotes if len(q) > 1):
                        current_cites.add(pool['tag'])
                    # Numerical subsets as hard constraints
                    elif c_nums and c_nums.issubset(pool['nums']):
                        current_cites.add(pool['tag'])
                    # Full clause inclusion fallback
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

        # 3. Faithfulness Verification via LLM-based NLI Evaluator
        faith_count = 0
        contradict_count = 0
        if nli_queue:
            # Execute validity verification filter
            nli_results = self._verify_valid_batch([(x['ev'], x['cl']) for x in nli_queue])
            valid_nli_queue = [item for item, res in zip(nli_queue, nli_results) if "Does not contain" not in res]

            # Execute faithfulness evaluation on valid clinical assertions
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

            # Prune unfaithful/contradictory anchors
            for (l_idx, c_idx), tags in valid_map.items():
                raw_c = self._strip_citations(grounded_lines[l_idx][c_idx])
                grounded_lines[l_idx][c_idx] = self._insert_citations(raw_c, tags) if tags else raw_c

        intermediate_text = "\n".join(["".join(l) for l in grounded_lines])

        # 4. Completeness Verification and Missing Anchor Evaluation
        final_text, comp_score, assertions_num, orphan_assertions = self._check_completeness_and_repair(
            intermediate_text, orig_pools)

        # Compute optimal verification score S_TV
        faith_score = faith_count / (faith_count + contradict_count) if (faith_count + contradict_count) > 0 else 1.0
        total_score = faith_score * 0.5 + comp_score * 0.5

        return final_text, {"total_score": total_score, "faithfulness_score": faith_score,
                            "completeness_score": comp_score, "citation_num": faith_count,
                            "assertions_num": assertions_num}, orphan_assertions

    # ================= Core: Iterative Generation & Feedback Loop =================
    def generate(self, EMR, restriction):
        # Phase 2 (A_EA): extract restriction-related spans and iteratively
        # produce an Evidence-Traceability Abstract.
        search_keys, explanation = self.get_restriction_info(restriction)
        evidence_map = self.evidence_extract(search_keys, EMR)

        if not evidence_map:
            return evidence_map, "Insufficient evidence", "No evidence"

        # Keep stable source identifiers visible to the model. They are also
        # rechecked by the verifier, so direct citations do not rely solely on
        # post-hoc fuzzy matching.
        evidence_input_text = "\n".join([f"[{k}] {v}" for k, v in evidence_map.items()])
        base_prompt = self.prompt_template.format(criteria=explanation, EMR=evidence_input_text)

        attempts = []
        last_orphan_assertions = []
        last_output_raw = ""

        # Iterative generation and feedback loop across N=3 iterations
        for attempt in range(3):
            print(f"Generating abstract (Iterative Verification Loop), attempt {attempt + 1}/3...")

            if attempt == 0:
                current_prompt = base_prompt
            else:
                # Dynamic generation of semantic error feedback F^(t-1)
                error_tips = ""
                if last_orphan_assertions:
                    assertion_str = ", ".join([f"'{a}'" for a in last_orphan_assertions])
                    error_tips = (f"\n\n[Previous Revision Suggestions]:\nIn the [previous medical summary] you generated, the mentioned {assertion_str} could not find any corresponding evidence in the original <Medical Record Information>. Please address the following in this round:"
                                  f"\n1. If this information does not exist, remove it from the medical summary—do not fabricate details. "
                                  f"\n2. If you believe similar information exists in the <Medical Record Information>, ensure that you strictly use double quotation marks to quote the exact words from the <Medical Record Information>. "
                                  f"\n\nBelow is the previously generated medical summary containing errors:\n{last_output_raw}")
                current_prompt = base_prompt + "\n\n[Note]: Below is the previous medical summary that contains traceability errors. Please modify the summary to better align with the described requirements and fix identified errors.\n\n"+error_tips

            res_list = query_batch([current_prompt], self.model_name)
            raw_output = res_list[0] if res_list else "LLM error"

            if "connect error" in raw_output or "LLM error" in raw_output:
                continue

            # Execute tri-axis verification and extract missing anchors (orphan assertions)
            # Phase 4 (A_TV): validity, faithfulness, and completeness checks
            # feed unsupported assertions into the next abstraction attempt.
            final_text, score, orphan_assertions = self._map_citations_back_comprehensive(raw_output, evidence_map)

            attempts.append({
                "abstract": final_text,
                "score": score
            })

            last_orphan_assertions = orphan_assertions
            last_output_raw = raw_output

            # Early stopping threshold maximizing S_TV to accelerate the execution
            if score["total_score"] >= 0.9:
                print(f"Success! Traceability verified (Score: {score['total_score']:.2f})")
                return evidence_map, final_text, f"Success (Score: {score['total_score']:.2f}, Cite: {score.get('citation_num', 0)})"

        if not attempts:
            return evidence_map, "Generation Failed", "Failed due to connection errors"

        # Retain the highest verification-scoring abstract version A_trace*
        best = max(attempts, key=lambda x: x["score"]["total_score"])
        print(f"Max retries reached. Best verification score S_TV: {best['score']['total_score']:.2f}")
        return evidence_map, best["abstract"], f"Max retries. Final Score: {best['score']['total_score']:.2f}"

    def evidence_extract(self, keys, EMR_json):
        """
        Source evidence extraction: Boolean string matching process.

        Extracted spans are normalized and hash-deduplicated while retaining
        negated statements. Only sentences containing both a restriction keyword
        and a negation cue receive ``[negative clinical findings]``. Other
        sentences remain unmarked; keyword matching is case-insensitive.
        """
        evidence_map = {}
        if not keys or not isinstance(EMR_json, dict):
            return evidence_map
        pattern = re.compile('|'.join(map(re.escape, keys)), re.IGNORECASE)
        raw_fragments = []
        tag = "segment" if any(
            "\u0041" <= char <= "\u005a" or "\u0061" <= char <= "\u007a" for char in keys[0]) else "片段"

        if "labevents" in EMR_json:
            for item in EMR_json["labevents"]:
                if pattern.search(str(item.get('label', ""))):
                    raw_fragments.append(f"Lab: {item.get('label')}={item.get('value')}{item.get('valueuom')}")
        if "notes" in EMR_json:
            for note in EMR_json["notes"]:
                text = note.get("text", "")
                if not text: continue
                for sent in split_sentences(text):
                    if pattern.search(sent):
                        raw_fragments.append(sent.strip())

        if "diagnoses" in EMR_json:
            dx_text = "Diagnosis: "
            for dx in EMR_json["diagnoses"]:
                long_title = dx.get("long_title", "")
                dx_text += f"{long_title}; "

            raw_fragments.append(dx_text)
        unique_frags = []
        # Hash the normalized span rather than relying on exact string equality:
        # repeated records often differ only in whitespace, Unicode punctuation,
        # or invisible control characters.
        seen_hashes = set()
        for fragment in raw_fragments:
            fragment = self._normalize_span(fragment)
            if not fragment:
                continue
            fragment = mark_negated_sentences(
                fragment, self._contains_negation, "[negative clinical findings]",
                keys, ignore_case=True)
            span_hash = hashlib.sha256(self._normalize_span(fragment).casefold().encode("utf-8")).hexdigest()
            if span_hash in seen_hashes:
                continue
            seen_hashes.add(span_hash)
            unique_frags.append(fragment)
        # Assign unique segment identifiers
        for idx, frag in enumerate(unique_frags):
            evidence_map[f"{tag} {idx + 1}"] = frag
        return evidence_map

    @staticmethod
    def _normalize_span(text):
        """Normalize Unicode/special characters for stable comparison and hashing."""
        text = unicodedata.normalize("NFKC", str(text))
        text = text.replace("\u200b", "").replace("\ufeff", "")
        text = re.sub(r"[\r\n\t ]+", " ", text)
        return text.strip()

    @classmethod
    def _contains_negation(cls, text):
        normalized = cls._normalize_span(text).casefold()
        for cue in cls.NEGATION_CUES:
            cue = cue.strip().casefold()
            if re.search(r"(?<![a-z])" + re.escape(cue) + r"(?![a-z])", normalized):
                return True
        # Common clinical negation phrasing that is easier to express as a
        # phrase than as a single lexicon entry.
        return bool(re.search(
            r"\b(?:no|without|denies?|negative\s+for)\s+(?:evidence\s+of\s+)?\w+",
            normalized,
        ))



