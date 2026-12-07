## Pinecone retrieval

from pinecone import Pinecone
from dotenv import load_dotenv
import os
from pathlib import Path
from app.vectorstore.chunking.chunk import load_md_doc,chunk_document
from app.vectorstore.embeddings.embed import embed_text
from langchain_pinecone import PineconeEmbeddings
from langchain_pinecone import PineconeVectorStore

load_dotenv()
api_key=os.getenv("PINECONE_API_KEY")
index_name=os.getenv("PINECONE_INDEX_NAME")
pinecone_namespace=os.getenv("PINECONE_NAMESPACE")

chunk_size=os.getenv("CHUNK_SIZE")
chunk_overlap=os.getenv("CHUNK_OVERLAP")
namespace = f"{pinecone_namespace}_chunk_{chunk_size}_{chunk_overlap}"
embedding_model_name = os.getenv("EMBEDDING_MODEL_NAME")
text_field = "text"

 
def load_vector_db():
    """
    Loads the existing Pinecone index + namespace created by the ingestion pipeline.
    """
    embeddings = PineconeEmbeddings(model=embedding_model_name)

    vector_db = PineconeVectorStore(
        index_name=index_name,
        embedding=embeddings,
        namespace=namespace,
        text_key=text_field
    )

    return vector_db