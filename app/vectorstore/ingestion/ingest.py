## Ingest data from md files
# Uses the defined database in the .env file to initiate the ingestion

## Imports
import os
from langchain_text_splitters import MarkdownHeaderTextSplitter
from langchain_text_splitters import RecursiveCharacterTextSplitter
from dotenv import load_dotenv
from pathlib import Path
from app.vectorstore.pinecone import pinecone_ingestion as pinecone_ingest

load_dotenv()
database_type=os.getenv("VECTOR_DB_TYPE")
data_folder = os.getenv("UNSTRUCTURED_DATA_FOLDER")
# based on the database_type, define the other variables 

"""
# DB TYPES : 
- Chroma DB : On premise : CHROMA_DB_PREMISE ; Cloud based : CHROMA_DB_CLOUD
- Pinecone (cloud only) : PINECONE_DB
- etc..
"""

def ingest_data(unstructured_data_folder):
    if database_type.lower()=="pinecone":
        print(f"Ingesting data from {unstructured_data_folder} in {database_type}")
        pinecone_ingest.process_folder(unstructured_data_folder)
    else:
        print("To be implemented")

if __name__ == "__main__":   # only when run as a script, never on import
    ingest_data(data_folder)
