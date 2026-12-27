
from dataclasses import dataclass
from datetime import datetime

from app.agent.orchestrator import (
    RuleBasedAgent,
    AgentSession,
    AgentResult
)

from app.agent.intent_classifier import Intent
from app.agent.llm.fallback import HybridInterpreter

from app.agent.llm.schemas import CustomerIntent

from app.agent.policy.validator import (
    validate_interpretation
)

from app.agent.policy.action_guard import validate_llm_reply

from app.agent.response_generator import (
    no_promise_message,
    abuse_close_message
)

from app.agent.state_machine import (
    ConversationState,
    Event,
    transition
)


@dataclass
class HybridAgentResponse:

    response: AgentResult

    source: str

    policy_reason: str | None = None


class HybridConversationAgent:

    def __init__(
        self,
        rule_agent: RuleBasedAgent,
        interpreter: HybridInterpreter
    ):

        self.rule_agent = rule_agent
        self.interpreter = interpreter

    def _localized_command(
        self,
        session: AgentSession,
        action: str,
        data: dict
    ) -> str:

        language = session.language

        if action == "reattempt":

            slots = {
                "en": {
                    "morning": "morning",
                    "afternoon": "afternoon",
                    "evening": "evening"
                },
                "hi": {
                    "morning": "सुबह",
                    "afternoon": "दोपहर",
                    "evening": "शाम"
                },
                "hinglish": {
                    "morning": "subah",
                    "afternoon": "dopahar",
                    "evening": "shaam"
                },
                "ta": {
                    "morning": "காலை",
                    "afternoon": "மதியம்",
                    "evening": "மாலை"
                }
            }

            slot = slots.get(
                language,
                slots["en"]
            )[data["slot"]]

            return f"{data['date']} {slot}"

        if action == "prepaid":

            commands = {
                "en": "I want prepaid",
                "hi": "प्रीपेड चाहिए",
                "hinglish": "prepaid chahiye",
                "ta": "ஆன்லைனில் பணம் செலுத்த விரும்புகிறேன்"
            }

            return commands.get(
                language,
                commands["en"]
            )

        if action == "rto":

            commands = {
                "en": "Please cancel my order",
                "hi": "ऑर्डर रद्द करो",
                "hinglish": "order cancel kar do",
                "ta": "ஆர்டரை ரத்து செய்யுங்கள்"
            }

            return commands.get(
                language,
                commands["en"]
            )

        if action == "address_update":

            commands = {
                "en": "change address",
                "hi": "पता बदलना",
                "hinglish": "address change karna",
                "ta": "முகவரி மாற்ற"
            }

            return commands.get(
                language,
                commands["en"]
            )

        raise ValueError(
            f"Unsupported action: {action}"
        )

    def _clarification(
        self,
        session: AgentSession,
        reply: str | None = None
    ) -> AgentResult:

        if validate_llm_reply(reply):

            text = reply

        else:

            messages = {
                "en": "Could you explain your delivery preference in a little more detail?",
                "hi": "कृपया अपनी डिलीवरी की पसंद थोड़ी और स्पष्ट करें।",
                "hinglish": "Please apni delivery preference thodi aur clearly bataiye.",
                "ta": "உங்கள் டெலிவரி விருப்பத்தை இன்னும் தெளிவாகத் தெரிவிக்கவும்."
            }

            text = messages.get(
                session.language,
                messages["en"]
            )

        return AgentResult(
            text=text,
            state=session.state.value,
            intent="CLARIFICATION_REQUIRED"
        )

    async def handle(
        self,
        session: AgentSession,
        message: str,
        *,
        brand_id: str = "default",
        allowed_actions: list[str] | None = None,
        known_names: list[str] | None = None,
        now: datetime | None = None
    ) -> HybridAgentResponse:

        # The existing deterministic engine owns all
        # exact confirmations, corrections and STOP messages.
        if (
            session.state == ConversationState.AWAITING_CONFIRMATION
            or session.state in {
                ConversationState.OPTED_OUT,
                ConversationState.CLOSED_ABUSE,
                ConversationState.CLOSED_RTO,
                ConversationState.HUMAN_TAKEOVER,
                ConversationState.EXPIRED_NO_REPLY
            }
        ):

            result = self.rule_agent.handle(
                session,
                message
            )

            return HybridAgentResponse(
                response=result,
                source="rules"
            )

        # First run the existing rule + LLM fallback.
        interpreted = await self.interpreter.interpret(
            message=message,
            fallback_language=session.language,
            brand_id=brand_id,
            known_names=known_names
        )

        # Known messages stay on the deterministic path.
        if interpreted.source != "llm":

            if (
                interpreted.source == "rules_fallback"
                and interpreted.rule_result.intent == Intent.DELIVERY_QUESTION
                and getattr(self.interpreter, "retriever", None) is not None
            ):

                chunks = self.interpreter.retriever.retrieve(
                    message,
                    brand_id=brand_id,
                    top_k=1
                )

                if chunks:

                    raw = chunks[0].split("Content:", 1)[-1].strip()
                    sections = [
                        s.strip()
                        for s in raw.split("\n## ")
                        if s.strip()
                    ]
                    query_words = {
                        w
                        for w in message.lower().split()
                        if len(w) > 2
                    }
                    best_section = raw
                    best_overlap = -1
                    for sec in sections:
                        lines = sec.splitlines()
                        sec_body = "\n".join(
                            l for l in lines
                            if not l.startswith("#")
                        ).strip()
                        if not sec_body:
                            continue
                        overlap = sum(
                            1 for w in query_words if w in sec.lower()
                        )
                        if overlap > best_overlap:
                            best_overlap = overlap
                            best_section = sec_body

                    body = best_section.strip()
                    if len(body) > 450:
                        body = body[:447].rstrip() + "..."

                    if validate_llm_reply(body):

                        return HybridAgentResponse(
                            response=AgentResult(
                                text=body,
                                state=session.state.value,
                                intent="DELIVERY_ANSWER"
                            ),
                            source="rag_fallback"
                        )

            result = self.rule_agent.handle(
                session,
                message
            )

            return HybridAgentResponse(
                response=result,
                source=interpreted.source
            )

        interpretation = interpreted.llm_result

        if interpretation is None:

            return HybridAgentResponse(
                response=self._clarification(session),
                source="rules_fallback"
            )

        # Validate every LLM interpretation against
        # deterministic permissions and constraints.
        decision = validate_interpretation(
            interpretation=interpretation,
            retrieved_context=interpreted.retrieved_context,
            allowed_actions=allowed_actions or [
                "reattempt",
                "address_update",
                "prepaid",
                "rto"
            ],
            now=now
        )

        if decision.route == "ANSWER":

            return HybridAgentResponse(
                response=AgentResult(
                    text=decision.reply,
                    state=session.state.value,
                    intent="DELIVERY_ANSWER"
                ),
                source="llm_rag",
                policy_reason=decision.reason
            )

        if decision.route == "SAFE_RESPONSE":

            return HybridAgentResponse(
                response=AgentResult(
                    text=no_promise_message(session.language),
                    state=session.state.value,
                    intent=interpretation.intent.value
                ),
                source="policy",
                policy_reason=decision.reason
            )

        if decision.route == "REDIRECT":

            return HybridAgentResponse(
                response=self.rule_agent.handle(
                    session,
                    "tell me a joke"
                ),
                source="policy",
                policy_reason=decision.reason
            )

        if decision.route == "HUMAN":

            if session.state in {
                ConversationState.INITIATED,
                ConversationState.COLLECTING_SLOTS,
                ConversationState.COLLECTING_ADDRESS,
                ConversationState.AWAITING_CONFIRMATION
            }:

                session.state = transition(
                    session.state,
                    Event.HUMAN_TAKEOVER
                )

            return HybridAgentResponse(
                response=AgentResult(
                    text=(
                        "I'll refer your request to our "
                        "support team for assistance."
                    ),
                    state=session.state.value,
                    intent="HUMAN_HANDOFF"
                ),
                source="policy",
                policy_reason=decision.reason
            )

        if decision.route == "ACTION":

            synthetic_message = self._localized_command(
                session,
                decision.action,
                decision.data or {}
            )

            # This creates only a proposal in the existing agent.
            # TMS operations are not executed here.
            result = self.rule_agent.handle(
                session,
                synthetic_message
            )

            return HybridAgentResponse(
                response=result,
                source="llm_validated",
                policy_reason=decision.reason
            )

        if decision.route == "CLARIFY":

            if decision.action == "address_update":

                result = self.rule_agent.handle(
                    session,
                    self._localized_command(
                        session,
                        "address_update",
                        {}
                    )
                )

                return HybridAgentResponse(
                    response=result,
                    source="llm_validated",
                    policy_reason=decision.reason
                )

            return HybridAgentResponse(
                response=self._clarification(
                    session,
                    interpretation.clarification_question
                ),
                source="policy",
                policy_reason=decision.reason
            )

        return HybridAgentResponse(
            response=self._clarification(session),
            source="rules_fallback",
            policy_reason="No safe route found"
        )
