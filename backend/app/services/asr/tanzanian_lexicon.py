"""Tanzanian Kiswahili lexicon, regional variants, and code-switching classifier."""

import re
from typing import Dict, List


TANZANIAN_EXPRESSIONS = {
    "mambo",
    "vipi",
    "poa",
    "shwari",
    "sawa",
    "kabisa",
    "karibu",
    "habari",
    "asante",
    "kwaheri",
    "bado",
    "haina",
    "shida",
    "nimefika",
    "daladala",
    "bodaboda",
    "duka",
    "mahojiano",
    "kazi",
    "wateja",
    "changamoto",
    "uzoefu",
    "vizuri",
    "ndiyo",
    "hapana",
    "tafadhali",
    "samahani",
    "unaweza",
    "nieleze",
    "zaidi",
    "kuhusu",
}

TANZANIAN_REGIONS = [
    "Dar es Salaam",
    "Dodoma",
    "Arusha",
    "Mwanza",
    "Mbeya",
    "Tanga",
    "Zanzibar",
    "Morogoro",
    "Kilimanjaro",
    "Kigoma",
    "Mtwara",
    "Iringa",
]

REGIONAL_VOCABULARY: Dict[str, str] = {
    "mambo vipi": "Dar es Salaam / Urban Youth",
    "poa sana": "Dar es Salaam / Nationwide",
    "shekhe": "Zanzibar / Coastal",
    "yakhe": "Zanzibar / Pemba",
    "bwana": "Coastal / Tanga",
    "mwanangu": "Arusha / Urban",
    "kaka": "Nationwide",
    "dada": "Nationwide",
    "mshua": "Urban Tanzania",
    "bongo": "Dar es Salaam / Tanzania",
}

COMMON_ENGLISH_CODE_SWITCH_WORDS = {
    "interview",
    "schedule",
    "deadline",
    "project",
    "budget",
    "meeting",
    "customer",
    "experience",
    "livestream",
    "tiktok",
    "meta",
    "system",
    "report",
    "email",
    "manager",
    "team",
    "training",
    "feedback",
    "online",
    "offline",
    "network",
    "data",
    "server",
    "model",
    "update",
    "review",
    "salary",
    "contract",
}


def classify_tokens(text: str, segment_confidence: float = 0.9) -> Dict[str, object]:
    """
    Distinguish between:
    - uncertain_transcription (low confidence or [unclear] markers)
    - regional_vocabulary (Tanzanian expressions & regional terms)
    - english_code_switch (English words inside Swahili sentences)
    - incorrect_transcription (flagged externally by reviewer)
    """
    tokens = re.findall(r"[A-Za-z0-9'_\[\]-]+", text)
    uncertain_tokens: List[str] = []
    regional_tokens: List[str] = []
    english_tokens: List[str] = []

    lowered = text.lower()
    for phrase, region_tag in REGIONAL_VOCABULARY.items():
        if phrase in lowered:
            regional_tokens.append(f"{phrase} ({region_tag})")

    for tok in tokens:
        clean = tok.lower().strip(".,!?")
        if clean in {"[unclear]", "[inaudible]", "???"} or segment_confidence < 0.55:
            uncertain_tokens.append(tok)
        elif clean in COMMON_ENGLISH_CODE_SWITCH_WORDS:
            english_tokens.append(tok)
        elif clean in TANZANIAN_EXPRESSIONS:
            regional_tokens.append(tok)

    has_code_switching = len(english_tokens) > 0
    return {
        "has_code_switching": has_code_switching,
        "english_code_switch": sorted(set(english_tokens)),
        "regional_vocabulary": sorted(set(regional_tokens)),
        "uncertain_transcription": sorted(set(uncertain_tokens)),
        "categories_detected": [
            cat
            for cat, items in [
                ("uncertain_transcription", uncertain_tokens),
                ("regional_vocabulary", regional_tokens),
                ("english_code_switch", english_tokens),
            ]
            if items
        ],
    }
