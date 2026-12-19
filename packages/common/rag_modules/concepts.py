"""Conservative, source-linked educational concept extraction."""

import re
from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class ExtractedConcepts:
    topics: list[str]
    definitions: list[str]
    formulas: list[str]
    variables: list[str]
    units: list[str]
    source_document_id: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def extract_concepts(text: str, document_id: str = "") -> ExtractedConcepts:
    headings = re.findall(r"^#{1,6}\s+(.+)$", text or "", re.M)
    definitions = re.findall(r"(?:^|\n)([^\n]{2,80})\s+(?:is|means|refers to)\s+[^\n.]+", text or "", re.I)
    formulas = re.findall(r"[^\n]{0,80}(?:=|≤|≥|\^|/)[^\n]{1,80}", text or "")
    variables = sorted(set(re.findall(r"\b[a-zA-Z]\b", text or "")))
    units = sorted(set(re.findall(r"\b(?:m/s|kg|mol|Hz|V|A|N|J|W|m|s|g|%)\b", text or "")))
    return ExtractedConcepts(headings, definitions, formulas[:20], variables, units, document_id)
