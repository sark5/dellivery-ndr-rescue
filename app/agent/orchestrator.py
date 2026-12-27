import re
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.agent.intent_classifier import Intent
from app.agent.message_parser import parse_message
from app.agent.policy.confirmation import can_confirm
from app.agent.response_generator import (
    abuse_close_message,
    no_promise_message,
    opt_out_message,
)
from app.agent.state_machine import ConversationState, Event, transition

IST = ZoneInfo("Asia/Kolkata")


_SLOT_ALIASES = {
    "morning": "morning",
    "subah": "morning",
    "सुबह": "morning",
    "காலை": "morning",
    "afternoon": "afternoon",
    "dopahar": "afternoon",
    "दोपहर": "afternoon",
    "மதியம்": "afternoon",
    "evening": "evening",
    "shaam": "evening",
    "शाम": "evening",
    "மாலை": "evening",
}

_TERMINAL_STATES = {
    ConversationState.OPTED_OUT,
    ConversationState.CLOSED_ABUSE,
    ConversationState.CLOSED_RTO,
    ConversationState.HUMAN_TAKEOVER,
    ConversationState.EXPIRED_NO_REPLY,
}


@dataclass
class AgentResult:
    """Outcome produced by a single turn of the conversation agent."""

    text: str
    state: str
    intent: str
    action: dict | None = None


@dataclass
class AgentSession:
    """Mutable state for an active NDR rescue conversation."""

    awb: str
    reason_code: str
    language: str = "en"
    conversation_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    state: ConversationState = ConversationState.INITIATED
    slot_draft: dict = field(default_factory=dict)
    address_draft: dict = field(default_factory=dict)
    pending_outcome: dict | None = None
    confirmation_version: int = 0
    history: list[dict] = field(default_factory=list)


def _extract_date_expression(text: str) -> str | None:
    lowered = text.lower()
    today = datetime.now(IST).date()

    candidates: list[tuple[int, str]] = []

    for m in re.finditer(r"\b\d{4}-\d{2}-\d{2}\b", text):
        candidates.append((m.start(), m.group(0)))

    for m in re.finditer(r"\b(\d{1,2})[-/](\d{1,2})[-/](\d{2,4})\b", text):
        day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if year < 100:
            year += 2000
        try:
            candidates.append((m.start(), date(year, month, day).isoformat()))
        except ValueError:
            pass

    for m in re.finditer(r"\bparso\b|\bday after tomorrow\b|परसों", lowered):
        candidates.append((m.start(), (today + timedelta(days=2)).isoformat()))

    for m in re.finditer(r"\btomorrow\b|\btommorw\b|\btommorrow\b|\btomorow\b|\btmrw\b|\bkal\b|कल|நாளை", lowered):
        candidates.append((m.start(), "tomorrow"))

    for m in re.finditer(r"\btoday\b|\baaj\b|आज|இன்று", lowered):
        candidates.append((m.start(), "today"))

    if not candidates:
        return None

    # Prefer the last mentioned date in the message (e.g. "I have a meeting on 29-12-2026, reschedule to tomorrow")
    candidates.sort(key=lambda item: item[0])
    return candidates[-1][1]


def _localized(language: str, messages: dict[str, str]) -> str:
    return messages.get(language, messages["en"])


def _extract_slot(text: str) -> str | None:
    lowered = text.lower()
    for token, canonical in _SLOT_ALIASES.items():
        if token in lowered:
            return canonical
    return None


class RuleBasedAgent:
    """Deterministic rule-based orchestrator that owns state and confirmation."""

    def start(
        self,
        awb: str,
        reason_code: str,
        language: str = "en",
        conversation_id: str | None = None,
    ) -> tuple[AgentSession, AgentResult]:
        """Initialize a new NDR conversation session and return a reason- and language-specific prompt."""
        session = AgentSession(
            awb=awb,
            reason_code=reason_code,
            language=language,
            conversation_id=conversation_id or str(uuid.uuid4()),
            state=ConversationState.INITIATED,
        )
        code = (reason_code or "").upper()
        if "ADDRESS" in code:
            text = _localized(
                language,
                {
                    "en": f"Hi! We couldn't deliver shipment {awb} due to an address issue. Please share your updated address, landmark, city, and 6-digit pincode.",
                    "hi": f"नमस्ते! पता सही न होने के कारण शिपमेंट {awb} डिलीवर नहीं हो सका। कृपया नया पता, लैंडमार्क, शहर और 6-अंकों का पिनकोड साझा करें।",
                    "hinglish": f"Hi! Address issue ki wajah se shipment {awb} deliver nahi ho paya. Please updated address, landmark, city aur 6-digit pincode share karein.",
                    "ta": f"வணக்கம்! முகவரி சிக்கல் காரணமாக {awb} டெலிவரி செய்ய முடியவில்லை. தயவுசெய்து புதிய முகவரி, அடையாள இடம், நகரம் மற்றும் 6-இலக்க பின்கோடைப் பகிரவும்.",
                },
            )
        elif "COD" in code or "PAYMENT" in code or "CASH" in code:
            text = _localized(
                language,
                {
                    "en": f"Hi! Delivery of shipment {awb} failed due to a COD payment issue. Would you like to switch to prepaid online payment or reschedule delivery?",
                    "hi": f"नमस्ते! COD भुगतान की समस्या के कारण शिपमेंट {awb} डिलीवर नहीं हो सका। क्या आप प्रीपेड ऑनलाइन भुगतान चुनना चाहेंगे या डिलीवरी रीशेड्यूल करना चाहेंगे?",
                    "hinglish": f"Hi! COD payment issue ki wajah se {awb} deliver nahi ho paya. Kya aap prepaid online payment choose karna chahenge ya delivery reschedule karein?",
                    "ta": f"வணக்கம்! COD கட்டண சிக்கல் காரணமாக {awb} டெலிவரி ஆகவில்லை. ஆன்லைன் ப்ரீபெய்டு கட்டணத்திற்கு மாற விரும்புகிறீர்களா அல்லது மறுதேதி நிர்ணயிக்கலாமா?",
                },
            )
        else:
            text = _localized(
                language,
                {
                    "en": f"Hi! We couldn't deliver shipment {awb} ({reason_code}). Would you like to reschedule delivery, update your address, switch to prepaid, or cancel the order?",
                    "hi": f"नमस्ते! शिपमेंट {awb} ({reason_code}) की डिलीवरी नहीं हो सकी। क्या आप डिलीवरी रीशेड्यूल करना, पता बदलना, प्रीपेड चुनना या ऑर्डर रद्द करना चाहेंगे?",
                    "hinglish": f"Hi! Shipment {awb} ({reason_code}) deliver nahi ho paya. Kya aap delivery reschedule, address update, prepaid switch ya cancel karna chahenge?",
                    "ta": f"வணக்கம்! {awb} ({reason_code}) டெலிவரி செய்ய முடியவில்லை. மறுதேதி நிர்ணயிக்க, முகவரி மாற்ற, ப்ரீபெய்டுக்கு மாற அல்லது ரத்து செய்ய விரும்புகிறீர்களா?",
                },
            )
        result = AgentResult(
            text=text,
            state=session.state.value,
            intent="INITIATE",
            action=None,
        )
        return session, result

    def handle(self, session: AgentSession, message: str) -> AgentResult:
        """Process a customer message deterministically against the session state."""
        parsed = parse_message(message, fallback_language=session.language)
        if parsed.language.language:
            session.language = parsed.language.language

        if session.state in _TERMINAL_STATES:
            return AgentResult(
                text="This conversation is closed.",
                state=session.state.value,
                intent=parsed.intent.value,
                action=None,
            )

        if parsed.intent == Intent.STOP:
            session.pending_outcome = None
            session.state = transition(session.state, Event.OPT_OUT)
            return AgentResult(
                text=opt_out_message(session.language),
                state=session.state.value,
                intent=Intent.STOP.value,
                action=None,
            )

        if parsed.intent == Intent.ABUSIVE:
            session.pending_outcome = None
            session.state = transition(session.state, Event.ABUSE)
            return AgentResult(
                text=abuse_close_message(session.language),
                state=session.state.value,
                intent=Intent.ABUSIVE.value,
                action=None,
            )

        if session.state == ConversationState.AWAITING_CONFIRMATION:
            if can_confirm(session, parsed):
                session.confirmation_version = max(session.confirmation_version + 1, 1)
                action = dict(session.pending_outcome or {})
                action["confirmation_version"] = session.confirmation_version
                session.state = transition(session.state, Event.CONFIRM)
                return AgentResult(
                    text="Thank you! Your request has been confirmed and is being updated.",
                    state=session.state.value,
                    intent=Intent.AFFIRM.value,
                    action=action,
                )

            if parsed.intent == Intent.DENY:
                session.pending_outcome = None
                session.state = transition(session.state, Event.DENY)
                return AgentResult(
                    text="No problem. Please tell me how you would like to proceed with your delivery.",
                    state=session.state.value,
                    intent=Intent.DENY.value,
                    action=None,
                )

            return AgentResult(
                text="Please reply YES to confirm or NO to change your request.",
                state=session.state.value,
                intent="CONFIRMATION_REQUIRED",
                action=None,
            )

        if parsed.intent in {Intent.REFUND_REQUEST, Intent.DISCOUNT_REQUEST}:
            return AgentResult(
                text=no_promise_message(session.language),
                state=session.state.value,
                intent=parsed.intent.value,
                action=None,
            )

        if session.state == ConversationState.COLLECTING_ADDRESS and parsed.intent == Intent.UNKNOWN:
            raw_addr = parsed.normalized_text
            pin_match = re.search(r"\b([1-9][0-9]{5})\b", raw_addr)
            pincode = pin_match.group(1) if pin_match else ""
            landmark_match = re.search(r"\bnear\s+([^,]+)", raw_addr, flags=re.IGNORECASE)
            landmark = landmark_match.group(1).strip() if landmark_match else "Main landmark"
            parts = [p.strip() for p in raw_addr.split(",") if p.strip()]
            city = parts[-2] if len(parts) >= 3 else (parts[-1] if len(parts) >= 2 else "City")
            city = re.sub(r"\b[1-9][0-9]{5}\b", "", city).strip(" -") or "City"
            line1 = parts[0] if parts else raw_addr
            addr_data = {
                "line1": line1,
                "landmark": landmark,
                "city": city,
                "pincode": pincode,
            }
            session.address_draft = addr_data
            session.pending_outcome = {
                "action": "address_update",
                "data": addr_data,
            }
            session.state = transition(session.state, Event.PROPOSE_OUTCOME)
            return AgentResult(
                text=f"Please confirm updating your delivery address to: {raw_addr} (YES/NO).",
                state=session.state.value,
                intent=Intent.ADDRESS_UPDATE.value,
                action=None,
            )

        if parsed.intent == Intent.ADDRESS_UPDATE:
            if session.state != ConversationState.COLLECTING_ADDRESS:
                session.state = transition(session.state, Event.ASK_ADDRESS)
            return AgentResult(
                text="Please share your updated delivery address.",
                state=session.state.value,
                intent=Intent.ADDRESS_UPDATE.value,
                action=None,
            )

        if parsed.intent == Intent.PREPAID:
            session.pending_outcome = {"action": "prepaid", "data": {}}
            session.state = transition(session.state, Event.PROPOSE_OUTCOME)
            return AgentResult(
                text="Please confirm switching this order to prepaid payment (YES/NO).",
                state=session.state.value,
                intent=Intent.PREPAID.value,
                action=None,
            )

        if parsed.intent == Intent.RTO:
            session.pending_outcome = {"action": "rto", "data": {}}
            session.state = transition(session.state, Event.PROPOSE_OUTCOME)
            return AgentResult(
                text="Please confirm cancelling this delivery (YES/NO).",
                state=session.state.value,
                intent=Intent.RTO.value,
                action=None,
            )

        date_expr = _extract_date_expression(parsed.normalized_text)
        slot = _extract_slot(parsed.normalized_text)
        if date_expr:
            session.slot_draft["date_expression"] = date_expr
        if slot:
            session.slot_draft["slot"] = slot

        effective_date = session.slot_draft.get("date_expression")
        effective_slot = session.slot_draft.get("slot")

        if (
            parsed.intent == Intent.SCHEDULE_REQUEST
            or session.state == ConversationState.COLLECTING_SLOTS
            or date_expr is not None
            or slot is not None
        ):
            if effective_date and effective_slot:
                session.pending_outcome = {
                    "action": "reattempt",
                    "data": {"date_expression": effective_date, "slot": effective_slot},
                }
                session.state = transition(session.state, Event.PROPOSE_OUTCOME)
                confirm_text = _localized(
                    session.language,
                    {
                        "en": f"Please confirm rescheduling delivery for {effective_date} ({effective_slot}) (YES/NO).",
                        "hi": f"कृपया {effective_date} ({effective_slot}) के लिए डिलीवरी रीशेड्यूल की पुष्टि करें (YES/NO)।",
                        "hinglish": f"Please confirm karein: {effective_date} ({effective_slot}) ko delivery reschedule kar dein? (YES/NO)",
                        "ta": f"{effective_date} ({effective_slot}) அன்று டெலிவரியை மீண்டும் திட்டமிட உறுதிப்படுத்தவும் (YES/NO).",
                    },
                )
                return AgentResult(
                    text=confirm_text,
                    state=session.state.value,
                    intent=Intent.SCHEDULE_REQUEST.value,
                    action=None,
                )

            if session.state != ConversationState.COLLECTING_SLOTS:
                session.state = transition(session.state, Event.ASK_SLOTS)

            if effective_date and not effective_slot:
                ask_slot = _localized(
                    session.language,
                    {
                        "en": f"Got it ({effective_date}). Which time slot works best: morning, afternoon, or evening?",
                        "hi": f"ठीक है ({effective_date})। कौन सा समय सही रहेगा: सुबह, दोपहर या शाम?",
                        "hinglish": f"Theek hai ({effective_date}). Kaunsa time slot sahi rahega: morning, afternoon ya evening?",
                        "ta": f"சரி ({effective_date}). எந்த நேரம் பொருத்தமாக இருக்கும்: காலை, மதியம் அல்லது மாலை?",
                    },
                )
                return AgentResult(
                    text=ask_slot,
                    state=session.state.value,
                    intent=Intent.SCHEDULE_REQUEST.value,
                    action=None,
                )

            if effective_slot and not effective_date:
                ask_date = _localized(
                    session.language,
                    {
                        "en": f"Got it ({effective_slot}). Which date should we schedule delivery for (e.g. today, tomorrow, or YYYY-MM-DD)?",
                        "hi": f"ठीक है ({effective_slot})। किस तारीख को डिलीवरी कर दें?",
                        "hinglish": f"Theek hai ({effective_slot}). Kis date ko delivery schedule karein (today, tomorrow, parso ya DD-MM-YY)?",
                        "ta": f"சரி ({effective_slot}). எந்த தேதியில் டெலிவரி செய்யலாம்?",
                    },
                )
                return AgentResult(
                    text=ask_date,
                    state=session.state.value,
                    intent=Intent.SCHEDULE_REQUEST.value,
                    action=None,
                )

            ask_both = _localized(
                session.language,
                {
                    "en": "Please share both a preferred date and time slot (morning, afternoon, or evening).",
                    "hi": "कृपया पसंदीदा तारीख और समय (सुबह, दोपहर या शाम) बताएं।",
                    "hinglish": "Please apni preferred date aur time slot (morning, afternoon ya evening) batayein.",
                    "ta": "தயவுசெய்து விருப்பமான தேதி மற்றும் நேரத்தை (காலை, மதியம் அல்லது மாலை) பகிரவும்.",
                },
            )
            return AgentResult(
                text=ask_both,
                state=session.state.value,
                intent=Intent.SCHEDULE_REQUEST.value,
                action=None,
            )

        return AgentResult(
            text="I can help reschedule your delivery, update your address, switch to prepaid, or cancel the order.",
            state=session.state.value,
            intent=parsed.intent.value,
            action=None,
        )

    def mark_write_succeeded(self, session: AgentSession) -> AgentResult:
        """Transition session out of WRITING_TMS once TMS writeback is confirmed."""
        action_name = (session.pending_outcome or {}).get("action")
        if session.state == ConversationState.WRITING_TMS:
            event = Event.TMS_RTO if action_name == "rto" else Event.TMS_SUCCESS
            session.state = transition(session.state, event)
        session.pending_outcome = None
        session.slot_draft = {}
        session.address_draft = {}
        text = (
            "Your order cancellation has been confirmed with our delivery partner."
            if action_name == "rto"
            else "Your delivery update has been confirmed with our delivery partner."
        )
        return AgentResult(
            text=text,
            state=session.state.value,
            intent="WRITE_SUCCEEDED",
            action=None,
        )
