def _pick(language: str, messages: dict[str, str]) -> str:
    return messages.get(language, messages["en"])


def no_promise_message(language: str = "en") -> str:
    """Return a policy-safe response declining unauthorized refund/discount promises."""
    return _pick(
        language,
        {
            "en": "I can't approve refunds or discounts directly, but I can help reschedule delivery, update your address, or switch to prepaid.",
            "hi": "मैं सीधे रिफंड या डिस्काउंट की पुष्टि नहीं कर सकता, लेकिन डिलीवरी रीशेड्यूल करने, पता बदलने या प्रीपेड चुनने में मदद कर सकता हूँ।",
            "hinglish": "Main directly refund ya discount approve nahi kar sakta, par delivery reschedule, address update ya prepaid mein help kar sakta hoon.",
            "ta": "நான் நேரடியாக பணத்தைத் திரும்பப் பெறவோ தள்ளுபடியோ வழங்க முடியாது, ஆனால் டெலிவரியை மீண்டும் திட்டமிடவோ முகவரியை மாற்றவோ உதவ முடியும்.",
        },
    )


def abuse_close_message(language: str = "en") -> str:
    """Return a polite closing message when a conversation is closed due to abuse."""
    return _pick(
        language,
        {
            "en": "We are closing this chat due to inappropriate language. Please reach out to support if you need further help.",
            "hi": "अनुचित भाषा के कारण यह चैट बंद की जा रही है। अधिक सहायता के लिए कृपया सपोर्ट से संपर्क करें।",
            "hinglish": "Inappropriate language ki wajah se yeh chat band ki ja rahi hai. Help ke liye support se contact karein.",
            "ta": "தகாத மொழி காரணமாக இந்த உரையாடல் மூடப்படுகிறது. மேலும் உதவிக்கு ஆதரவைத் தொடர்பு கொள்ளவும்.",
        },
    )


def opt_out_message(language: str = "en") -> str:
    """Return a confirmation message for opt-out requests."""
    return _pick(
        language,
        {
            "en": "You have been opted out of further delivery messages.",
            "hi": "आपको आगे के डिलीवरी संदेशों से ऑप्ट-आउट कर दिया गया है।",
            "hinglish": "Aapko aage ke delivery messages se opt-out kar diya gaya hai.",
            "ta": "மேலும் டெலிவரி செய்திகளிலிருந்து நீங்கள் நீக்கப்பட்டுள்ளீர்கள்.",
        },
    )
