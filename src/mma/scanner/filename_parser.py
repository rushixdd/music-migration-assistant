import re


def parse_filename(stem):
    text = re.sub(r"^\s*(?:\d{1,3}(?:[.)_]\s*|\s*[-\u2013\u2014]\s*)|0\d{1,2}\s+)", "", stem)
    text = re.sub(r"_+", " ", text or stem)
    text = re.sub(r"\b(?:128|192|256|320)\s*kbps\b", "", text, flags=re.I)
    text = " ".join(text.split()).strip(" -")
    parts = re.split(r"\s+[-\u2013\u2014]\s+|[\u2013\u2014]", text, maxsplit=1)
    if len(parts) == 1 and text.count("-") == 1 and " " not in text:
        parts = text.split("-")
    if len(parts) == 2 and all(parts):
        return tuple(parts)
    return None, text or stem
