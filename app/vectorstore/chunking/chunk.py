### Unstructured data ingestion
# 1. Uses a document loader to read the md file into the python script
# 2. Split the document into smaller chunks (800 characters and 200 overlap by default)


## Imports
from langchain_text_splitters import MarkdownHeaderTextSplitter
from langchain_text_splitters import RecursiveCharacterTextSplitter
from dotenv import load_dotenv
import os
from pathlib import Path

load_dotenv()
data_folder=os.getenv("UNSTRUCTURED_DATA_FOLDER")
print(f"data_folder {data_folder}")

## Functions
# 1. Use a document loader to read the company_policy.txt file into the python script
def load_md_doc(doc_path:str,encoding_type:str="utf-8") -> str:
    # loads an md file through its path
    # returns its content
    with open(doc_path, "r", encoding=encoding_type) as md_file:
        md_file_content = md_file.read()
    return md_file_content

# 2. Split the document into smaller chunks (ex 800 characters and 200 overlap)
# Refer to https://docs.langchain.com/oss/python/integrations/splitters/markdown_header_metadata_splitter for Markdown chunking strategy
def chunk_document(content:str, chunk_size=800, chunk_overlap=200):
    headers_to_split_on = [
        ("#", "Header 1"),
        ("##", "Header 2"),
        ("###", "Header 3"),
    ]

    markdown_splitter = MarkdownHeaderTextSplitter(headers_to_split_on=headers_to_split_on, strip_headers=False)
    md_header_splits = markdown_splitter.split_text(content)

    text_splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size,chunk_overlap=chunk_overlap)
    chunks = text_splitter.split_documents(md_header_splits)
    return chunks

"""
## Test : 
print("---- QUICK TESTS ----")
folder=Path(data_folder)
for file_path in folder.iterdir():
    if file_path.is_file() and file_path.suffix.lower() ==".md":
        print(f"Found md file: {file_path}")
        print(f"Loading")
        md_content=load_md_doc(file_path)
        print(f"Chunking")
        md_chunks=chunk_document(md_content)
        print(f"---- Chunks for file {file_path}----")
        print(md_chunks)
        print(f"---- End Chunks for file {file_path}----")
"""