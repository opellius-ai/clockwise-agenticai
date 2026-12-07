## Embedding
# Convert chunks into embeddings using a pinecone model
# This section is voluntarily separated from the ingestion part 
# Because the retrieval phase includes embedding the user query which will require the same embedding model.
# And keeping the embedding separate from the ingestion ensures that both ingestion/user query and retrieval are aligned
# We use langchain embeddings https://docs.langchain.com/oss/python/integrations/embeddings
# and https://reference.langchain.com/python/langchain/embeddings/base/init_embeddings?_gl=1*19wn8c*_gcl_au*NDAyNzc2MTEuMTc3NzgwOTA4MQ..*_ga*MTU4NTU1NTAxNi4xNzc3ODA5MDgx*_ga_47WX3HKKY2*czE3ODA5NTE2ODUkbzkkZzEkdDE3ODA5NTE4ODAkajU2JGwwJGgw

from dotenv import load_dotenv
import os
from pathlib import Path
from langchain.embeddings import init_embeddings
from langchain_pinecone import PineconeEmbeddings

load_dotenv()
embedding_model_name=os.getenv("EMBEDDING_MODEL_NAME")

def embed_text(chunks, embedding_model_name=embedding_model_name):
    texts = [chunk.page_content for chunk in chunks]
    if embedding_model_name.lower() == "llama-text-embed-v2":
        embeddings = PineconeEmbeddings(model=embedding_model_name)
    precomputed_embeddings = embeddings.embed_documents(texts)
    return embeddings, texts, precomputed_embeddings