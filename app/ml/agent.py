from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg_pool import ConnectionPool

from app.core.config import settings
from app.ml.tools import rag, read_inbox, send_email

db_url = settings.database_url.replace("postgresql+asyncpg://", "postgresql://")

pool = ConnectionPool(
    conninfo=db_url,
    max_size=10,
    kwargs={"autocommit": True, "prepare_threshold": 0},
)

checkpointer = PostgresSaver(pool)
checkpointer.setup()

agent = create_agent(
    model="openai:gpt-4.1-mini",
    tools=[
        read_inbox.read_inbox,
        send_email.send_email,
        rag.search_corporate_documents,
    ],
    middleware=[
        HumanInTheLoopMiddleware(
            interrupt_on={
                "send_email": True,
            }
        )
    ],
    checkpointer=checkpointer,
)