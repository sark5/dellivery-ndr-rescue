
from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings

from app.agent.orchestrator import RuleBasedAgent
from app.agent.hybrid_orchestrator import HybridConversationAgent

from app.agent.llm.client import LLMClient
from app.agent.llm.fallback import HybridInterpreter

from app.agent.rag.retriever import KnowledgeRetriever


@dataclass
class AgentRuntime:

    agent: HybridConversationAgent

    llm_client: LLMClient | None

    async def close(self):

        if self.llm_client is not None:
            await self.llm_client.close()


def create_agent_runtime() -> AgentRuntime:

    knowledge_root = (
        Path(__file__).resolve().parent / "knowledge"
    )

    retriever = KnowledgeRetriever(
        knowledge_root=knowledge_root
    )

    llm_client = None

    if settings.llm_enabled:

        llm_client = LLMClient(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            timeout=settings.llm_timeout_seconds
        )

    interpreter = HybridInterpreter(
        llm_client=llm_client,
        retriever=retriever
    )

    rule_agent = RuleBasedAgent()

    hybrid_agent = HybridConversationAgent(
        rule_agent=rule_agent,
        interpreter=interpreter
    )

    return AgentRuntime(
        agent=hybrid_agent,
        llm_client=llm_client
    )
