"""AI Interview Engine for structured & unstructured Tanzanian Swahili interviews."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


DEFAULT_TZ_OPENING = (
    "Habari! Karibu kwenye mahojiano haya. Mimi ni msaidizi wa akili bandia. "
    "Nitakuuliza maswali machache na nitakusikiliza unapojibu. "
    "Unaweza kuzungumza kwa Kiswahili cha kawaida. Je, uko tayari kuanza?"
)

CONSENT_YES_CUES = {
    "ndiyo",
    "ndio",
    "nipo tayari",
    "niko tayari",
    "tayari",
    "sawa",
    "yes",
    "ready",
    "nakubali",
    "karibu",
}

CONSENT_NO_CUES = {"hapana", "bado", "no", "sitaki", "siwezi"}
REPEAT_OR_CORRECT_CUES = {"rudia", "badilisha", "sahihisha", "repeat", "correct"}


def is_consent_granted(text: str) -> Optional[bool]:
    lowered = text.lower().strip()
    if any(c in lowered for c in CONSENT_NO_CUES):
        return False
    if any(c in lowered for c in CONSENT_YES_CUES):
        return True
    return None


def needs_follow_up(answer_text: str, follow_up_rules: Dict[str, Any]) -> Optional[str]:
    """Decide if an intelligent follow-up question is warranted."""
    words = answer_text.strip().split()
    min_words = int(follow_up_rules.get("min_words", 6))
    lowered = answer_text.lower()

    if "wateja" in lowered or "customer" in lowered:
        return (
            "Umesema kwamba una uzoefu wa kufanya kazi na wateja. "
            "Unaweza kunieleza zaidi kuhusu changamoto kubwa uliyowahi kukutana nayo?"
        )
    if len(words) < min_words:
        return (
            "Asante kwa jibu lako fupi. Unaweza kufafanua zaidi kwa kutoa mfano halisi?"
        )
    return None


def process_interview_turn(
    session_state: Dict[str, Any],
    config: Dict[str, Any],
    participant_text: str,
) -> Dict[str, Any]:
    """
    Advance an interview session one turn at a time:
    - Enforces consent before asking questions.
    - Asks one question at a time.
    - Supports repeat / answer correction.
    - Tracks unanswered questions.
    - Produces structured summary for human review (never automated hiring decisions).
    """
    questions: List[Dict[str, Any]] = config.get("questions_json") or []
    follow_up_rules: Dict[str, Any] = config.get("follow_up_rules_json") or {}
    answers: List[Dict[str, Any]] = list(session_state.get("answers_json") or [])
    idx: int = int(session_state.get("current_question_index") or 0)
    status: str = session_state.get("status", "awaiting_consent")
    consent_granted: bool = bool(session_state.get("consent_granted", False))

    lowered = participant_text.lower().strip()

    # Step 1: Consent phase
    if not consent_granted or status == "awaiting_consent":
        decision = is_consent_granted(participant_text)
        if decision is True:
            consent_granted = True
            status = "in_progress"
            if not questions:
                status = "completed"
                return {
                    "ai_message": "Asante kwa kukubali. Mahojiano yamekamilika.",
                    "status": status,
                    "consent_granted": True,
                    "current_question_index": 0,
                    "answers_json": answers,
                    "unanswered_questions_json": [],
                    "summary_json": build_interview_summary(config, answers, []),
                }
            first_q = questions[0].get("text", "")
            return {
                "ai_message": f"Asante sana! Tuanze na swali la kwanza: {first_q}",
                "status": status,
                "consent_granted": True,
                "current_question_index": 0,
                "answers_json": answers,
                "unanswered_questions_json": [],
                "summary_json": {},
            }
        elif decision is False:
            return {
                "ai_message": (
                    "Hakuna shida kabisa. Tunaheshimu uamuzi wako. "
                    "Ukijisikia tayari wakati mwingine, karibu tena."
                ),
                "status": "declined",
                "consent_granted": False,
                "current_question_index": idx,
                "answers_json": answers,
                "unanswered_questions_json": [q.get("text", "") for q in questions],
                "summary_json": {},
            }
        else:
            return {
                "ai_message": (
                    "Kabla hatujaanza, naomba uthibitisho wako: "
                    "Je, unakubali kushiriki katika mahojiano haya na majibu yako kurekodiwa? "
                    "Jibu 'Ndiyo' au 'Hapana'."
                ),
                "status": "awaiting_consent",
                "consent_granted": False,
                "current_question_index": idx,
                "answers_json": answers,
                "unanswered_questions_json": [],
                "summary_json": {},
            }

    # Step 2: Allow participant to repeat or correct their previous answer
    if any(cue in lowered for cue in REPEAT_OR_CORRECT_CUES) and answers:
        last_ans = answers[-1]
        if "rudia" in lowered or "repeat" in lowered:
            q_text = questions[idx].get("text", "") if idx < len(questions) else last_ans["question"]
            return {
                "ai_message": f"Sawa, narudia swali: {q_text}",
                "status": "in_progress",
                "consent_granted": True,
                "current_question_index": idx,
                "answers_json": answers,
                "unanswered_questions_json": [],
                "summary_json": {},
            }
        # Correct last answer
        last_ans["answer"] = participant_text
        last_ans["corrected"] = True
        return {
            "ai_message": "Nimebadilisha na kuhifadhi jibu lako lililosahihishwa. Tuendelee?",
            "status": "in_progress",
            "consent_granted": True,
            "current_question_index": idx,
            "answers_json": answers,
            "unanswered_questions_json": [],
            "summary_json": {},
        }

    # Step 3: Record answer for current question
    if idx < len(questions):
        q_obj = questions[idx]
        q_text = q_obj.get("text", "")
        already_followed_up = any(
            a.get("question_index") == idx and a.get("follow_up_asked") for a in answers
        )
        follow_up_q = None if already_followed_up else needs_follow_up(participant_text, follow_up_rules)

        answers.append(
            {
                "question_index": idx,
                "question": q_text,
                "answer": participant_text,
                "follow_up_asked": bool(follow_up_q),
                "answered_at": datetime.now(timezone.utc).isoformat(),
            }
        )

        if follow_up_q:
            return {
                "ai_message": follow_up_q,
                "status": "in_progress",
                "consent_granted": True,
                "current_question_index": idx,
                "answers_json": answers,
                "unanswered_questions_json": [],
                "summary_json": {},
            }

        idx += 1

    # Step 4: Move to next question or complete
    if idx < len(questions):
        next_q = questions[idx].get("text", "")
        return {
            "ai_message": f"Asante. Swali linalofuata: {next_q}",
            "status": "in_progress",
            "consent_granted": True,
            "current_question_index": idx,
            "answers_json": answers,
            "unanswered_questions_json": [],
            "summary_json": {},
        }

    answered_indices = {a["question_index"] for a in answers}
    unanswered = [
        q.get("text", "")
        for i, q in enumerate(questions)
        if i not in answered_indices
    ]
    summary = build_interview_summary(config, answers, unanswered)
    return {
        "ai_message": (
            "Asante sana kwa muda wako na majibu yako mazuri! "
            "Mahojiano yamekamilika na muhtasari umehifadhiwa kwa ajili ya mapitio ya binadamu."
        ),
        "status": "completed",
        "consent_granted": True,
        "current_question_index": idx,
        "answers_json": answers,
        "unanswered_questions_json": unanswered,
        "summary_json": summary,
    }


def build_interview_summary(
    config: Dict[str, Any],
    answers: List[Dict[str, Any]],
    unanswered: List[str],
) -> Dict[str, Any]:
    """
    Generate structured interview summary for human review.
    Never makes automated hiring decisions.
    """
    themes = set()
    for a in answers:
        txt = a.get("answer", "").lower()
        if any(w in txt for w in ["mteja", "wateja", "customer", "huduma"]):
            themes.add("Huduma kwa Wateja / Customer Service")
        if any(w in txt for w in ["timu", "team", "ushirikiano"]):
            themes.add("Ushirikiano wa Timu / Teamwork")
        if any(w in txt for w in ["changamoto", "suluhisho", "challenge"]):
            themes.add("Utatuzi wa Changamoto / Problem Solving")
        if any(w in txt for w in ["uzoefu", "experience", "miaka"]):
            themes.add("Uzoefu wa Kazi / Work Experience")

    return {
        "interview_title": config.get("title", "Mahojiano"),
        "interview_type": config.get("interview_type", "general"),
        "total_answers_recorded": len(answers),
        "unanswered_questions": unanswered,
        "key_themes": sorted(themes) if themes else ["Majibu ya Jumla / General Responses"],
        "human_review_required": True,
        "automated_hiring_decision": None,  # Explicitly prohibited
        "note": "Structured summary for human review only.",
    }
