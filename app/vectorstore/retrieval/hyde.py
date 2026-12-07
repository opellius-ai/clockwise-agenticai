## HyDE : Hypothetical Document Embedding ##
# 1. Handles the users query : Embedding
# 2. Generate a Hypothetical most relevant document based on the user query
# 3. Embeds the Hypothetical Documents
# 4. Retrieves the most relevant document compared to the Hypothetical Documents
# 5. Provides the documents to the LLMs
# 6. Receives the answer
# 7. Runs built-in test cases

## IMPORTS
import os
import json
from dotenv import load_dotenv
from app.vectorstore.pinecone.pinecone_retrieval import load_vector_db as pinecone_load_vector_db
from app.utils.utils_files import load_md_doc, format_docs
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnablePassthrough, RunnableParallel
from operator import itemgetter
import time
from langchain_core.output_parsers import StrOutputParser
from langchain_ollama import ChatOllama
# import of implemented functions from simple rag
from app.vectorstore.retrieval.simple_rag import load_vector_db,get_llm,load_preprompt,build_rag_chain

# Console output (questions, retrieved chunks, answers) is for the command-line runs of this module.
# In the server it would write customers' questions and the answers to the backend log, so it is
# silent there unless RAG_VERBOSE=true.
import builtins as _builtins
import os as _os
_RAG_ECHO = __name__ == "__main__" or (_os.getenv("RAG_VERBOSE") or "").split("#")[0].strip().lower() == "true"


def print(*args, **kwargs):  # noqa: A001 - shadows the builtin on purpose, see above
    if _RAG_ECHO:
        _builtins.print(*args, **kwargs)




## Environment data 
load_dotenv()
database_type=os.getenv("VECTOR_DB_TYPE")
embedding_model = os.getenv("EMBEDDING_MODEL")

llm_provider=os.getenv("LLM_PROVIDER")
## Ollama inforation
llm_ollama_url=os.getenv("OLLAMA_BASE_URL")
llm_ollama_cloud_api_key=os.getenv("OLLAMA_API_KEY")
llM_ollama_model_name=os.getenv("OLLAMA_CHAT_MODEL")

## Other model providers to be implemented

# retrieval : simiilarity, mmr, similarity_score_threshold
# kwargs : top k , score_threshold for similarity_score_threshold etc.
# start with simple : similarity and top k
search_type=os.getenv("RETRIEVAL_SEARCH_TYPE")
kwarg_topk=json.loads(os.getenv("RETRIEVAL_TOPK", '{"k": 4}'))

## Preprompt
preprompt_filepath=os.getenv("PREPROMPT_FILE")
hyde_prompt_filepath=os.getenv("HYDE_PROMPT_FILEPATH")

# 1. Getting the Hyde query : load and replace query with its actual value
def get_hyde_doc(query, hyde_prompt_path=hyde_prompt_filepath, llm=None):
    """HyDE: Generate a hypothetical answer to use as a search vector."""
    import re as _re
    if llm is None:
        llm = get_llm()
    hyde_prompt_template = load_md_doc(doc_path=hyde_prompt_path)
    hyde_prompt = hyde_prompt_template.replace("{query}", query)
    response = llm.invoke(hyde_prompt)

    # 1. Standard content field
    content = response.content if hasattr(response, "content") else ""

    # 2. Thinking models (gpt-oss, qwen3, deepseek-r1 …) sometimes put the
    #    visible answer inside <think>…</think> and leave .content empty, or
    #    they return the full text with think tags still embedded.
    if not content or not content.strip():
        extra = getattr(response, "additional_kwargs", {})
        # Try common thinking-model keys
        content = (extra.get("think") or extra.get("thinking") or
                   extra.get("reasoning_content") or "")

    # 3. Strip any residual <think>…</think> tags (keeps text after the block)
    if content:
        content = _re.sub(r"<think>.*?</think>", "", content, flags=_re.DOTALL).strip()

    if not content:
        print(f"[HyDE] WARNING: {llM_ollama_model_name} returned empty content")
        print(f"[HyDE] Raw response type : {type(response).__name__}")
        print(f"[HyDE] response.content  : {repr(getattr(response, 'content', None))}")
        print(f"[HyDE] additional_kwargs : {getattr(response, 'additional_kwargs', {})}")
    else:
        print(f"HyDE Context:\n{content}")
    return content

# 2. Ask the question including the hyde step
def ask_question_hyde(question, retriever, answer_chain=None, show_sources=True, llm=None):
    """
    Runs a single question through the HyDE RAG pipeline.
    Generates a hypothetical document, retrieves real docs against it,
    then answers using the shared answer_chain (prompt+llm from build_rag_chain).
    Pass answer_chain from build_rag_chain so the same concierge preprompt is used.
    """
    if llm is None:
        llm = get_llm()
    if answer_chain is None:
        # Fallback: build from disk — requires CWD to be the repo root
        answer_chain = load_preprompt() | llm | StrOutputParser()

    print("\n==================================================")
    print(f"QUESTION: {question}")
    print("==================================================")

    start = time.time()
    # hyde: generate hypothetical document, retrieve real docs against it
    hyde_context = get_hyde_doc(question, llm=llm)
    if not hyde_context or not hyde_context.strip():
        print("[HyDE] WARNING: hypothetical document is empty — falling back to original question for retrieval")
        hyde_context = question
    docs = retriever.invoke(hyde_context)
    context = format_docs(docs)

    print(f"\n[HyDE] Retrieved {len(docs)} docs | Context length: {len(context)} chars")
    if not context:
        print("[HyDE] WARNING: context is empty — no relevant documents retrieved")

    # answer using the original question and the shared concierge answer_chain
    answer = answer_chain.invoke({"context": context, "question": question})
    duration = time.time() - start

    if show_sources:
        print("\n--- Retrieved Source Chunks ---")
        for i, doc in enumerate(docs, start=1):
            preview = doc.page_content[:500].replace("\n", " ")
            print(f"\nSource {i} [id={doc.id}]: {preview}...")

    print(f"\n--- RAG Answer [{llm_provider} / {llM_ollama_model_name} | {duration:.1f}s] ---")
    print(answer)
    return answer
# -----------------------------
# 6. TEST CASES
# -----------------------------

def run_test_cases_hyde(retriever, answer_chain=None, llm=None):
    """
    Runs sample questions against the VelocityX policy.
    These test cases cover returns, exchanges, warranty,
    DOA, refunds, and escalation.
    """

    questions_with_scope_doc = [
    {
        "question": "Is my pre-owned watch covered by a Clockwise warranty, and how long does the coverage last?",
        "scope_doc": "warranty_policy.md",
    },
    {
        "question": "My quartz watch stopped working after a few months. Is the battery covered under warranty?",
        "scope_doc": "warranty_policy.md",
    },
    {
        "question": "Does the warranty cover water damage if my watch is marked as water-resistant?",
        "scope_doc": "warranty_policy.md",
    },
    {
        "question": "What documents or evidence do I need to submit a warranty claim?",
        "scope_doc": "warranty_policy.md",
    },
    {
        "question": "Can I return a watch within 14 days if I only tried it on at home?",
        "scope_doc": "returns_policy.md",
    },
    {
        "question": "Will I still receive a full refund if I removed the protective films or security tag?",
        "scope_doc": "returns_policy.md",
    },
    {
        "question": "How long does Clockwise take to inspect a returned watch and issue a refund?",
        "scope_doc": "returns_policy.md",
    },
    {
        "question": "How long does standard delivery usually take within Europe after dispatch?",
        "scope_doc": "shipping_faq.md",
    },
    {
        "question": "Why do high-value watch orders sometimes require identity verification before shipping?",
        "scope_doc": "shipping_faq.md",
    },
    {
        "question": "What should I do if tracking says my luxury watch was delivered, but I did not receive it?",
        "scope_doc": "shipping_faq.md",
    },
]
    test_questions = [item["question"] for item in questions_with_scope_doc]
    for question in test_questions:
        ask_question_hyde(
            question=question,
            retriever=retriever,
            answer_chain=answer_chain,
            show_sources=True,
            llm=llm,
        )

if __name__ == "__main__":
    print("Loading Clockwise vector database...")
    vector_db = load_vector_db()
    print("Vector database loaded successfully.")
    rag_chain, retriever, answer_chain = build_rag_chain(vector_db)
    llm = get_llm()
    print("RAG chain created successfully.")
    run_test_cases_hyde(retriever, answer_chain=answer_chain, llm=llm)