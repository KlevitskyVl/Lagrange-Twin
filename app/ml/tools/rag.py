from langchain.tools import tool
from langchain_openai import OpenAIEmbeddings
from langchain_postgres import PGEngine, PGVectorStore

from app.core.config import settings

_vector_store: PGVectorStore | None = None


def _get_vector_store() -> PGVectorStore:
    # Ленивая инициализация, чтобы бот не падал на старте, если таблица RAG ещё не создана
    global _vector_store
    if _vector_store is None:
        embeddings = OpenAIEmbeddings(
            model="text-embedding-3-small",
            api_key=settings.openai_key,
        )
        engine = PGEngine.from_connection_string(url=settings.database_url)
        _vector_store = PGVectorStore.create_sync(
            engine=engine,
            embedding_service=embeddings,
            table_name="corporate_documents",
            metadata_columns=["tenant_id", "department"],
        )
    return _vector_store


@tool
def search_corporate_documents(query: str) -> str:
    """Search corporate documents in the knowledge base."""
    if not query.strip():
        return "Please provide a search query."

    try:
        vector_store = _get_vector_store()
        results = vector_store.similarity_search(query=query, k=5)
    except Exception as exc:
        return f"Corporate documents search is unavailable: {exc}"

    if not results:
        return "No relevant corporate documents found."

    output: list[str] = []
    for i, doc in enumerate(results, 1):
        output.append(
            f"SOURCE {i}\n"
            f"Document: {doc.metadata.get('document_name', 'Unknown')}\n"
            f"Department: {doc.metadata.get('department', 'Unknown')}\n"
            f"Page: {doc.metadata.get('page', 'N/A')}\n\n"
            f"Content:\n{doc.page_content}"
        )

    return "\n\n---\n\n".join(output)