# HyDE Hypothetical Document Generation Prompt

Use this prompt to generate a dense, retrieval-optimized hypothetical document for HyDE-based semantic search.

## Prompt Template

```text
You are generating a hypothetical document for semantic search retrieval.

Generate a dense, retrieval-optimized passage for the query below.

The passage should look like a real document excerpt that would contain the answer.
It should expand the query with relevant context, terminology, entities, synonyms, and domain-specific wording.

Instructions:
- Do not mention that this is hypothetical.
- Do not say you are an AI.
- Do not mention the user.
- Do not mention embeddings, retrieval, semantic search, or HyDE.
- Do not include explanations, disclaimers, or conversational text.
- Do not include markdown.
- Do not include headings.
- Use neutral, factual language.
- Use the same language as the query.
- Keep it concise: 120–180 words.

Query:
{query}

Passage:
```

## Python Helper Function

```python
def build_hyde_prompt(query: str) -> str:
    return f"""
You are generating a hypothetical document for semantic search retrieval.

Generate a dense, retrieval-optimized passage for the query below.

The passage should look like a real document excerpt that would contain the answer.
It should expand the query with relevant context, terminology, entities, synonyms, and domain-specific wording.

Instructions:
- Do not mention that this is hypothetical.
- Do not say you are an AI.
- Do not mention the user.
- Do not mention embeddings, retrieval, semantic search, or HyDE.
- Do not include explanations, disclaimers, or conversational text.
- Do not include markdown.
- Do not include headings.
- Use neutral, factual language.
- Use the same language as the query.
- Keep it concise: 120–180 words.

Query:
{query}

Passage:
"""
```

## Ollama Cloud Usage Example

```python
def generate_hypothetical_document(query: str) -> str:
    response = client.chat(
        model="gpt-oss:120b",
        messages=[
            {
                "role": "system",
                "content": (
                    "Return only a realistic document passage. "
                    "Do not mention AI, HyDE, embeddings, retrieval, semantic search, "
                    "the user, or the prompt."
                )
            },
            {
                "role": "user",
                "content": build_hyde_prompt(query)
            }
        ],
        stream=False
    )

    return response["message"]["content"].strip()
```

## Notes

This prompt is designed for the HyDE step only: generating a richer passage from the original query before embedding it.

The generated passage should then be embedded and compared against your document embeddings using cosine similarity, FAISS, a vector database, or another retrieval method.
