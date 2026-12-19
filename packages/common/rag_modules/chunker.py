
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Iterable

from .document_loader import LoadedDocument


@dataclass(frozen=True)
class DocumentChunk:
    """A text chunk linked to its original source document."""

    id: str
    text: str
    metadata: dict[str, Any]


class MarkdownChunker:
    """
    Splits loaded documents into overlapping text chunks.

    Uses character-based limits and prefers natural Markdown boundaries.
    """

    def __init__(
        self,
        chunk_size_chars: int = 2000,
        overlap_chars: int = 320,
    ) -> None:
        if chunk_size_chars <= 0:
            raise ValueError("chunk_size_chars must be greater than zero.")

        if overlap_chars < 0:
            raise ValueError("overlap_chars cannot be negative.")

        if overlap_chars >= chunk_size_chars:
            raise ValueError(
                "overlap_chars must be smaller than chunk_size_chars."
            )

        self.chunk_size_chars = chunk_size_chars
        self.overlap_chars = overlap_chars

    def chunk_documents(
        self,
        documents: Iterable[LoadedDocument],
    ) -> list[DocumentChunk]:
        """Split multiple loaded documents into chunks."""

        all_chunks: list[DocumentChunk] = []

        for document in documents:
            all_chunks.extend(self.chunk_document(document))

        return all_chunks

    def chunk_document(
        self,
        document: LoadedDocument,
    ) -> list[DocumentChunk]:
        """Split one loaded document into overlapping chunks."""

        source_text = document.text.strip()

        if not source_text:
            return []

        ranges = self._split_ranges(source_text)

        raw_chunks = [
            (start, end, source_text[start:end].strip())
            for start, end in ranges
            if source_text[start:end].strip()
        ]

        total_chunks = len(raw_chunks)
        result: list[DocumentChunk] = []

        for index, (start, end, chunk_text) in enumerate(raw_chunks):
            chunk_hash_input = (
                f"{document.id}:{index}:{chunk_text}"
            )
            chunk_id = hashlib.sha256(
                chunk_hash_input.encode("utf-8")
            ).hexdigest()

            metadata = dict(document.metadata)
            headings = [
                (match.start(), match.group(2).strip(), len(match.group(1)))
                for match in __import__("re").finditer(r"^(#{1,6})\s+(.+)$", source_text, __import__("re").M)
                if match.start() <= start
            ]
            if headings:
                _, section, level = headings[-1]
                metadata.update({"section": section, "section_level": level, "heading_hierarchy": [item[1] for item in headings]})
            metadata.update(
                {
                    "document_id": document.id,
                    "chunk_index": index,
                    "chunk_count": total_chunks,
                    "start_char": start,
                    "end_char": end,
                    "char_count": len(chunk_text),
                }
            )

            result.append(
                DocumentChunk(
                    id=chunk_id,
                    text=chunk_text,
                    metadata=metadata,
                )
            )

        return result

    def _split_ranges(self, text: str) -> list[tuple[int, int]]:
        """Create chunk boundaries while retaining a small overlap."""

        ranges: list[tuple[int, int]] = []
        text_length = len(text)
        start = 0

        while start < text_length:
            hard_end = min(
                start + self.chunk_size_chars,
                text_length,
            )
            end = hard_end

            if hard_end < text_length:
                end = self._find_boundary(text, start, hard_end)

            ranges.append((start, end))

            if end >= text_length:
                break

            next_start = max(
                start + 1,
                end - self.overlap_chars,
            )

            # Move to a word boundary so the next chunk does not
            # start in the middle of a word.
            while (
                next_start < end
                and not text[next_start].isspace()
            ):
                next_start += 1

            while (
                next_start < end
                and text[next_start].isspace()
            ):
                next_start += 1

            if next_start <= start:
                next_start = end

            start = next_start

        return ranges

    def _find_boundary(
        self,
        text: str,
        start: int,
        hard_end: int,
    ) -> int:
        """Prefer paragraph, line, sentence, and word boundaries."""

        minimum_boundary = start + int(
            (hard_end - start) * 0.65
        )

        separators = (
            "\n\n",  # Paragraph boundary
            "\n",    # Line boundary
            ". ",    # Sentence boundary
            "? ",
            "! ",
            "; ",
            " ",     # Word boundary
        )

        for separator in separators:
            position = text.rfind(
                separator,
                minimum_boundary,
                hard_end,
            )

            if position != -1:
                return position + len(separator)

        # Fall back to the maximum chunk size.
        return hard_end
