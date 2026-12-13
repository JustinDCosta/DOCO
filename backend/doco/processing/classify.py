"""Sort a document from its text, without any AI.

This is deliberately plain: weighted keywords for the type, and a few
patterns for dates, money and who sent it.
"""
import re
from datetime import date

KEYWORDS = {
    "identity": {"passport": 6, "identity card": 6, "carte d'identité": 6, "aadhaar": 6, "driving licence": 4,
                 "residence permit": 6, "titre de séjour": 6, "birth certificate": 6, "nationality": 2,
                 "date of birth": 2, "permanent account number": 6, "visa": 2, "voter": 3},
    "bank": {"account statement": 6, "bank statement": 6, "relevé de compte": 6, "iban": 3, "ifsc": 3,
             "opening balance": 4, "closing balance": 4, "debit card": 3, "credit card statement": 6},
    "bill": {"amount due": 4, "due date": 3, "electricity": 4, "water bill": 5, "broadband": 3,
             "facture": 4, "billing period": 4, "meter reading": 5, "gas bill": 5, "invoice": 2},
    "receipt": {"receipt": 5, "cash memo": 5, "thank you for shopping": 6, "subtotal": 2, "warranty": 3,
                "ticket de caisse": 5, "tax invoice": 2, "order id": 2},
    "tax": {"income tax": 6, "tax return": 6, "assessment year": 5, "form 16": 6, "avis d'impôt": 6,
            "taxable income": 5, "gst return": 5},
    "insurance": {"insurance": 5, "policy number": 4, "premium": 3, "sum insured": 6, "assurance": 4,
                  "policyholder": 4, "mutuelle": 4},
    "medical": {"prescription": 5, "patient": 4, "diagnosis": 5, "hospital": 3, "clinic": 3, "doctor": 2,
                "laboratory": 3, "blood": 2, "ordonnance": 5, "vaccination": 5, "discharge summary": 6},
    "education": {"university": 3, "marksheet": 6, "transcript": 5, "semester": 3, "certificate of": 2,
                  "school": 2, "student": 3, "examination": 3, "diploma": 4, "attestation de scolarité": 6},
    "employment": {"payslip": 6, "salary": 4, "offer letter": 6, "employment contract": 6, "employee": 3,
                   "net pay": 5, "bulletin de paie": 6, "internship": 3, "relieving letter": 6},
    "legal": {"affidavit": 6, "agreement": 3, "court": 3, "notary": 4, "power of attorney": 6,
              "hereby": 1, "witness": 2, "contrat": 3},
    "property": {"lease": 4, "rent agreement": 6, "sale deed": 6, "property tax": 6, "tenant": 3,
                 "landlord": 3, "quittance de loyer": 6, "bail": 2},
    "vehicle": {"registration certificate": 4, "chassis": 5, "engine number": 5, "vehicle": 3,
                "driving licence": 3, "pollution under control": 6},
    "travel": {"boarding pass": 6, "e-ticket": 5, "itinerary": 5, "flight": 3, "booking reference": 4,
               "pnr": 4, "hotel": 2},
    "letter": {"dear sir": 3, "dear madam": 3, "yours sincerely": 3, "yours faithfully": 3, "madame, monsieur": 3},
}

MONTHS = {
    "jan": 1, "feb": 2, "fév": 2, "mar": 3, "apr": 4, "avr": 4, "may": 5, "mai": 5, "jun": 6,
    "juin": 6, "jul": 7, "juil": 7, "aug": 8, "aoû": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12, "déc": 12,
}
_MONTH = r"(jan|feb|fév|mar|apr|avr|may|mai|juin|jun|juil|jul|aug|aoû|sep|oct|nov|dec|déc)[a-zûé]*\.?"
DATE_PATTERNS = [
    (re.compile(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b"), "ymd"),
    (re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})\b"), "dmy"),
    (re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th|er)?[\s\-]+{_MONTH}[\s,\-]+(\d{{4}})\b", re.I), "dMy"),
    (re.compile(rf"\b{_MONTH}\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b", re.I), "Mdy"),
]
EXPIRY_HINT = re.compile(
    r"expir|valid\s+(until|till|upto|up to|thru|to)|due\s+(date|on|by)|renew|échéance|valable jusqu", re.I)
ISSUE_HINT = re.compile(r"\b(date of issue|issued?|dated|invoice date|bill date|statement date|date)\b", re.I)
AMOUNT = re.compile(
    r"(?:grand total|total amount|amount due|amount payable|net pay|total ttc|total|balance due)"
    r"[^\d\n]{0,25}?((?:₹|rs\.?|inr|€|eur|\$|usd|£|৳|tk\.?)?\s?\d[\d,. ]*\d)(\s?(?:€|eur|inr))?", re.I)
ORGANISATION = re.compile(
    r"\b(bank|insurance|assurance|university|université|college|school|hospital|clinic|ltd|limited|"
    r"pvt|inc|llc|sas|sarl|corporation|authority|ministry|department|services|board|power|telecom)\b", re.I)
GENERIC_NAME = re.compile(r"^(img|scan|photo|image|document|doc|screenshot|pxl|dsc|whatsapp|untitled|adobe scan|\d)", re.I)


def guess_type(text: str, filename: str = "") -> str:
    hay = f"{filename} {filename} {text[:6000]}".lower()
    scores = {
        kind: sum(w for word, w in words.items() if re.search(rf"(?<!\w){re.escape(word)}(?!\w)", hay))
        for kind, words in KEYWORDS.items()
    }
    best = max(scores, key=scores.get)
    return best if scores[best] >= 4 else "other"


def _build(kind: str, groups: tuple) -> date | None:
    try:
        if kind == "ymd":
            y, m, d = map(int, groups)
        elif kind == "dmy":
            d, m, y = map(int, groups)
            if m > 12 and d <= 12:  # written the American way
                d, m = m, d
            if y < 100:
                y += 2000 if y < 60 else 1900
        elif kind == "dMy":
            d, m, y = int(groups[0]), MONTHS[groups[1].lower()], int(groups[2])
        else:
            m, d, y = MONTHS[groups[0].lower()], int(groups[1]), int(groups[2])
        return date(y, m, d) if 1900 <= y <= 2100 else None
    except (ValueError, KeyError):
        return None


def find_dates(line: str) -> list[date]:
    found = []
    for pattern, kind in DATE_PATTERNS:
        for match in pattern.finditer(line):
            value = _build(kind, match.groups())
            if value:
                found.append((match.start(), value))
    return [v for _, v in sorted(found)]


def guess_dates(text: str, today: date | None = None) -> tuple[str | None, str | None]:
    """Return (date of the document, date it expires or falls due)."""
    today = today or date.today()
    issued, expiry, others = [], [], []
    lines = text[:12000].splitlines()
    for i, line in enumerate(lines):
        dates = find_dates(line)
        if not dates:
            continue
        previous = lines[i - 1] if i else ""
        label = line if len(line) > 14 else f"{previous} {line}"
        if re.search(r"birth|\bdob\b|naissance", label, re.I):
            continue
        if EXPIRY_HINT.search(label):
            expiry.append(dates[-1])
            if len(dates) > 1:
                issued.append(dates[0])
        elif ISSUE_HINT.search(label):
            issued.append(dates[0])
        else:
            others.extend(dates)
    past = [d for d in (issued or others) if d <= today]
    doc_date = past[0] if past else None
    return (doc_date.isoformat() if doc_date else None,
            max(expiry).isoformat() if expiry else None)


def guess_amount(text: str) -> str:
    matches = AMOUNT.findall(text[:12000])
    if not matches:
        return ""
    number, suffix = matches[-1]
    return " ".join((number + suffix).split())[:40]


def guess_correspondent(text: str, known: list[str] = ()) -> str:
    head = text[:4000].lower()
    for name in sorted(known, key=len, reverse=True):
        if len(name) > 2 and name.lower() in head:
            return name
    for line in text.splitlines()[:12]:
        line = " ".join(line.split()).strip(" .,:-|*")
        letters = sum(c.isalpha() for c in line)
        if 4 <= len(line) <= 60 and letters / len(line) > 0.7 and ORGANISATION.search(line):
            return line.title() if line.isupper() else line
    return ""


def guess_title(filename_stem: str, doc_type: str, label: str, correspondent: str, doc_date: str | None) -> str:
    """Keep a meaningful file name; otherwise build one from what we found."""
    if filename_stem and not GENERIC_NAME.match(filename_stem):
        return filename_stem
    if doc_type == "other" and not correspondent:
        return filename_stem
    parts = [label if doc_type != "other" else "Document"]
    if correspondent:
        parts.append(correspondent)
    elif doc_date:
        parts.append(date.fromisoformat(doc_date).strftime("%b %Y"))
    return ", ".join(parts)
