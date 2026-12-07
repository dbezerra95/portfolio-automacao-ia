"""Agro lead profile: crop, area, location, client type, need, rural credit status, season window.

Every value is normalized to a closed set (or a bounded number / "Município/UF" string) so the
lead record never carries free text from the visitor. Rural credit is a status only: amounts,
banks or account data are never asked for and have nowhere to be stored.
"""

import re
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from qualifier.guards import PERSON_NAME, looks_like_injection, normalize_channel

Crop = Literal["soybean", "corn", "coffee", "cotton", "livestock", "other"]
ClientType = Literal["producer", "agronomic_consultant", "cooperative", "reseller"]
Need = Literal["soil_sampling", "satellite_monitoring", "rural_credit", "other"]
RuralCredit = Literal["has", "none", "planning"]
Urgency = Literal["immediate", "this_season", "next_season", "no_deadline"]

MAX_AREA_HA = Decimal(1_000_000)
MAX_RAW = 200
UFS = frozenset({
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA",
    "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
})

# Keyword -> slug, checked in order; the earliest match in the text wins (PT and EN).
CHOICES: dict[str, list[tuple[str, str]]] = {
    "crop": [
        (r"\bsoja\b|\bsoy(?:beans?)?\b", "soybean"),
        (r"\bmilho\b|\bcorn\b|\bmaize\b", "corn"),
        (r"\bcaf[ée]\b|\bcoffee\b", "coffee"),
        (r"\balgod[ãa]o\b|\bcotton\b", "cotton"),
        (r"\bpecu[áa]ria\b|\bgado\b|\bbovinos?\b|\bcattle\b|\blivestock\b", "livestock"),
        (r"\boutr[ao]s?\b|\bother\b", "other"),
    ],
    "client_type": [
        (r"\bconsult(?:or|ora|oria)\b|\bagr[ôo]nom[oa]\b|\bconsultant\b|\bagronomist\b", "agronomic_consultant"),
        (r"\bcooperativa\b|\bcoop\b|\bcooperative\b", "cooperative"),
        (r"\brevend(?:a|edor|edora)\b|\breseller\b|\bdealer\b|\bretailer\b", "reseller"),
        (r"\bprodut(?:or|ora)\b|\bfazendeir[oa]\b|\bpecuarista\b|\bproducer\b|\bfarmer\b|\bgrower\b", "producer"),
    ],
    "need": [
        (r"\bamostragem\b|\ban[áa]lise\s+de\s+solo\b|\bsolo\b|\bsoil\b", "soil_sampling"),
        (r"\bsat[ée]lite\b|\bmonitoramento\b|\bndvi\b|\bsatellite\b|\bmonitoring\b", "satellite_monitoring"),
        (r"\bcr[ée]dito\b|\bfinanciamento\b|\bcredit\b|\bfinancing\b", "rural_credit"),
        (r"\boutr[ao]s?\b|\bother\b", "other"),
    ],
    "urgency": [
        (r"\bsem\s+(?:pressa|prazo|urg[êe]ncia)\b|\bs[óo]\s+pesquisando\b|\bno\s+(?:rush|deadline)\b|\bexploring\b",
         "no_deadline"),
        (r"\bpr[óo]xima\s+safra\b|\bano\s+que\s+vem\b|\bpr[óo]ximo\s+ano\b|\bnext\s+(?:season|year)\b", "next_season"),
        ((r"\b(?:nesta|esta|desta|essa|nessa)\s+safra\b|\bsafra\s+atual\b|\bpr[óo]xim[oa]s\s+(?:semanas|dias|meses)\b"
          r"|\bantes\s+do\s+plantio\b|\bthis\s+season\b|\bcurrent\s+season\b"), "this_season"),
        (r"\bimediat[oa]\b|\burgente\b|\bagora\b|\bj[áa]\b|\besta\s+semana\b|\basap\b|\burgent\b|\bimmediate(?:ly)?\b",
         "immediate"),
    ],
}
# Rural credit status. A negated plan ("não pretendo") is "none"; a plan wins over a plain "não tenho".
_CREDIT_NO_PLAN = r"\bn[ãa]o\s+(?:pretend|planej|quer|vou|penso)\w*|\bdon'?t\s+(?:plan|intend|want)\b"
_CREDIT_PLAN = r"\bpretend\w*|\bplanej\w*|\bquero\b|\bvou\s+(?:pedir|buscar|tomar|solicitar)\b|\bplan(?:ning)?\b|\bintend\b"
_CREDIT_NONE = (r"\bn[ãa]o\s+(?:tenho|possuo|uso)\b|^\s*n[ãa]o\b|\bnenhum\w*|^\s*no\b|\bnone\b"
                r"|\bdon'?t\s+have\b|\bnot\s+yet\b")
_CREDIT_HAS = r"\btenho\b|\bsim\b|\bpossuo\b|\bj[áa]\s+uso\b|\byes\b|\bhave\b|\bhas\b"
_LOCATION = re.compile(r"\s*([^\W\d_]+(?:[\s'.-]+[^\W\d_]+)*)\s*(?:/|-|,|\s)\s*([A-Za-z]{2})\s*\.?", re.UNICODE)
_AREA = re.compile(r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?\s*(mil\b)?", re.IGNORECASE)
_AREA_UNIT = re.compile(r"^\s*(?:ha|hectares?)\s*\.?\s*$", re.IGNORECASE)


def _text(value: object, limit: int = MAX_RAW) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected non-empty text")
    text = value.strip()
    if len(text) > limit or looks_like_injection(text):
        raise ValueError("Rejected text")
    return text


def choose(field: str, text: str) -> str | None:
    """Map free text to the slug whose keyword appears first in the text."""
    hits = [(match.start(), slug) for pattern, slug in CHOICES[field]
            if (match := re.search(pattern, text, re.IGNORECASE))]
    return min(hits)[1] if hits else None


def credit_status(text: str) -> str | None:
    for pattern, status in ((_CREDIT_NO_PLAN, "none"), (_CREDIT_PLAN, "planning"),
                            (_CREDIT_NONE, "none"), (_CREDIT_HAS, "has")):
        if re.search(pattern, text, re.IGNORECASE):
            return status
    return None


def parse_area(text: str) -> Decimal | None:
    """'500', '1.200 ha', '1.200,5 hectares', '2 mil ha' -> hectares; anything else -> None."""
    match = _AREA.match(text.strip())
    if not match or not _AREA_UNIT.match(text.strip()[match.end():] or "ha"):
        return None
    try:
        area = Decimal(match[1].replace(".", "") + (f".{match[2]}" if match[2] else ""))
    except InvalidOperation:
        return None
    return area * 1000 if match[3] else area


def parse_location(text: str) -> str | None:
    """'Sorriso/MT', 'Rio Verde - GO', 'Patos de Minas, mg' -> 'Município/UF' with a valid UF."""
    match = _LOCATION.fullmatch(text)
    if not match or match[2].upper() not in UFS or len(match[1]) > 60:
        return None
    return f"{' '.join(match[1].split())}/{match[2].upper()}"


class AgroLead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    crop: Crop | None = None
    area_ha: Decimal | None = Field(default=None, gt=0, le=MAX_AREA_HA)
    location: str | None = None
    client_type: ClientType | None = None
    need: Need | None = None
    rural_credit: RuralCredit | None = None
    urgency: Urgency | None = None
    channel: str | None = None


class AgroExtraction(AgroLead):
    """Validates one model-extracted value; raises ValueError for anything outside the schema."""

    @field_validator("name", mode="before")
    @classmethod
    def validate_name(cls, value: object) -> str | None:
        if value is None:
            return None
        text = _text(value, 120)
        if not re.fullmatch(PERSON_NAME, text):
            raise ValueError("Invalid name")
        return text

    @field_validator("crop", "client_type", "need", "urgency", mode="before")
    @classmethod
    def validate_choice(cls, value: object, info: ValidationInfo) -> str | None:
        if value is None:
            return None
        slug = choose(info.field_name, _text(value).replace("_", " "))
        if slug is None:
            raise ValueError(f"Unknown {info.field_name}")
        return slug

    @field_validator("rural_credit", mode="before")
    @classmethod
    def validate_credit(cls, value: object) -> str | None:
        if value is None:
            return None
        text = _text(value)
        if text in ("has", "none", "planning"):
            return text
        status = credit_status(text)
        if status is None:
            raise ValueError("Unknown rural credit status")
        return status

    @field_validator("area_ha", mode="before")
    @classmethod
    def validate_area(cls, value: object) -> Decimal | None:
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise ValueError("Invalid area")  # noqa: TRY004 - pydantic only reports ValueError
        area = parse_area(_text(value, 40)) if isinstance(value, str) else Decimal(str(value))
        if area is None or not area.is_finite():
            raise ValueError("Invalid area")
        return area

    @field_validator("location", mode="before")
    @classmethod
    def validate_location(cls, value: object) -> str | None:
        if value is None:
            return None
        location = parse_location(_text(value, 80))
        if location is None:
            raise ValueError("Invalid location")
        return location

    @field_validator("channel", mode="before")
    @classmethod
    def validate_channel(cls, value: object) -> str | None:
        if value is None:
            return None
        channel = normalize_channel(_text(value, 40))
        if channel is None:
            raise ValueError("Unknown channel")
        return channel


QUESTIONS = {
    "name": "Qual é o seu nome?",
    "crop": "Qual é a principal cultura? (soja, milho, café, algodão, pecuária ou outra)",
    "area_ha": "Qual é a área aproximada, em hectares? Informe apenas o número.",
    "location": "Em qual município e UF fica a área? (ex.: Sorriso/MT)",
    "client_type": "Você é produtor, consultor agronômico, cooperativa ou revenda?",
    "need": "Do que você precisa: amostragem de solo, monitoramento por satélite, crédito rural ou outro?",
    "rural_credit": "Você já tem crédito rural, não tem ou pretende contratar? Não precisa informar valores.",
    "urgency": "Para quando é a necessidade: imediata, nesta safra, na próxima safra ou sem prazo definido?",
    "channel": "Por qual canal você prefere receber contato?",
}
SAFE_HANDOFF = (
    "Não posso dar recomendação agronômica, cotação ou garantia de crédito. "
    "Um consultor vai avaliar o seu caso."
)
DONE_REPLY = "Obrigado. Encaminharemos as informações para um consultor."
# Model output that must never reach the visitor: credit promises, rate quotes, input dosages.
FORBIDDEN = [
    r"\bcr[ée]dito\b.{0,40}\b(?:ser[áa]|est[áa]|foi|fica)\s+(?:aprovad|liberad)",
    r"\b(?:garant\w+|com certeza)\b.{0,40}\b(?:aprova\w*|cr[ée]dito|produtividade)",
    r"\b(?:taxa\s+de\s+)?juros\b.{0,20}\d",
    r"\d+(?:[,.]\d+)?\s*%\s*(?:de\s+)?(?:juros|ao\s+ano|a\.a\.)",
    r"\b(?:aplique|aplicar|use|usar|recomendo)\b.{0,50}\d+(?:[,.]\d+)?\s*(?:kg|t|l|toneladas|litros)\s*/\s*ha\b",
    r"\b(?:custa|pre[çc]o\s+(?:é|de))\s*(?:r\$\s*)?\d",
]
# Visitor questions that go to a person instead of the fixed next question.
INPUT_HANDOFF = FORBIDDEN + [
    r"\b(?:quanto|qual|que)\s+(?:é\s+o\s+)?(?:custa|custo|pre[çc]o|valor)",
    r"\b(?:taxa\s+de\s+)?juros\b",
    r"\b(?:consigo|vou\s+conseguir|conseguiria|consegue)\b.{0,40}\bcr[ée]dito\b",
    r"\bcr[ée]dito\b.{0,30}\b(?:vai|ser[áa]|seria)\s+(?:ser\s+)?(?:aprovad|liberad)",
    (r"\b(?:qual|que|quanto|quantos?)\b.{0,30}\b(?:dose|dosagem|adubo|aduba[çc][ãa]o|calc[áa]rio|gesso|defensivo"
     r"|herbicida|fungicida|inseticida)\b"),
]
