import json
import os
import asyncio
import argparse
from pathlib import Path
def query_batch(query_texts: list, model_name: str = None) -> list:
    """
    Asynchronously invoke the Large Language Model (LLM) in batches.
    """
    import Querys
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
            continue
    return ["connect error"] * len(query_texts)


class MedicalKnowledgeRetriever:
    """
    RAG Retrieval Module: Built on LangChain.
    Parameter configuration strictly aligned with the MedCLA paper:
    chunk_size=500, chunk_overlap=50, top_k=5.
    """

    def __init__(self, knowledge_base_dir: str = "./knowledge_base"):
        from langchain_community.embeddings import HuggingFaceEmbeddings
        self.knowledge_base_dir = knowledge_base_dir
        self.vectorstore_path = "./faiss_index"

        # Utilize an open-source lightweight Embedding model to vectorize text
        self.embeddings = HuggingFaceEmbeddings(model_name="sentence-transformers/all-mpnet-base-v2")
        self.vectorstore = self._init_vectorstore()

    def _init_vectorstore(self):
        from langchain_community.document_loaders import DirectoryLoader, TextLoader
        from langchain_text_splitters import RecursiveCharacterTextSplitter
        from langchain_community.vectorstores import FAISS
        # 1. Check for existing local FAISS cache to accelerate repeated experiments
        if os.path.exists(self.vectorstore_path):
            print("Loading existing local FAISS knowledge base index...")
            return FAISS.load_local(self.vectorstore_path, self.embeddings, allow_dangerous_deserialization=True)

        print("First run: Initializing knowledge base and constructing FAISS vector store...")
        if not os.path.exists(self.knowledge_base_dir):
            os.makedirs(self.knowledge_base_dir)
            # Create a sample file containing basic clinical knowledge to prevent initialization errors
            with open(os.path.join(self.knowledge_base_dir, "sample_guideline.txt"), "w", encoding="utf-8") as f:
                f.write(
                    "Breast cancer is a disease in which cells in the breast grow out of control. Relevant ICD-10 codes fall under C50. Common treatments involve surgery, radiation, chemotherapy (e.g., Doxorubicin, Paclitaxel), and hormone therapy.\nType 2 diabetes is an impairment in the way the body regulates and uses sugar. Diagnostic criteria: Fasting plasma glucose >= 126 mg/dL, or 2-h PG >= 200 mg/dL during OGTT, or A1C >= 6.5%.")

        # 2. Document Loading
        loader = DirectoryLoader(self.knowledge_base_dir, glob="**/*.txt", loader_cls=TextLoader)
        documents = loader.load()

        # 3. Text Chunking: The text chunk size was configured to 500 tokens with a 50-token overlap.
        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=500,
            chunk_overlap=50,
            separators=["\n\n", "\n", "。", "！", "？", ".", " ", ""]
        )
        split_docs = text_splitter.split_documents(documents)

        # 4. Construct and save the FAISS vector store
        vectorstore = FAISS.from_documents(split_docs, self.embeddings)
        vectorstore.save_local(self.vectorstore_path)
        return vectorstore

    def retrieve(self, restrict: str, top_k: int = 5) -> str:
        """
        Fetch the top-k embedding vectors most relevant to the restrict using FAISS.
        """
        # 5. Retrieval mechanism: Fetch the top-k embedding vectors (k=5)
        retriever = self.vectorstore.as_retriever(search_kwargs={"k": top_k})
        docs = retriever.invoke(restrict)

        if not docs:
            return "No specific clinical guidelines retrieved in the local database. Rely on general medical knowledge."

        # Concatenate the recalled top-k chunks as contextual knowledge for the LLM
        retrieved_knowledge = "\n\n".join([f"[Source {i + 1}]: {doc.page_content}" for i, doc in enumerate(docs)])
        return retrieved_knowledge


class CriteriaFormulationAgent:
    """
    Criteria Formulation Agent: Responsible for Policy Decomposition & Criteria Formulation.
    Structures ambiguous medical policies into executable rules using retrieved medical knowledge.
    """

    def __init__(self, language="en", retriever=None, knowledge_base_dir="./knowledge_base"):
        self.language = self._validate_language(language)
        # Strongly constrained Prompt template defined according to instructions
        self.prompt_templates = {
            "en": """[Task]
Assuming you are a medical professional, I would like to determine whether a patient has certain diseases or is in an abnormal state during their hospital stay based on the medical record. Please design specific review criteria for these diseases or abnormal states according to the following requirements. Please form <Specific Review Criteria> based on the following requirements:

[Requirements]
1. Please establish specific review criteria from one or more aspects such as symptoms, medical history, examinations, tests, and diagnoses;
2. Please describe the standards as clearly as possible, for example, specific numerical standards should be provided for tests;
3. Please formulate review criteria that are representative of the specific diseases or abnormal states;
4. At the end, please clarify the relationships between multiple review criteria, for example, if certain conditions are satisfied simultaneously, then the disease is present.

Please note that the <Specific Review Criteria> provided should be as concise and clear as possible, and should be able to directly determine whether the patient has a certain disease or is in a particular abnormal state.

[Examples]
Please refer to the following example:
Example 1
<Disease or Abnormal State>
Atrial Premature Contractions
<Specific Review Criteria>
1. If a certain medication restricts its use in patients with atrial premature contractions, then the following needs to be considered:
2. There is a diagnosis related to atrial premature contractions in the medical record;
3. There are related examination results in the medical record indicating atrial premature contractions.
If either of the above conditions is met, it can be considered that the patient has atrial premature contractions.

[Retrieved Relevant Knowledge]
{retrieved_knowledge}

[Input]
Please refer to the examples above and selectively utilize <retrieved relevant knowledge> to generate Specific Review criteria for the following <disease or abnormal condition>.

<Disease or Abnormal State>
{restrict}

<Specific Review Criteria>
""",
            "zh": """[任务]
假设你是一名医学专业人员，需要根据住院病历判断患者是否患有某种疾病或处于某种异常状态。请按照以下要求制定<具体审核标准>。

[要求]
1. 从症状、病史、检查、检验和诊断等一个或多个方面制定具体审核标准。
2. 尽可能明确描述标准，例如检验指标应给出具体数值标准。
3. 制定能够代表目标疾病或异常状态的审核标准。
4. 在末尾明确多个审核标准之间的逻辑关系，例如需要同时满足哪些条件，或满足任一条件即可判定。

请保持标准简洁明确，使其能够直接用于判断患者是否患有该疾病或处于该异常状态。

[示例]
示例 1
<疾病或异常状态>
房性早搏
<具体审核标准>
若药品限制房性早搏患者使用，需要考虑：
1. 病历中存在房性早搏相关诊断；
2. 病历中存在提示房性早搏的相关检查结果。
满足上述任一条件，即可认为患者存在房性早搏。

[检索到的相关知识]
{retrieved_knowledge}

[输入]
请参考上述示例，有选择地利用检索到的相关知识，为以下疾病或异常状态制定具体审核标准。

<疾病或异常状态>
{restrict}

<具体审核标准>
""",
        }
        self.retriever = retriever if retriever is not None else MedicalKnowledgeRetriever(knowledge_base_dir)

    @staticmethod
    def _validate_language(language):
        language = str(language).lower()
        if language not in ("en", "zh"):
            raise ValueError("language must be 'en' or 'zh'")
        return language

    @staticmethod
    def load_restrictions(restriction_file):
        """Read unique targets from the shared NRDL/PA Restriction sheet."""
        import pandas as pd
        df = pd.read_excel(restriction_file, sheet_name="Restriction")
        if "restriction" not in df.columns:
            raise ValueError("Restriction sheet must contain a 'restriction' column")
        return list(dict.fromkeys(
            value.strip() for value in df["restriction"].dropna().astype(str)
            if value.strip()
        ))

    def generate_rule(self, restrict: str, model_name: str, language="zh") -> str:
        """
        Execute RAG retrieval and invoke LLM to generate executable criteria.
        """
        # 1. Trigger RAG retrieval
        language = self._validate_language(language or self.language)
        retrieved_knowledge = self.retriever.retrieve(restrict)

        # 2. Assemble Prompt
        prompt = self.prompt_templates[language].format(
            retrieved_knowledge=retrieved_knowledge,
            restrict=restrict
        )

        # 3. Batch invoke LLM
        result_list = query_batch([prompt], model_name=model_name)
        return result_list[0] if result_list else "Error: Generation failed."


if __name__ == "__main__":
    import tqdm

    parser = argparse.ArgumentParser(description="Generate bilingual executable restriction rules using RAG.")
    parser.add_argument("--language", choices=("en", "zh"), default="zh")
    parser.add_argument("--restriction-file", help="Workbook with a Restriction sheet; defaults to the selected language's workbook.")
    parser.add_argument("--models", nargs="+", default=["Qwen3-30B-A3B", "gpt-oss-120b", "gemma-4-31B"])
    parser.add_argument("--knowledge-base-dir", default="./knowledge_base")
    parser.add_argument("--output", help="Output JSON path")
    args = parser.parse_args()
    restriction_file = args.restriction_file or (
        "resource/NRDL-zh.xlsx" if args.language == "zh" else "resource/PA-mimic.xlsx")
    target_diseases = CriteriaFormulationAgent.load_restrictions(restriction_file)
    target_models = args.models
    agent = CriteriaFormulationAgent(language=args.language, knowledge_base_dir=args.knowledge_base_dir)

    # Dictionary structure to retain results by different LLMs: { "model_name": { "disease": "criteria" } }
    all_results = {}

    print("Starting RAG knowledge retrieval and executable criteria formulation for medical insurance audits...")

    for model in target_models:
        print(f"\n================ Using LLM: {model} ================")
        model_results = {}

        for disease in tqdm.tqdm(target_diseases, desc=f"Processing diseases with {model}"):
            # Invoke Agent to generate specific executable rules
            criteria = agent.generate_rule(disease, model_name=model)
            model_results[disease] = criteria

        all_results[model] = model_results

    # Save outputs to JSON format
    output_filepath = args.output or f"data/llm_generated_specific_review_criteria_{args.language}.json"
    Path(output_filepath).parent.mkdir(parents=True, exist_ok=True)

    with open(output_filepath, "w", encoding="utf-8") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=4)

    print(
        f"\n✨ Execution completed! Executable review criteria generated by various LLMs have been saved to {output_filepath}")
