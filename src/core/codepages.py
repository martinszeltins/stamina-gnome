"""The Windows codepage each language's data files were written in.

``Data/phrases.*`` and ``Data/lessons.*`` use one byte per character, so
character positions in the decoded text equal the original's byte offsets.
"""

DEFAULT_CODEPAGE = "cp1252"

CODEPAGES = {
    "cp1250": {"cz", "sk", "si", "ro", "pl", "hu"},
    "cp1251": {"ru", "ua", "blr", "bg", "mn", "kaz", "tat", "uzb", "az"},
    "cp1253": {"el"},
    "cp1254": {"azl"},
    "cp1257": {"et", "lv", "lt"},
}

_LANGUAGE_CODEPAGE = {
    language: codepage for codepage, languages in CODEPAGES.items() for language in languages
}


def codepage_for(language: str) -> str:
    return _LANGUAGE_CODEPAGE.get(language.lower(), DEFAULT_CODEPAGE)


def decode(raw: bytes, language: str) -> str:
    """Decode a single-byte data file; undefined bytes stay one character each."""
    return raw.decode(codepage_for(language), errors="replace")


def encode(text: str, language: str) -> bytes:
    """Write text the way the original wrote it, one byte per character."""
    return text.encode(codepage_for(language), errors="replace")
