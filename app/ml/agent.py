from langchain.agents import create_agent
from langchain.agents.middleware import (HumanInTheLoopMiddleware)
from langgraph.checkpoint.postgres import PostgresSaver






class Agent:


    def __init__(self, checkpointer: PostgresSaver):
        self.agent = create_agent(
            model="", # TODO
            tools=[],
            middleware=[
                HumanInTheLoopMiddleware(
                    interrupt_on={
                        "": True
                    }
                )
            ],
            checkpointer=checkpointer
        )

        
        