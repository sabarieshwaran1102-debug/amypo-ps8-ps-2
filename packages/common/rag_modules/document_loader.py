
"""
AMYPO - RAG Document Loader
===========================

Purpose:
    Load educational knowledge documents from local storage.

Supported formats:
    1. PDF
    2. Markdown (.md, .markdown)
    3. Text (.txt)
    4. JSON (.json)

Features:
    - Extracts text from supported files.
    - Extracts PDF content page by page.
    - Generates deterministic document IDs.
    - Identifies academic domain from folder structure.
    - Preserves source and file metadata.
    - Validates missing, empty and unsupported files.
    - Supports recursive directory loading.

Output:
    A list of LoadedDocument objects ready for chunking.
"""

import hashlib
import json
import logging
import re
import zipfile
from xml.etree import ElementTree

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional


logger = logging.getLogger("amypo.rag.document_loader")


SUPPORTED_EXTENSIONS = {
    ".pdf",
    ".md",
    ".markdown",
    ".txt",
    ".json",
    ".docx",
}


# Maps folder names to standard AMYPO domain names.
DOMAIN_ALIASES = {
    "physics": "Physics",
    "mathematics": "Mathematics",
    "math": "Mathematics",
    "computer_science": "Computer Science",
    "computer science": "Computer Science",
    "cs": "Computer Science",
    "chemistry": "Chemistry",
    "electrical_engineering": "Electrical Engineering",
    "electrical engineering": "Electrical Engineering",
    "ee": "Electrical Engineering",
}


@dataclass(frozen=True)
class LoadedDocument:
    """
    Represents one extracted educational document.

    PDF:
        One LoadedDocument is created per non-empty page.

    Other formats:
        One LoadedDocument is created per file.
    """

    id: str
    text: str
    metadata: dict[str, Any]


class DocumentLoader:
    """
    Loads educational content from the AMYPO knowledge base.

    Example:

        loader = DocumentLoader(
            knowledge_base_dir="data/knowledge_base"
        )

        documents = loader.load_directory()

        for document in documents:
            print(document.text)
    """

    def __init__(
        self,
        knowledge_base_dir: Optional[str | Path] = None,
    ):
        self.knowledge_base_dir = (
            Path(knowledge_base_dir).expanduser()
            if knowledge_base_dir is not None
            else None
        )

    # ---------------------------------------------------------
    # TEXT NORMALIZATION
    # ---------------------------------------------------------

    @staticmethod
    def _normalize_text(text: str) -> str:
        """Normalize extracted document text."""

        if not isinstance(text, str):
            raise TypeError("Document content must be a string.")

        # Remove null characters.
        text = text.replace("\x00", "")

        # Normalize line endings.
        text = text.replace("\r\n", "\n")
        text = text.replace("\r", "\n")

        # Normalize spaces without removing paragraph boundaries.
        text = re.sub(r"[ \t]+", " ", text)

        # Avoid excessive blank lines.
        text = re.sub(r"\n{3,}", "\n\n", text)

        return text.strip()

    # ---------------------------------------------------------
    # DOMAIN DETECTION
    # ---------------------------------------------------------

    def _infer_domain(self, path: Path) -> Optional[str]:
        """
        Infer academic domain from the folder structure.

        Example:

            data/knowledge_base/physics/kinematics.md

        Returns:

            Physics
        """

        # Search from the closest parent directory upwards.
        for parent in path.parents:

            folder = parent.name.strip().lower()

            if folder in DOMAIN_ALIASES:
                return DOMAIN_ALIASES[folder]

        return None

    # ---------------------------------------------------------
    # DOCUMENT METADATA
    # ---------------------------------------------------------

    def _get_source_name(self, path: Path) -> str:
        """
        Return a portable source path.

        When the knowledge base directory is configured,
        source paths are relative to that directory.
        """

        if self.knowledge_base_dir is not None:
            try:
                return path.resolve().relative_to(
                    self.knowledge_base_dir.resolve()
                ).as_posix()
            except ValueError:
                pass

        return path.as_posix()

    def _create_document(
        self,
        text: str,
        path: Path,
        domain: Optional[str] = None,
        page: Optional[int] = None,
    ) -> LoadedDocument:
        """Create a normalized document with metadata and ID."""

        normalized_text = self._normalize_text(text)

        if not normalized_text:
            raise ValueError(
                f"Extracted content is empty: {path.name}"
            )

        actual_domain = domain or self._infer_domain(path)

        source = self._get_source_name(path)

        # Stable ID based on source, page and content.
        unique_content = (
            f"{source}|{page or ''}|{normalized_text}"
        )

        document_id = hashlib.sha256(
            unique_content.encode("utf-8")
        ).hexdigest()

        metadata: dict[str, Any] = {
            "source": source,
            "file_type": path.suffix.lower().lstrip("."),
            "title": path.stem,
        }

        if actual_domain:
            metadata["domain"] = actual_domain

        if page is not None:
            metadata["page"] = page

        return LoadedDocument(
            id=document_id,
            text=normalized_text,
            metadata=metadata,
        )

    # ---------------------------------------------------------
    # PUBLIC FILE LOADER
    # ---------------------------------------------------------

    def load_file(
        self,
        file_path: str | Path,
        domain: Optional[str] = None,
    ) -> list[LoadedDocument]:
        """
        Load a single supported document.

        Args:
            file_path:
                Path to the document.

            domain:
                Optional explicit domain override.

        Returns:
            List of LoadedDocument objects.
        """

        path = Path(file_path).expanduser()

        if not path.exists():
            raise FileNotFoundError(
                f"Document does not exist: {path}"
            )

        if not path.is_file():
            raise ValueError(
                f"Expected a file, received: {path}"
            )

        extension = path.suffix.lower()

        if extension not in SUPPORTED_EXTENSIONS:
            raise ValueError(
                f"Unsupported file extension: {extension}. "
                f"Supported: {sorted(SUPPORTED_EXTENSIONS)}"
            )

        logger.info("Loading document: %s", path)

        if extension == ".pdf":
            documents = self._load_pdf(path, domain)

        elif extension == ".json":
            documents = self._load_json(path, domain)

        elif extension in {".md", ".markdown", ".txt"}:
            documents = self._load_text(path, domain)

        elif extension == ".docx":
            documents = self._load_docx(path, domain)

        else:
            raise ValueError(
                f"No loader available for: {extension}"
            )

        logger.info(
            "Loaded %d document(s) from %s",
            len(documents),
            path.name,
        )

        return documents

    def _load_docx(self, path: Path, domain: Optional[str]) -> list[LoadedDocument]:
        """Extract DOCX paragraphs and table text without requiring a new dependency."""
        try:
            with zipfile.ZipFile(path) as archive:
                xml = archive.read("word/document.xml")
            root = ElementTree.fromstring(xml)
        except Exception as exc:
            raise ValueError(f"Could not read DOCX {path.name}: {exc}") from exc
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        blocks = []
        for paragraph in root.findall(".//w:body/w:p", ns):
            text = "".join(node.text or "" for node in paragraph.findall(".//w:t", ns)).strip()
            if text:
                blocks.append(text)
        for table in root.findall(".//w:tbl", ns):
            rows = []
            for row in table.findall(".//w:tr", ns):
                rows.append(" | ".join("".join(node.text or "" for node in cell.findall(".//w:t", ns)).strip() for cell in row.findall(".//w:tc", ns)))
            if rows:
                blocks.append("\n".join(rows))
        if not blocks:
            return []
        return [self._create_document("\n\n".join(blocks), path, domain)]

    # ---------------------------------------------------------
    # PDF LOADER
    # ---------------------------------------------------------

    def _load_pdf(
        self,
        path: Path,
        domain: Optional[str],
    ) -> list[LoadedDocument]:
        """
        Extract text from PDF pages.

        Empty pages are skipped.

        Scanned/image-only PDFs require OCR separately.
        """

        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise ImportError(
                "pypdf is required to load PDF documents. "
                "Install it using: pip install pypdf"
            ) from exc

        try:
            reader = PdfReader(str(path))

            if reader.is_encrypted:
                raise ValueError(
                    f"Encrypted PDF is not supported: {path.name}"
                )

            documents: list[LoadedDocument] = []

            for page_number, page in enumerate(
                reader.pages,
                start=1,
            ):
                try:
                    extracted_text = page.extract_text() or ""
                except Exception as exc:
                    raise ValueError(
                        f"Could not extract page {page_number} "
                        f"from {path.name}: {exc}"
                    ) from exc

                if not extracted_text.strip():
                    logger.warning(
                        "Skipping empty PDF page %d: %s",
                        page_number,
                        path.name,
                    )
                    continue

                document = self._create_document(
                    text=extracted_text,
                    path=path,
                    domain=domain,
                    page=page_number,
                )

                documents.append(document)

            if not documents:
                raise ValueError(
                    f"No extractable text found in {path.name}. "
                    "The PDF may contain scanned images and "
                    "require OCR."
                )

            return documents

        except ValueError:
            raise

        except Exception as exc:
            raise ValueError(
                f"Failed to read PDF {path.name}: {exc}"
            ) from exc

    # ---------------------------------------------------------
    # TXT AND MARKDOWN LOADER
    # ---------------------------------------------------------

    def _load_text(
        self,
        path: Path,
        domain: Optional[str],
    ) -> list[LoadedDocument]:
        """Load TXT and Markdown documents."""

        try:
            content = path.read_text(
                encoding="utf-8-sig"
            )
        except UnicodeDecodeError as exc:
            raise ValueError(
                f"Document is not valid UTF-8: {path.name}"
            ) from exc

        document = self._create_document(
            text=content,
            path=path,
            domain=domain,
        )

        return [document]

    # ---------------------------------------------------------
    # JSON LOADER
    # ---------------------------------------------------------

    def _load_json(
        self,
        path: Path,
        domain: Optional[str],
    ) -> list[LoadedDocument]:
        """Load JSON and convert structured data into text."""

        try:
            with path.open(
                "r",
                encoding="utf-8-sig",
            ) as file:
                content = json.load(file)

        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Invalid JSON document {path.name}: {exc}"
            ) from exc

        except UnicodeDecodeError as exc:
            raise ValueError(
                f"JSON document is not valid UTF-8: {path.name}"
            ) from exc

        # Preserve the complete JSON structure.
        text = json.dumps(
            content,
            ensure_ascii=False,
            indent=2,
        )

        document = self._create_document(
            text=text,
            path=path,
            domain=domain,
        )

        return [document]

    # ---------------------------------------------------------
    # DIRECTORY LOADER
    # ---------------------------------------------------------

    def load_directory(
        self,
        directory: Optional[str | Path] = None,
        recursive: bool = True,
        domain: Optional[str] = None,
        continue_on_error: bool = False,
    ) -> list[LoadedDocument]:
        """
        Load supported files from a directory.

        Args:
            directory:
                Knowledge base directory.
                Uses constructor directory when omitted.

            recursive:
                Search nested directories if True.

            domain:
                Optional domain override for all files.

            continue_on_error:
                Continue processing remaining files if
                one document fails.

        Returns:
            Combined list of loaded documents.
        """

        root = Path(
            directory
            if directory is not None
            else self.knowledge_base_dir
            if self.knowledge_base_dir is not None
            else ""
        ).expanduser()

        if not root.exists():
            raise NotADirectoryError(
                f"Knowledge directory does not exist: {root}"
            )

        if not root.is_dir():
            raise NotADirectoryError(
                f"Expected a directory: {root}"
            )

        pattern = "**/*" if recursive else "*"

        documents: list[LoadedDocument] = []

        files = sorted(root.glob(pattern))

        for path in files:

            if not path.is_file():
                continue

            # Ignore hidden files and hidden directories.
            try:
                relative_path = path.relative_to(root)
            except ValueError:
                relative_path = path

            if any(
                part.startswith(".")
                for part in relative_path.parts
            ):
                continue

            if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue

            try:
                loaded = self.load_file(
                    file_path=path,
                    domain=domain,
                )

                documents.extend(loaded)

            except Exception:
                if not continue_on_error:
                    raise

                logger.exception(
                    "Skipping failed document: %s",
                    path,
                )

        logger.info(
            "Knowledge ingestion scan completed. "
            "Loaded %d document(s) from %s",
            len(documents),
            root,
        )

        return documents
