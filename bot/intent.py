"""Fast rules first: most messages are routed by pattern, in Burmese and English, before any AI is asked. Order
matters (first match wins): a decline must beat the buy/renew verbs it contains."""
import re

RULES = [
    # "ဆက်မယူတော့ဘူး" (won't continue) contains ယူ (take): the negation must win
    ("DECLINE", re.compile(r"မယူ|မဝယ်|မလို(?:တော့)?|နောက်မှ|not now|maybe later", re.I)),
    ("QC", re.compile(r"quick\s*connect|tv.{0,10}code|code.{0,10}tv", re.I)),
    ("RENEW", re.compile(r"renew|extend|သက်တမ်းတိုး|ဆက်ယူ|ထပ်ယူ|ပြန်ယူ", re.I)),
    ("BUY", re.compile(r"\bbuy\b|order|ဝယ်|အကောင့်အသစ်|new account", re.I)),
    ("CHECK", re.compile(r"check|expire|ဘယ်နေ့|ကုန်မလဲ|သက်တမ်း(?!တိုး)", re.I)),
]
# a bare "ယူမယ်" (I'll take it) means BUY for a new chat but RENEW for a chat that already has an account
BARE_TAKE = re.compile(r"^\s*ယူ(မယ်|မည်)?\s*(ပါ|နော်)?\s*$")


def classify(text: str, has_account: bool = False) -> str | None:
    if BARE_TAKE.match(text or ""):
        return "RENEW" if has_account else "BUY"
    return next((intent for intent, rx in RULES if rx.search(text or "")), None)
