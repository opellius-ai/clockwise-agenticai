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
