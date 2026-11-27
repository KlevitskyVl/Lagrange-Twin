from langchain.agents import create_agent
from langchain.agents.middleware import (HumanInTheLoopMiddleware)
from langgraph.checkpoint.postgres import PostgresSaver
from core.config import settings
from tools import read_inbox, send_email, rag

with PostgresSaver.from_conn_string(settings.database_url) as checkpointer:
    checkpointer.setup()

    agent = create_agent(
        model="",
        tools=[read_inbox.read_inbox, send_email.send_email, rag.search_corporate_documents],
        middleware=[
            HumanInTheLoopMiddleware(
                interrupt_on={
                    "send_email": True
                }
            )
        ],
        checkpointer=checkpointer,
    )  