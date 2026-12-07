## Simple RAG ##
# 1. Handles the users prompt : Embedding
# 2. Connects to the selected vector store database 
# doc pinecone https://docs.pinecone.io/guides/manage-data/fetch-data
# 3. Retrieves the relevant chunks  
# 4. Selects the LLM model
# doc ollama https://docs.ollama.com/cloud
# 5. Send relevant context to the selected llm model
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

# RAG_LLM_PROVIDER overrides LLM_PROVIDER for the retrieval chain only.
llm_provider = os.getenv("RAG_LLM_PROVIDER") or os.getenv("LLM_PROVIDER", "ollama")

# retrieval : simiilarity, mmr, similarity_score_threshold
# kwargs : top k , score_threshold for similarity_score_threshold etc.
# start with simple : similarity and top k
search_type=os.getenv("RETRIEVAL_SEARCH_TYPE")
kwarg_topk=json.loads(os.getenv("RETRIEVAL_TOPK", '{"k": 4}'))


## Preprompt
preprompt_filepath=os.getenv("PREPROMPT_FILE")

# 1. Get Vector DB 
def load_vector_db():
    if database_type.lower()=="pinecone":
        vector_db=pinecone_load_vector_db()
        return vector_db
    else:
        print("DB Not implemented yet")
        return


# 2. Get retriever based on the retrieval strategy
def get_retriever(vector_db,search_type=search_type,kwarg_topk=kwarg_topk):
    retriever = vector_db.as_retriever(
        search_type=search_type,
        search_kwargs=kwarg_topk
    )
    return retriever

# 3. LLM object based on the selected provider
def rag_max_tokens() -> int:
    """Cap on each knowledge-base answer (RAG_MAX_TOKENS, default 500)."""
    try:
        return int((os.getenv("RAG_MAX_TOKENS") or "500").split("#")[0].strip())
    except ValueError:
        return 500


def get_llm(llm_provider=llm_provider):
    provider = (llm_provider or "ollama").lower()

    if provider in ("ollama", "ollama_cloud"):
        from langchain_ollama import ChatOllama
        return ChatOllama(
            # OLLAMA_RAG_MODEL lets the retrieval chain run a different model
            # from the agent (OLLAMA_CHAT_MODEL); falls back to it when unset.
            model=os.getenv("OLLAMA_RAG_MODEL") or os.getenv("OLLAMA_CHAT_MODEL", ""),
            base_url=os.getenv("OLLAMA_RAG_URL") or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
            client_kwargs={"headers": {"Authorization": "Bearer " + os.getenv("OLLAMA_API_KEY", "ollama")}},
            num_predict=rag_max_tokens(),
        )

    elif provider == "openai":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(
            model=os.getenv("OPENAI_CHAT_MODEL", "gpt-4.1"),
            api_key=os.getenv("OPENAI_API_KEY"),
            max_tokens=rag_max_tokens(),
        )

    elif provider == "anthropic":
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(
            model=os.getenv("ANTHROPIC_CHAT_MODEL", "claude-sonnet-4-6"),
            api_key=os.getenv("ANTHROPIC_API_KEY"),
            max_tokens=rag_max_tokens(),
        )

    elif provider == "mistral":
        from langchain_mistralai import ChatMistralAI
        return ChatMistralAI(
            mistral_api_key=os.getenv("MISTRAL_API_KEY"),
            model=os.getenv("MISTRAL_CHAT_MODEL", "mistral-large-latest"),
            max_tokens=rag_max_tokens(),
        )

    else:
        raise ValueError(
            f"LLM_PROVIDER '{llm_provider}' not supported. "
            "Set LLM_PROVIDER to: ollama | openai | anthropic | mistral"
        )

# 4. Preprompt from the local md file
def load_preprompt(file_path=preprompt_filepath):
    system_txt = load_md_doc(file_path)
    prompt = ChatPromptTemplate.from_messages([
        ("system", system_txt),
        ("human", "Context:\n{context}\n\nQuestion: {question}")
    ])
    return prompt

## intermediary tests
"""
print("Loading vector db")
vector_db=load_vector_db()
print("Loading retrieval")
retriever=get_retriever(vector_db)
print("Loading preprompt")
prompt=load_preprompt()

print(f"Prompt")
print(prompt)
"""
# 

# 1. Build the RAG chain - retrieval type and preprompt
# Retrieval type will be defined in the .env file
# Preprompt will be defined in an external md file (name in .env)
def build_rag_chain(vector_db):
    retriever = get_retriever(vector_db)
    llm = get_llm()
    prompt = load_preprompt()
    # answer_chain: prompt+llm only, no retrieval — shared with HyDE
    answer_chain = prompt | llm | StrOutputParser()
    rag_chain = (
        RunnableParallel({"docs": retriever, "question": RunnablePassthrough()})
        .assign(context=lambda x: format_docs(x["docs"]))
        | RunnableParallel({
            "answer": answer_chain,
            "docs": itemgetter("docs")
        })
    )

    return rag_chain, retriever, answer_chain

# 2. Ask the question
def ask_question(question, rag_chain, docs=None, show_sources=True):
    """
    Runs a single question through the RAG chain.
    Returns the answer string. Optionally prints source chunks used by the chain.
    """

    print("\n==================================================")
    print(f"QUESTION: {question}")
    print("==================================================")

    start = time.time()
    result = rag_chain.invoke(question)
    duration = time.time() - start

    answer = result["answer"]
    docs = result["docs"]
    context = format_docs(docs)

    print(f"\n[SimpleRAG] Retrieved {len(docs)} docs | Context: {len(context)} chars")
    if not context:
        print("[SimpleRAG] WARNING: context is empty — LLM will answer from general knowledge only")
    if show_sources:
        print("\n--- Retrieved Source Chunks ---")
        for i, doc in enumerate(docs, start=1):
            preview = doc.page_content[:300].replace("\n", " ")
            print(f"\nSource {i} [id={doc.id}]: {preview}...")

    print(f"\n--- RAG Answer [{llm_provider} | {duration:.1f}s] ---")
    print(answer)
    return answer

# -----------------------------
# 6. TEST CASES
# -----------------------------

def run_test_cases(rag_chain):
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
        ask_question(
            question=question,
            rag_chain=rag_chain,
            show_sources=True
        )

if __name__ == "__main__":
    print("Loading Clockwise vector database...")
    vector_db = load_vector_db()
    print("Vector database loaded successfully.")
    rag_chain, retriever, answer_chain = build_rag_chain(vector_db)
    print("RAG chain created successfully.")
    run_test_cases(rag_chain)