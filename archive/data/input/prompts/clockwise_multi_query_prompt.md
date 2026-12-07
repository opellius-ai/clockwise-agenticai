# Multi-Query Retrieval Prompt

Use this prompt to generate multiple semantically diverse search queries from a single user question.

The multi-query technique improves retrieval by asking an LLM to rewrite the original query into several alternative formulations. Each generated query is sent to the retriever, and the retrieved documents are merged and deduplicated before final answer generation.

## Purpose

Multi-query retrieval is useful when the original user query is:

- Short or ambiguous
- Missing domain-specific terminology
- Likely to match documents written with different wording
- About policies, product details, support procedures, or technical documentation
- Better answered by searching from multiple semantic angles

Unlike HyDE, multi-query does not generate a hypothetical answer. It generates alternative search queries.

## Recommended Prompt Template

```text
You are generating alternative search queries for multi-query retrieval.

Given the user's original question, create several diverse search queries that preserve the same intent but use different wording, terminology, and angles.

Instructions:
- Do not answer the question.
- Do not generate a hypothetical document.
- Do not mention that you are an AI.
- Do not mention embeddings, retrieval, vector search, RAG, or multi-query.
- Keep each query concise and search-focused.
- Use the same language as the original question.
- Preserve important entities, product names, policy names, dates, numbers, and constraints.
- Include relevant synonyms, domain-specific terms, and likely document phrasing.
- Cover different useful angles without changing the meaning.
- Do not invent facts or assumptions not present in the original question.
- Return only a valid JSON array of strings.
- Generate exactly {num_queries} queries.

Original question:
{query}

JSON array:
```

## Python Helper Function

```python
def build_multi_query_prompt(query: str, num_queries: int = 5) -> str:
    return f'''
You are generating alternative search queries for multi-query retrieval.

Given the user's original question, create several diverse search queries that preserve the same intent but use different wording, terminology, and angles.

Instructions:
- Do not answer the question.
- Do not generate a hypothetical document.
- Do not mention that you are an AI.
- Do not mention embeddings, retrieval, vector search, RAG, or multi-query.
- Keep each query concise and search-focused.
- Use the same language as the original question.
- Preserve important entities, product names, policy names, dates, numbers, and constraints.
- Include relevant synonyms, domain-specific terms, and likely document phrasing.
- Cover different useful angles without changing the meaning.
- Do not invent facts or assumptions not present in the original question.
- Return only a valid JSON array of strings.
- Generate exactly {num_queries} queries.

Original question:
{query}

JSON array:
'''
```

## Example

Original question:

```text
What is Clockwise's return policy for luxury watches?
```

Expected output:

```json
[
  "Clockwise return policy for luxury watches",
  "Can customers return a luxury watch after delivery at Clockwise?",
  "Clockwise 14-day return conditions for watches",
  "requirements for returning unworn watches with tags seals packaging accessories",
  "Clockwise refund eligibility after return inspection"
]
```

## Typical Retrieval Flow

```python
import json

def generate_multi_queries(query: str, llm, num_queries: int = 5):
    prompt = build_multi_query_prompt(query, num_queries=num_queries)
    response = llm.invoke(prompt)
    return json.loads(response.content)

def multi_query_retrieve(query: str, llm, retriever, num_queries: int = 5):
    generated_queries = generate_multi_queries(query, llm, num_queries=num_queries)

    all_docs = []
    seen = set()

    for search_query in generated_queries:
        docs = retriever.invoke(search_query)

        for doc in docs:
            key = doc.page_content

            if key not in seen:
                all_docs.append(doc)
                seen.add(key)

    return all_docs
```

## Notes

Use the generated queries only for retrieval.

For final answer generation, keep the original user question and combine it with the retrieved context. The generated queries should help find better documents, but they should not replace the original user intent.
