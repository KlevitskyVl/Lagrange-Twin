
from langchain.tools import tool
from langchain_postgres import PGVectorStore
from langchain_openai import OpenAIEmbeddings
from langchain_postgres import PGEngine
from core.config import settings



embeddings = OpenAIEmbeddings(
    model="text-embedding-3-small"
)

engine = PGEngine.from_connection_string(
    url=settings.database_url
)

vector_store = PGVectorStore.create_sync(
    engine=engine,
    embedding_service=embeddings,
    table_name="corporate_documents",
    metadata_columns=["tenant_id", "department"],
)


@tool
def search_corporate_documents(query: str) -> str:

    if not query.strip():
            return "Please provide a search query."


    search_filter = {"$and": conditions}

    results = vector_store.similarity_search(
        query=query,
        k=5,
        filter=search_filter
    )

    if not results:
        return "No relevant corporate documents found."

    output = []

    for i, doc in enumerate(results, 1):
        output.append(
            f"""
SOURCE {i}
Document: {doc.metadata.get('document_name', 'Unknown')}
Department: {doc.metadata.get('department', 'Unknown')}
Page: {doc.metadata.get('page', 'N/A')}

Content:
{doc.page_content}
"""
        )

        return "\n\n---\n\n".join(output)