from __future__ import annotations

import re

from app.schemas import ExtractedConstraints, TranscriptRequest

NUMBER_WORDS = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
    "एक": 1,
    "दो": 2,
    "तीन": 3,
    "चार": 4,
    "पांच": 5,
    "ಐದು": 5,
    "ನಾಲ್ಕು": 4,
    "ಮೂರು": 3,
    "ಎರಡು": 2,
    "ಒಂದು": 1,
}

_ENGLISH_UNITS = "one|two|three|four|five|six|seven|eight|nine"
_ENGLISH_TEENS = "ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen"
_ENGLISH_TENS = "twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety"
_LOCAL_NUMBERS = "एक|दो|तीन|चार|पांच|ಐದು|ನಾಲ್ಕು|ಮೂರು|ಎರಡು|ಒಂದು"
NUMBER_TOKEN = (
    rf"(?:\d+(?:\.\d+)?|(?:{_ENGLISH_TENS})(?:[ -](?:{_ENGLISH_UNITS}))?|"
    rf"(?:{_ENGLISH_TEENS})|(?:{_ENGLISH_UNITS})|(?:{_LOCAL_NUMBERS}))"
)

CROP_TERMS = {
    "tomato": ("tomato", "tomatoes", "टमाटर", "ಟೊಮೇಟೊ"),
    "potato": ("potato", "potatoes", "आलू", "ಆಲೂಗಡ್ಡೆ"),
    "onion": ("onion", "onions", "प्याज", "ಈರುಳ್ಳಿ"),
    "chilli": ("chilli", "chillies", "chili", "मिर्च", "ಮೆಣಸಿನಕಾಯಿ"),
}


def _parse_number(raw: str) -> float:
    normalized = raw.casefold().replace("-", " ").strip()
    try:
        return float(normalized)
    except ValueError:
        parts = normalized.split()
        if not parts or any(part not in NUMBER_WORDS for part in parts):
            raise ValueError(f"unsupported number expression: {raw}") from None
        if len(parts) == 1:
            return float(NUMBER_WORDS[parts[0]])
        return float(sum(NUMBER_WORDS[part] for part in parts))


def _first_number(text: str, patterns: list[str]) -> float | None:
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            try:
                return _parse_number(match.group(1))
            except ValueError:
                continue
    return None


def _detect_crop(text: str) -> tuple[str | None, bool]:
    for crop, terms in CROP_TERMS.items():
        if any(term.casefold() in text for term in terms):
            return crop, crop == "tomato"
    return None, False


def extract_constraints(request: TranscriptRequest) -> ExtractedConstraints:
    text = re.sub(r"[<>]", "", request.transcript).strip()
    lower = text.casefold()

    quantity = _first_number(
        lower,
        [
            rf"({NUMBER_TOKEN})\s*(?:quintals?|qtl|क्विंटल)",
            rf"(?:have|got|मेरे पास|ನನ್ನ ಬಳಿ)\s+({NUMBER_TOKEN})",
        ],
    )
    deadline = _first_number(
        lower,
        [
            rf"(?:within|in|अंदर|ಒಳಗೆ)\s+({NUMBER_TOKEN})\s*days?",
            rf"({NUMBER_TOKEN})\s*days?\s*(?:deadline|for money)",
        ],
    )
    distance = _first_number(
        lower,
        [
            rf"(?:travel|go|within|up to|about|around|लगभग|ಸುಮಾರು)\s+"
            rf"({NUMBER_TOKEN})\s*(?:km|kilometres?|kilometers?)",
            rf"({NUMBER_TOKEN})\s*(?:km|kilometres?|kilometers?)",
        ],
    )

    crop, crop_supported = _detect_crop(lower)
    origin = None
    known_origins = ["kolar", "chintamani", "bangarpet", "mulbagal", "कोलार", "ಕೋಲಾರ"]
    for place in known_origins:
        if place in lower:
            origin = "Kolar, Karnataka" if place in {"kolar", "कोलार", "ಕೋಲಾರ"} else place.title()
            break

    needs: list[str] = []
    if crop is None:
        needs.append("crop")
    elif not crop_supported:
        needs.append(f"unsupported_crop:{crop}")
    if quantity is None:
        needs.append("quantity_quintal")
    if origin is None:
        needs.append("origin")
    if deadline is None:
        needs.append("cash_deadline_days")
    if distance is None:
        needs.append("max_distance_km")

    confidence = max(0.20, 1 - len(needs) * 0.15)
    return ExtractedConstraints(
        crop=crop,
        crop_supported=crop_supported,
        quantity_quintal=quantity,
        origin=origin,
        cash_deadline_days=int(deadline) if deadline is not None else None,
        max_distance_km=distance,
        confidence=round(confidence, 2),
        needs_confirmation=needs,
        extraction_method="deterministic_schema_extractor",
    )
