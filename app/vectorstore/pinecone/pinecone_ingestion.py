## Pinecone Ingestion
# Called by app/vectorstore/embeddings

from pinecone import Pinecone
from dotenv import load_dotenv
import os
from pathlib import Path
from app.vectorstore.chunking.chunk import load_md_doc,chunk_document
from app.vectorstore.embeddings.embed import embed_text

### 3 required .env variables : 
# PINECONE_API_KEY
# PINECONE_INDEX_NAME 
# The Pinecone namespace is variable defined during the function call (whether we store warranty or faq data for example)
###
# Load API KEY and INDEX NAME
load_dotenv()
api_key=os.getenv("PINECONE_API_KEY")
chunk_size=os.getenv("CHUNK_SIZE")
chunk_overlap=os.getenv("CHUNK_OVERLAP")

pinecone = Pinecone(api_key)
pinecone_namespace=os.getenv("PINECONE_NAMESPACE")


def _get_or_create_index():
    import time
    from pinecone import ServerlessSpec

    index_name = os.getenv("PINECONE_INDEX_NAME")
    existing_names = [idx.name for idx in pinecone.list_indexes()]
    if index_name not in existing_names:
        print(f"Index '{index_name}' not found — creating...")
        pinecone.create_index(
            name=index_name,
            dimension=int(os.getenv("PINECONE_DIMENSION", "1024")),
            metric="cosine",
            spec=ServerlessSpec(
                cloud=os.getenv("PINECONE_CLOUD", "aws"),
                region=os.getenv("PINECONE_REGION", "eu-west-1"),
            ),
        )
        while not pinecone.describe_index(index_name).status.ready:
            time.sleep(1)
        print(f"Index '{index_name}' ready.")
    return pinecone.Index(index_name)


pinecone_index = _get_or_create_index()

#data_folder = os.getenv("UNSTRUCTURED_DATA_FOLDER")


def ingest_data(texts, precomputed_embeddings, namespace=pinecone_namespace, index=pinecone_index, metadatas=None, id_offset=0):
    vectors = [
        {
            "id": str(id_offset + i),
            "values": precomputed_embeddings[i],
            "metadata": {"text": texts[i], **(metadatas[i] if metadatas else {})}
        }
        for i in range(len(texts))
    ]
    index.upsert(vectors=vectors, namespace=namespace)

ALLOWED_FILES = {"warranty_policy.md", "shipping_faq.md", "returns_policy.md"}

def clear_namespace(namespace):
    """Delete all vectors in the given namespace before re-ingesting."""
    print(f"Clearing namespace: {namespace}")
    try:
        pinecone_index.delete(delete_all=True, namespace=namespace)
        print("Namespace cleared.")
    except Exception as e:
        if "404" in str(e) or "Namespace not found" in str(e) or "NotFoundException" in type(e).__name__:
            print("Namespace does not exist yet — skipping clear.")
        else:
            raise

def process_folder(path):
    folder = Path(path)
    namespace = f"{pinecone_namespace}_chunk_{chunk_size}_{chunk_overlap}"
    print(f"namespace {namespace}")
    clear_namespace(namespace)
    global_id_offset = 0
    # sort for deterministic ingestion order across runs
    for file_path in sorted(folder.iterdir()):
        if not file_path.is_file():
            continue
        if file_path.name.lower() not in ALLOWED_FILES:
            print(f"Cannot handle file {file_path.name}: Not yet in scope")
            continue
        print(f"Ingesting {file_path.name} with id_offset={global_id_offset}")
        loaded_doc = load_md_doc(file_path)
        loaded_doc_chunks = chunk_document(loaded_doc)
        print(f"  {len(loaded_doc_chunks)} chunks")
        embeddings, texts, precomputed_embeddings = embed_text(loaded_doc_chunks)
        print("  Text embedded")
        ingest_data(texts, precomputed_embeddings, namespace=namespace, index=pinecone_index, metadatas=None, id_offset=global_id_offset)
        global_id_offset += len(texts)
        print(f"  Text ingested — next id_offset={global_id_offset}")

#process_folder(data_folder)