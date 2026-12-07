## CrewAI Agent — standalone entrypoint
# For API usage see crewai_crew_builder.py + app/api/routes/concierge.py

from app.agents.customer_support_agent.crewai_crew_builder import build_crew
from app.vectorstore.retrieval.simple_rag import build_rag_chain, load_vector_db

if __name__ == "__main__":
    vector_db = load_vector_db()
    rag_chain, retriever, answer_chain = build_rag_chain(vector_db)

    message = "I want information about this clock https://localhost:5190/collection/1"
    crew = build_crew(message=message, rag_chain=rag_chain, retriever=retriever, answer_chain=answer_chain, vector_db=vector_db)

    result = crew.kickoff()
    print("\nSupport Response:\n")
    print(result)
