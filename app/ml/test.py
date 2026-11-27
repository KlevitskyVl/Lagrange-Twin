from langchain.agents import create_agent
from langchain.agents.middleware import (
    HumanInTheLoopMiddleware,
)
from langgraph.checkpoint.postgres import PostgresSaver

with PostgresSaver.from_conn_string(DB_URI) as checkpointer:
    checkpointer.setup()

    agent = create_agent(
        model="",
        tools=[],
        middleware=[
            HumanInTheLoopMiddleware(
                interrupt_on={
                    "your_tool": True
                }
            )
        ],
        checkpointer=checkpointer,
    )