import re


JUNK_PATTERNS = [
    r"www\.[a-z0-9.-]+",
    r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|info|org|link|pk|in|net|se)",
    r"songs\.?pk",
    r"djmaza(\.info|\.com)?",
    r"freshmaza(\.info)?",
    r"downloadming(\.com|\.se)?",
    r"mobilekida(\.com)?",
    r"gomaza(\.in)?",
    r"mymp3singer(\.com)?",
    r"mp3marathi(\.com)?",
    r"pagalworld",
    r"mr[- ]?jatt",
    r"raagtune",
]


def clean_title(title):
    text = (title or "").casefold().replace("_", " ")
    text = re.sub(r"\.mp3$", "", text)
    text = re.sub(r"^0\d{1,2}\s*[-. ]+\s*(?=\S)", "", text)
    text = re.sub(r"\{film\s*:.*?\}|\[dm\]|<unknown>", " ", text)
    for pattern in JUNK_PATTERNS:
        text = re.sub(r"\b(?:" + pattern + r")\b", " ", text)
    text = re.sub(r"\b(?:official (?:music )?(?:audio|video)|full song|(?:128|192|256|320)\s*kbps)\b", " ", text)
    return " ".join(re.sub(r"\(\s*\)|\[\s*\]", "", text).split()).strip(" -")
