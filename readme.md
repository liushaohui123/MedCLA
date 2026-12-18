# MedCLA

MedCLA (Evidence-Traceable Collaborative Agents for Medication Compliance Auditing) is an open-source reference implementation for auditing whether an EMR satisfies medication-policy restrictions. It produces a sentence-level traceable abstract, an evidence-grounded compliance analysis, and a final medicine-level decision when a medicine has multiple restrictions.

## Implementation and paper mapping

The repository implements the online part of the four-agent workflow described in the paper:

1. **Criteria Formulation Agent (A_CF)**: policy criteria are represented as validated executable rules in an Excel workbook. The repository includes the offline rule table; the optional `CriteriaFormulationAgent.py` is the RAG-oriented preparation component.
2. **Evidence Abstraction Agent (A_EA)**: `GenerateAbstractAgent_ZH.py` and `GenerateAbstractAgent_EN.py` perform Boolean keyword matching, assign stable segment identifiers, normalize and hash-deduplicate spans, retain negated findings, and generate a quote-grounded abstract.
3. **Compliance Reasoning Agent (A_CR)**: `ComplianceAuditAgent_ZH.py` and `ComplianceAuditAgent_EN.py` generate a restriction-level reasoning report from the abstract.
4. **Traceability Verification Agent (A_TV)**: validity, faithfulness, and completeness checks are implemented inside the abstraction and audit agents. Unsupported anchors generate feedback and the highest-scoring attempt is retained.

The paper's offline physician validation of criteria and keywords is represented by the supplied workbooks. Model temperature, top-p, and retrieval settings are controlled by the configured LLM service in `Querys.py`; they are not hard-coded uniformly in every agent.

## [Optional] Criteria formulation

`CriteriaFormulationAgent.py` supports both policy workbooks. Select `--language zh` for Chinese prompts and `resource/NRDL-zh.xlsx`, or `--language en` for English prompts and `resource/PA-mimic.xlsx`. Both read unique restriction names from the `Restriction` sheet. Configure the LLM endpoint in `Querys.py` and supply the clinical knowledge base before running the offline RAG preparation step:

```bash
python CriteriaFormulationAgent.py --language zh --models Qwen2.5-7b-instruct --knowledge-base-dir ./knowledge_base_zh
```

> [!NOTE]
> Criteria formulation requires a local knowledge base (RAG). Running this step is **not recommended** unless a suitable medical database / clinical knowledge base is available.
`resource/NRDL-zh.xlsx` and `resource/PA-mimic.xlsx` provide sample drug review catalogs and corresponding restriction implementations based on China's 2022 National Reimbursement Drug List (NRDL) system and the U.S. prior authorization system, respectively. With these resources, the downstream review logic can be run directly.


## Chinese and English pipelines

### MedCLA-ZH

`MedCLA_ZH.py` is the Chinese pipeline. It accepts the NRDL-style workbook `resource/NRDL-zh.xlsx` by default and supports:

```python
from MedCLA_ZH import MedCLA
import json
agent = MedCLA(
        restriction_file="resource/NRDL-zh.xlsx",
        abstract_summary_prompt_file="resource/summary_abstract_grounded4.txt",
        audit_prompt_path="resource/audit_prompt.txt",
        model_name="Qwen2.5-7b-instruct",
        origin_emr_file="data/example_ZH.json",
    )

data = json.load(open("data/example_ZH.json", encoding="utf-8"))
for medicine, cases in data.items():
    for case in cases:
        res = agent.audit_medicine(case, medicine)
        print(json.dumps(res, ensure_ascii=False, indent=2))
```

#### MedCLA-recall configuration

The recall-oriented Chinese variant uses the same `MedCLA_ZH` pipeline and workbook, but replaces both default prompts with the recall prompt pair. This configuration is useful when the experiment prioritizes retaining more potentially non-compliant cases:

```python
from MedCLA_ZH import MedCLA

recall_agent = MedCLA(
    restriction_file="resource/NRDL-zh.xlsx",
    abstract_summary_prompt_file="resource/summary_abstract_grounded4_recall.txt",
    audit_prompt_path="resource/audit_prompt_recall.txt",
    model_name="Qwen2.5-7b-instruct",
)
result = recall_agent.audit_medicine(emr, medicine_name)
```

No source-code changes are required to switch between the standard and recall variants; only the two prompt paths change. The corresponding prompt files are included in `resource/`.

### MedCLA-EN

`MedCLA_EN.py` is the English pipeline and uses `resource/PA-mimic.xlsx` by default:

```python
from MedCLA_ZH import MedCLA
import json
data = json.load(open("data/example_EN.json", encoding="utf-8"))
pipeline = MedCLA(model_name="Qwen2.5-7b-instruct")
for medicine, cases in data.items():
    for case in cases:
        res = pipeline.audit_medicine(case, medicine)
        print(json.dumps(res,ensure_ascii=False,indent=2))
```

Both pipelines return evidence, abstract, audit detail, and medicine-level `final_medicine_audit` fields. 


## Repository layout

```text
MedCLA-code/
├── MedCLA_ZH.py                              # Chinese end-to-end pipeline and APIs
├── MedCLA_EN.py                              # English end-to-end pipeline and APIs
├── GenerateAbstractAgent_ZH.py               # Chinese evidence abstraction and verification
├── GenerateAbstractAgent_EN.py               # English evidence abstraction and verification
├── ComplianceAuditAgent_ZH.py                # Chinese compliance reasoning and verification
├── ComplianceAuditAgent_EN.py                # English compliance reasoning and verification
├── CriteriaFormulationAgent.py               # optional offline RAG criteria preparation
├── Querys.py                                 # asynchronous LLM/API adapter
├── emr_to_str.py                             # converts structured EMRs to searchable text
├── evidence_utils.py                         # shared sentence splitting and keyword-aware negation markers
├── readme.md                                 # setup, pipeline configuration, and usage instructions
├── resource/
│   ├── NRDL-zh.xlsx                          # Chinese Medicine/Restriction policy tables
│   ├── PA-mimic.xlsx                         # English Medicine/Restriction policy tables
│   ├── summary_abstract_grounded4.txt        # Chinese abstraction prompt
│   ├── summary_abstract_grounded4_en.txt    # English abstraction prompt
│   ├── summary_abstract_grounded4_recall.txt # recall-oriented Chinese prompt
│   ├── audit_prompt.txt                      # Chinese audit prompt
│   ├── audit_prompt_en.txt                   # English audit prompt
│   └── audit_prompt_recall.txt               # recall-oriented audit prompt
└── data/
    ├── example_ZH.json                       # Chinese demonstration input
    ├── example_EN.json                       # English demonstration input
    ├── traceable_results_ZH_Qwen2.5-7b-instruct.json # Chinese example output
    └── traceable_results_EN_Qwen2.5-7b-instruct.json # English example output
```

The two `MedCLA_*.py` files are the recommended entry points. 

## Installation

This release is distributed as source code (no separate binary installer is required). The reference environment is Ubuntu 22.04 LTS/Linux x86-64 with Python 3.12. The following versions were used for the reported implementation: `transformers==5.6.2`, `openai==2.15.0`, `pandas==2.2.3`, `numpy==2.2.3`, `jieba`, `json-repair`, and `vllm`. The optional RAG preparation script additionally uses `langchain_community==0.3.28`, `langchain-text-splitters`, `sentence-transformers`, and FAISS-compatible vector-store support. A CUDA-capable NVIDIA GPU is required for local inference. CPU-only execution is possible only when `Querys.py` points to a remote OpenAI-compatible model endpoint.

Create a Python 3.12 environment and install the dependencies:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install transformers==5.6.2 openai==2.15.0 pandas==2.2.3 numpy==2.2.3 jieba json-repair tqdm langchain_community langchain-text-splitters sentence-transformers faiss-cpu vllm==0.19.1
```

Configure the model name, API key, base URL, and concurrency settings in `Querys.py`. A typical installation takes approximately 5–15 minutes on a normal desktop with an existing Python installation; installing CUDA/PyTorch or a local model can take substantially longer.
```bash
python -m vllm.entrypoints.openai.api_server --served-model-name Qwen2.5-7B --model /path/of/Qwen2.5-7B-Instruct --host 0.0.0.0 --port port --gpu_memory_utilization=0.90 
```


## Running

The agents need a configured LLM endpoint. The repository includes small demonstration datasets in `data/example_ZH.json` and `data/example_EN.json`; these are sufficient to verify the source-code workflow without preparing a full clinical corpus.

Disclaimer: Due to strict data-sharing agreements, the Chinese sample data provided in this repository are synthetically generated based on real records and do not correspond to any specific patient. The English sample data are derived from publicly available datasets.

Run the script demonstration after configuring `Querys.py`:

```bash
python MedCLA_ZH.py
```

The command reads `data/example_ZH.json`, audits the listed medicines and restrictions, and prints JSON results. A normal desktop connected to an already-running model endpoint should complete the small example in approximately 1–2 minutes; local model startup and first-time model loading are additional.

For Chinese data, use `MedCLA_ZH` with the Chinese workbook and restriction names. To run the recall variant, pass the two recall prompt paths shown above. The generated intermediate and final structures follow the paper's evidence → abstract → audit flow and preserve segment identifiers for review.

## Demo output

Each restriction result contains `evidence`, `evidence_map`, `abstract`, `audit_result`, `audit_detail`. Each medicine result additionally contains `drug_info`, one result per restriction, and `final_medicine_audit`, for example:

```json
{
  "final_medicine_audit": {
    "is_compliant": true,
    "decision_label": "Compliant",
    "logic_evaluated": "True or False or False"
  }
}
```

The checked-in files `data/traceable_results_ZH_Qwen2.5-7b-instruct.json` and `data/traceable_results_EN_Qwen2.5-7b-instruct.json` provide representative intermediate and final outputs, so the data format can be inspected without running an LLM.

## Reproducing paper experiments

The supplied Excel workbooks contain the validated executable rules used by the released runtime. Because the original data contain sensitive information and cannot be shared directly under strict privacy agreements, reproducing the quantitative experiments requires requesting data access and signing a data access agreement, as described in the Data Availability statement of the paper.
## License and data

The MedCLA software is released under a Creative Commons Attribution-NonCommercial 4.0 International (CC BY-NC 4.0) license. This license permits academic and non-commercial use, distribution, and modification of the software, provided the original authors and source are credited. Commercial use of the software is strictly prohibited without prior written permission from the authors.

