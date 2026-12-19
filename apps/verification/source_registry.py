"""In-memory source registry built from indexed evidence for stale-citation checks."""

from typing import Any


class SourceRegistry:
    def __init__(self, passages: list[dict[str, Any]] | None = None):
        self._records: dict[str, dict[str, Any]] = {}
        for item in passages or []:
            if not isinstance(item, dict):
                continue
            metadata = dict(item.get("metadata") or {})
            key = str(metadata.get("chunk_id") or item.get("id") or "")
            if key:
                self._records[key] = metadata
            source = metadata.get("source")
            if source:
                self._records[str(source)] = metadata

    def resolve(self, identifier: str) -> dict[str, Any] | None:
        return self._records.get(str(identifier))

    def validate(self, identifier: str, page: Any = None, section: Any = None) -> dict[str, Any]:
        record = self.resolve(identifier)
        if record is None:
            return {"valid": False, "status": "unknown_source", "identifier": identifier}
        if page is not None and record.get("page") is not None and str(page) != str(record.get("page")):
            return {"valid": False, "status": "stale_page", "identifier": identifier}
        if section is not None and record.get("section") is not None and str(section) != str(record.get("section")):
            return {"valid": False, "status": "stale_section", "identifier": identifier}
        return {"valid": True, "status": "valid", "identifier": identifier, "metadata": record}
