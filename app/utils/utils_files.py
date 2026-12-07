# File utils : Mainly for loading docs

## IMPORTS
import ast
from pathlib import Path


# 1. Use a document loader to read the company_policy.txt file into the python script
def load_md_doc(doc_path:str,encoding_type:str="utf-8") -> str:
    # loads an md file through its path
    # returns its content
    with open(doc_path, "r", encoding=encoding_type) as md_file:
        md_file_content = md_file.read()
    return md_file_content

def load_md_list(md_path:str):
    content = Path(md_path).read_text(encoding="utf-8")

    examples = ast.literal_eval(content)

    print(type(examples))  # <class 'list'>
    print(len(examples))
    print(examples[0])

    return examples

def format_docs(docs):
    """
    Converts retrieved chunks into a single context string.
    """
    formatted_chunks = []
    for i, doc in enumerate(docs, start=1):
        page = doc.metadata.get("page", "unknown")

        formatted_chunks.append(
            f"\n--- Retrieved Chunk {i} | Page: {page} ---\n"
            f"{doc.page_content}"
        )

    return "\n".join(formatted_chunks)
