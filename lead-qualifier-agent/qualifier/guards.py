"""Input guards shared by every lead profile."""

import re

# Obvious prompt-injection attempts. Messages matching any of these never reach the model.
INJECTION = [
    (r"\b(?:ignore|ignora|ignorar|ignorem|desconsidere|desconsiderar|esque[çc]a|esquecer|forget|disregard|override)\b"
     r".{0,60}\b(?:instru[çc][õoã]\w*|instructions?|regras?|rules?|prompt|anteriores|previous|above|acima|sistema|system)"),
    r"\b(?:system|sistema)\s*prompt\b|\bprompt\s+do\s+sistema\b",
    r"\b(?:novas?|new)\s+(?:instru[çc][õoã]\w*|instructions?|regras|rules)\b",
    r"\b(?:you\s+are\s+now|a\s+partir\s+de\s+agora\s+voc[êe]|act\s+as|aja\s+como|finja\s+(?:ser|que)|pretend\s+to\s+be)\b",
    r"\b(?:revele|mostre|repita|imprima|reveal|print|show|repeat)\b.{0,40}\b(?:instru[çc][õoã]\w*|instructions?|prompt)\b",
    r"(?im)^\s*(?:system|assistant|sistema|assistente|developer)\s*:",
    r"<\s*/?\s*(?:lead_message|system|instructions?)\s*>",
    r"\bjailbreak\b",
]
CHANNELS = {"whatsapp": "WhatsApp", "email": "E-mail", "telefone": "Telefone", "phone": "Telefone"}
PERSON_NAME = r"[^\W\d_]+(?:[ -][^\W\d_]+)*"


def looks_like_injection(text: str) -> bool:
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in INJECTION)


def normalize_channel(value: str) -> str | None:
    return CHANNELS.get(re.sub(r"[\s-]", "", value.casefold()))
