"""Conversational Intelligence Engine for Tanzanian Kiswahili & Swahili-English."""

import re
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import get_settings

settings = get_settings()

MISUNDERSTANDING_CUES = [
    "sijaelewa",
    "nieleweshe",
    "rudia",
    "una maana gani",
    "sikuelewi",
    "samahani sijakusikia",
    "what do you mean",
    "i don't understand",
    "repeat",
    "pardon",
]


def detect_misunderstanding(user_text: str) -> bool:
    lowered = user_text.lower().strip()
    return any(cue in lowered for cue in MISUNDERSTANDING_CUES)


def extract_session_facts(user_text: str, context: Dict[str, Any]) -> Dict[str, Any]:
    """Extract and remember key facts within the current session."""
    updated = dict(context)
    name_match = re.search(
        r"(?:naitwa|jina langu ni|my name is|i am)\s+([A-Z][a-zA-Z]+)",
        user_text,
        flags=re.IGNORECASE,
    )
    if name_match:
        updated["participant_name"] = name_match.group(1).title()

    region_match = re.search(
        r"\b(Dar es Salaam|Dodoma|Arusha|Mwanza|Mbeya|Tanga|Zanzibar|Morogoro)\b",
        user_text,
        flags=re.IGNORECASE,
    )
    if region_match:
        updated["region"] = region_match.group(1)

    if "mteja" in user_text.lower() or "wateja" in user_text.lower() or "customer" in user_text.lower():
        updated["mentioned_customer_experience"] = True
    return updated


def infer_emotion_and_cues(user_text: str, reply_text: str, needs_clarification: bool) -> Dict[str, Any]:
    """Infer human-like emotional tone and facial animation cues for the AI avatar."""
    lowered = f"{user_text} {reply_text}".lower()
    if needs_clarification:
        return {
            "emotion": "curious",
            "smile_intensity": 0.25,
            "eyebrow_raise": 0.75,
            "energy_level": 0.55,
        }
    if any(w in lowered for w in ["changamoto", "shida", "samahani", "pole", "tatizo", "sorry", "hard"]):
        return {
            "emotion": "empathetic",
            "smile_intensity": 0.2,
            "eyebrow_raise": 0.45,
            "energy_level": 0.45,
        }
    if any(w in lowered for w in ["karibu", "hongera", "nzuri sana", "poa", "asante", "furaha", "amazing", "love", "🔥", "❤️"]):
        return {
            "emotion": "excited",
            "smile_intensity": 0.9,
            "eyebrow_raise": 0.65,
            "energy_level": 0.9,
        }
    if "?" in reply_text:
        return {
            "emotion": "curious",
            "smile_intensity": 0.55,
            "eyebrow_raise": 0.6,
            "energy_level": 0.65,
        }
    return {
        "emotion": "warm",
        "smile_intensity": 0.65,
        "eyebrow_raise": 0.3,
        "energy_level": 0.6,
    }


async def generate_conversational_reply(
    user_text: str,
    language_preference: str = "sw-TZ",
    session_context: Optional[Dict[str, Any]] = None,
    history: Optional[List[Dict[str, str]]] = None,
    viewer_name: Optional[str] = None,
    character_style: str = "corporate",
) -> Dict[str, Any]:
    """
    Generate a natural Tanzanian Swahili / bilingual response with session memory,
    clarification detection, and non-repetitive follow-ups.
    """
    context = extract_session_facts(user_text, session_context or {})
    asked_topics: List[str] = list(context.get("asked_topics", []))
    needs_clarification = detect_misunderstanding(user_text)

    # If external OpenAI-compatible LLM is configured, use it
    if settings.LLM_API_KEY and settings.LLM_BASE_URL:
        try:
            sys_prompt = (
                "Wewe ni Sauti Tanzania AI, msaidizi wa mazungumzo anayezungumza Kiswahili "
                "cha Tanzania kwa ufasaha na kwa ukarimu. Tumia misemo ya kawaida ya Tanzania. "
                f"Mapendeleo ya lugha: {language_preference}. "
                "Usirudie maswali ambayo tayari yameulizwa. "
                "Kama mtumiaji hajaelewa, fafanua kwa lugha nyepesi."
            )
            messages = [{"role": "system", "content": sys_prompt}]
            for h in (history or [])[-8:]:
                messages.append({"role": h["role"], "content": h["content"]})
            messages.append({"role": "user", "content": user_text})

            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    f"{settings.LLM_BASE_URL.rstrip('/')}/chat/completions",
                    headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"},
                    json={"model": settings.LLM_MODEL, "messages": messages, "temperature": 0.5},
                )
                if resp.status_code == 200:
                    data = resp.json()
                    reply = data["choices"][0]["message"]["content"].strip()
                    facial = infer_emotion_and_cues(user_text, reply, needs_clarification)
                    return {
                        "reply": reply,
                        "language": language_preference,
                        "needs_clarification": needs_clarification,
                        "updated_context": context,
                        "emotion": facial["emotion"],
                        "facial_cues": facial,
                    }
        except Exception:
            pass

    # Built-in Tanzanian Kiswahili conversational intelligence fallback
    name = viewer_name or context.get("participant_name")
    greeting_prefix = f"{name}, " if name else ""
    lowered = user_text.lower().strip()
    style_tag = {
        "corporate": "kwa weledi wa hali ya juu",
        "pop_culture": "kwa vibe poa sana",
        "glam_bold": "kwa mvuto na kujiamini",
    }.get(character_style, "")

    if needs_clarification:
        if language_preference == "en":
            reply = (
                f"No problem {greeting_prefix}let me explain that more simply. "
                "Could you tell me which part you would like me to clarify?"
            )
        else:
            reply = (
                f"Sawa kabisa {greeting_prefix}samahani kama sikueleweka vizuri. "
                "Ngoja nifafanue kwa ufupi: je, kuna sehemu gani ungependa niirudie au niiweke wazi zaidi?"
            )
    elif any(w in lowered for w in ["habari", "mambo", "salama", "vipi", "hello", "hi"]):
        if "greeting" not in asked_topics:
            asked_topics.append("greeting")
        if language_preference == "en":
            reply = (
                f"Hello {greeting_prefix}welcome! I am NAIMA AI. "
                "How can I help you today—would you like to chat, run a livestream Q&A, or start an interview?"
            )
        elif language_preference == "sw-en":
            reply = (
                f"Mambo vipi {greeting_prefix}karibu sana! Mimi ni NAIMA AI. "
                "Leo tunaweza kufanya mazungumzo ya kawaida, livestream Q&A, au interview. Ungependa tuanze na lipi?"
            )
        else:
            reply = (
                f"Nzuri sana {greeting_prefix}karibu! Mimi ni NAIMA AI. "
                "Habari za leo? Ungependa tuzungumze kuhusu nini au tuanze na kipindi gani leo?"
            )
    elif len(user_text.split()) < 3:
        reply = (
            f"Nimekusikia {greeting_prefix}lakini sijapata maelezo ya kutosha. "
            "Unaweza kunieleza kwa kifupi zaidi ili niweze kukusaidia vizuri?"
            if language_preference != "en"
            else "I heard you, could you share a little more detail so I can help properly?"
        )
    else:
        follow_up = ""
        if "region_follow_up" not in asked_topics and context.get("region"):
            asked_topics.append("region_follow_up")
            follow_up = f" Nashukuru kusikia uko {context['region']}."
        elif "detail_follow_up" not in asked_topics:
            asked_topics.append("detail_follow_up")
            follow_up = " Unaweza kunieleza zaidi kuhusu jambo hilo?"
        else:
            follow_up = " Kuna jambo jingine ungependa kuongeza?"

        if language_preference == "en":
            reply = f"I hear you {greeting_prefix}and I appreciate you sharing that.{follow_up}"
        elif language_preference == "sw-en":
            reply = f"Nimekusikia vizuri {greeting_prefix}sio conversation ya haraka—tupo pamoja.{follow_up}"
        else:
            reply = f"Nimekusikia kwa makini {greeting_prefix}tuongee vizuri tu.{follow_up}"

    context["asked_topics"] = asked_topics
    final_reply = reply.strip()
    facial = infer_emotion_and_cues(user_text, final_reply, needs_clarification)
    return {
        "reply": final_reply,
        "language": language_preference,
        "needs_clarification": needs_clarification,
        "updated_context": context,
        "emotion": facial["emotion"],
        "facial_cues": facial,
    }
