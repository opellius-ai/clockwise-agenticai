## Multi-Query
# 1. Handles the users prompt : Embedding
# 2. Generates versions of the user question to improve retrieval recall, using an LLM model
# 3. Connects to the selected vector store database
# doc pinecone https://docs.pinecone.io/guides/manage-data/fetch-data
# 4. Retrieves the relevant chunks
# 5. Selects the LLM model
# doc ollama https://docs.ollama.com/cloud
# 6. Send relevant context to the selected llm model
# 7. Receives the answer
# 8. Runs built-in test cases

## IMPORTS
import os
import json
import re
import time
from dotenv import load_dotenv
from app.vectorstore.pinecone.pinecone_retrieval import load_vector_db as pinecone_load_vector_db
from app.utils.utils_files import load_md_doc, format_docs
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnablePassthrough, RunnableParallel
from operator import itemgetter
from langchain_core.output_parsers import StrOutputParser
from langchain_ollama import ChatOllama
# import of implemented functions from simple rag
from app.vectorstore.retrieval.simple_rag import load_vector_db, get_llm, load_preprompt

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
database_type = os.getenv("VECTOR_DB_TYPE")
embedding_model = os.getenv("EMBEDDING_MODEL")

llm_provider = os.getenv("LLM_PROVIDER")
## Ollama information
llm_ollama_url = os.getenv("OLLAMA_BASE_URL")
llm_ollama_cloud_api_key = os.getenv("OLLAMA_API_KEY")
llM_ollama_model_name = os.getenv("OLLAMA_CHAT_MODEL")

## Other model providers to be implemented

# retrieval : similarity, mmr, similarity_score_threshold
# kwargs : top k , score_threshold for similarity_score_threshold etc.
search_type = os.getenv("RETRIEVAL_SEARCH_TYPE")
kwarg_topk = json.loads(os.getenv("RETRIEVAL_TOPK", '{"k": 4}'))

## Preprompt
preprompt_filepath = os.getenv("PREPROMPT_FILE")
multiquery_prompt_filepath = os.getenv("MULTIQUERY_PROMPT_FILEPATH")
preprompt_with_context = os.getenv("PREPROMPT_WITH_CONTEXT_FILE")


def parse_multi_query_output(llm_output: str) -> list[str]:
    text = llm_output.strip()

    # Remove ```json ... ``` or ``` ... ```
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)

    return json.loads(text)


def get_multi_queries(original_query, multiquery_prompt_path=multiquery_prompt_filepath, llm=None):

    if llm is None:
        llm = get_llm()
    multiquery_prompt_template = load_md_doc(doc_path=multiquery_prompt_path)
    multiquery_prompt = multiquery_prompt_template.replace("{query}", original_query).replace("{num_queries}", "3")
    response = llm.invoke(multiquery_prompt)
    print(f"MultiQuery Result:")
    queries = parse_multi_query_output(response.content)
    print(queries)

    print("\n--- Multi-Query Variations ---")
    for i, query in enumerate(queries, start=1):
        print(f"{i}. {query}")

    return queries


# -----------------------------
# 4. RETRIEVE DOCUMENTS
# -----------------------------

def retrieve_with_multi_query(user_query, vector_db, k=3, llm=None):
    """
    Runs vector search for the original query and all generated query variations.
    Then deduplicates the retrieved chunks.
    """

    # Generate alternative query versions and include the original query
    queries = [user_query] + get_multi_queries(user_query, llm=llm)

    all_retrieved_docs = []

    print("\n--- Retrieval Diagnostics ---")

    for query in queries:
        print(f"\nRetrieving for query: {query}")

        retrieved_docs = vector_db.similarity_search(
            query=query,
            k=k
        )

        for i, doc in enumerate(retrieved_docs, start=1):
            page = doc.metadata.get("page", "unknown")
            preview = doc.page_content[:250].replace("\n", " ")

            print(f"  Chunk {i} | Page: {page}")
            print(f"  Preview: {preview}...")

        all_retrieved_docs.extend(retrieved_docs)

    # Deduplicate chunks using page_content as the key
    unique_docs = {}

    for doc in all_retrieved_docs:
        key = doc.page_content
        print(f"doc {doc}")
        print(f"key - doc.content")
        print(key)
        unique_docs[key] = doc

    final_docs = list(unique_docs.values())

    print(f"\nTotal retrieved chunks before deduplication: {len(all_retrieved_docs)}")
    print(f"Total unique chunks after deduplication: {len(final_docs)}")

    return final_docs


def generate_answer(user_query, docs, llm=None):
    """
    Sends retrieved policy context to the LLM and generates a grounded answer.
    """
    if llm is None:
        llm = get_llm()

    context_text = "\n\n".join(
        [
            f"--- Context Chunk {i} ---\n{doc.page_content}"
            for i, doc in enumerate(docs, start=1)
        ]
    )

    prompt_with_context_template = load_md_doc(doc_path=preprompt_with_context)
    prompt_with_context = prompt_with_context_template.replace("{USER_QUERY}", user_query).replace("CONTEXT_DOCUMENTS", context_text)

    response = llm.invoke(prompt_with_context).content

    return response


def run_rag_pipeline(user_query, vector_db=None):
    """
    Complete Multi-Query RAG pipeline (standalone use).
    """
    if vector_db is None:
        vector_db = load_vector_db()

    print("\n==================================================")
    print(f"USER QUERY: {user_query}")
    print("==================================================")

    docs = retrieve_with_multi_query(
        user_query=user_query,
        vector_db=vector_db,
        k=3
    )

    answer = generate_answer(
        user_query=user_query,
        docs=docs
    )

    print("\n==================================================")
    print(f"answer ")
    print(answer)
    print("\n==================================================")

    return answer


def ask_question_multi_query(question, vector_db, answer_chain=None, llm=None, show_sources=False, k=3):
    """
    Runs a single question through the Multi-Query RAG pipeline.
    Generates query variations, retrieves and deduplicates docs, then answers
    using the shared answer_chain (concierge preprompt + LLM).
    Pass answer_chain from build_rag_chain so the same concierge preprompt is used.
    """
    if llm is None:
        llm = get_llm()
    if answer_chain is None:
        answer_chain = load_preprompt() | llm | StrOutputParser()

    print("\n==================================================")
    print(f"QUESTION: {question}")
    print("==================================================")

    start = time.time()
    docs = retrieve_with_multi_query(user_query=question, vector_db=vector_db, k=k, llm=llm)
    context = format_docs(docs)

    print(f"\n[MultiQuery] Retrieved {len(docs)} unique docs | Context: {len(context)} chars")
    if not context:
        print("[MultiQuery] WARNING: context is empty — LLM will answer from general knowledge only")

    if show_sources:
        print("\n--- Retrieved Source Chunks ---")
        for i, doc in enumerate(docs, start=1):
            preview = doc.page_content[:300].replace("\n", " ")
            print(f"\nSource {i} [id={doc.id}]: {preview}...")

    answer = answer_chain.invoke({"context": context, "question": question})
    duration = time.time() - start

    print(f"\n--- RAG Answer [MultiQuery | {llM_ollama_model_name} | {duration:.1f}s] ---")
    print(answer)
    return answer


# -----------------------------
# TEST CASES
# -----------------------------

def run_test_cases_multi_query(vector_db=None):
    """
    Runs sample questions against the Clockwise policy.
    These test cases cover returns, exchanges, warranty,
    DOA, refunds, and escalation.
    """
    if vector_db is None:
        vector_db = load_vector_db()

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
        run_rag_pipeline(question, vector_db=vector_db)


if __name__ == "__main__":
    vector_db = load_vector_db()
    run_test_cases_multi_query(vector_db=vector_db)
