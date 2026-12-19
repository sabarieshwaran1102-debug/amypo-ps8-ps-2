"""Validate citations against the evidence supplied to a verification run."""

from typing import Any


def validate_citations(claim: dict[str, Any], evidence: list[dict[str, Any]]) -> dict[str, Any]:
    citations = claim.get("citations") or []
    if not citations:
        return {"valid": None, "status": "not_cited", "references": [], "reason": "No citation was supplied."}
    references = []
    for citation in citations:
        found = False
        for item in evidence:
            metadata = item.get("metadata") or {}
            values = {str(value) for value in metadata.values() if value is not None}
            if citation in values or citation.casefold() in {value.casefold() for value in values}:
                found = True
                references.append({"citation": citation, "valid": True, "source": metadata.get("source"), "chunk_id": metadata.get("chunk_id") or item.get("id")})
                break
        if not found:
            references.append({"citation": citation, "valid": False})
    return {"valid": all(item["valid"] for item in references), "status": "valid" if all(item["valid"] for item in references) else "invalid", "references": references, "reason": "Citation identifiers were matched against supplied evidence metadata."}
