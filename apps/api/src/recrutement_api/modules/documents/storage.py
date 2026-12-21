"""Stockage sécurisé des pièces jointes : vérification MIME par contenu réel & stockage UUID.

Garanties de sécurité :
- Aucun client-supplied `Content-Type` ni extension de fichier n'est jamais cru.
- Vérification stricte des magic bytes ET de la structure interne (PDF, DOCX ZIP, PNG, JPEG).
- Protection anti zip-bomb et anti path-traversal sur les archives DOCX.
- Nom de stockage exclusivement généré à partir d'un UUID v4 dans un répertoire privé hors webroot.
- Écriture atomique (fichier temporaire + `os.replace`) et vérification `is_relative_to`.
"""

import hashlib
import io
import os
import re
import tempfile
import unicodedata
import uuid
import zipfile
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote

from recrutement_api.modules.documents.errors import (
    DocumentNotFoundError,
    DocumentTooLargeError,
    DocumentUnsupportedMediaTypeError,
    DocumentValidationError,
)
from recrutement_api.modules.documents.models import MAX_DOCUMENT_SIZE_BYTES, DocumentMime

_PDF_HEADER_RE = re.compile(rb"^%PDF-[12]\.\d")
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_JPEG_SIGNATURE = b"\xff\xd8\xff"
_ZIP_LOCAL_HEADER = b"PK\x03\x04"

# Bornes défensives anti zip-bomb pour les archives DOCX (OOXML).
_DOCX_MAX_ENTRIES = 500
_DOCX_MAX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024  # 50 MiB
_DOCX_REQUIRED_MEMBERS = frozenset({"[Content_Types].xml", "word/document.xml"})

_MIME_EXTENSIONS: dict[DocumentMime, str] = {
    DocumentMime.PDF: ".pdf",
    DocumentMime.DOCX: ".docx",
    DocumentMime.PNG: ".png",
    DocumentMime.JPEG: ".jpg",
}

_STORAGE_KEY_RE = re.compile(r"^[0-9a-f]{2}/[0-9a-f]{2}/[0-9a-f]{32}\.(?:pdf|docx|png|jpg)$")
_MAX_DISPLAY_FILENAME_LENGTH = 200
_STREAM_CHUNK_SIZE = 64 * 1024


def validate_content_size(content: bytes) -> None:
    """Vérifie qu'un fichier n'est ni vide ni supérieur à 10 Mo."""
    size = len(content)
    if size == 0:
        raise DocumentValidationError(
            "Le fichier téléversé est vide.",
            code="DOCUMENT_EMPTY",
            field="file",
        )
    if size > MAX_DOCUMENT_SIZE_BYTES:
        raise DocumentTooLargeError()


def _is_valid_docx(content: bytes) -> bool:
    """Vérifie qu'un flux ZIP correspond bien à un document OOXML Word sûr."""
    if not content.startswith(_ZIP_LOCAL_HEADER):
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            infos = archive.infolist()
            if not infos or len(infos) > _DOCX_MAX_ENTRIES:
                return False

            total_uncompressed = 0
            member_names: set[str] = set()
            for info in infos:
                normalized_name = info.filename.replace("\\", "/")
                if normalized_name.startswith("/") or ".." in normalized_name.split("/"):
                    return False
                total_uncompressed += info.file_size
                if total_uncompressed > _DOCX_MAX_UNCOMPRESSED_BYTES:
                    return False
                member_names.add(normalized_name)

            return _DOCX_REQUIRED_MEMBERS.issubset(member_names)
    except (zipfile.BadZipFile, OSError, ValueError):
        return False


def detect_verified_mime(content: bytes) -> DocumentMime:
    """Détermine le type MIME réel à partir des octets (jamais depuis l'extension ou l'en-tête)."""
    validate_content_size(content)

    if _PDF_HEADER_RE.match(content[:16]):
        return DocumentMime.PDF

    if content.startswith(_ZIP_LOCAL_HEADER) and _is_valid_docx(content):
        return DocumentMime.DOCX

    if len(content) >= 24 and content.startswith(_PNG_SIGNATURE):
        return DocumentMime.PNG

    if len(content) >= 12 and content.startswith(_JPEG_SIGNATURE):
        return DocumentMime.JPEG

    raise DocumentUnsupportedMediaTypeError()


def compute_sha256(content: bytes) -> str:
    """Calcule l'empreinte SHA-256 hexadécimale (64 caractères minuscules) du contenu brut."""
    return hashlib.sha256(content).hexdigest()


def sanitize_display_filename(raw_filename: str | None, *, mime: DocumentMime) -> str:
    """Nettoie le nom d'origine pour affichage uniquement (jamais utilisé sur le disque)."""
    ext = _MIME_EXTENSIONS[mime]
    if not raw_filename:
        return f"document{ext}"

    # Retire toute composante de répertoire POSIX ou Windows.
    leaf = raw_filename.replace("\\", "/").split("/")[-1]
    # Supprime les caractères de contrôle, guillemets et retours chariot (header injection).
    cleaned = "".join(ch for ch in leaf if ch.isprintable() and ch not in {'"', ";", "\r", "\n"})
    cleaned = cleaned.strip().strip(".")
    if not cleaned:
        return f"document{ext}"

    if len(cleaned) > _MAX_DISPLAY_FILENAME_LENGTH:
        stem, dot, suffix = cleaned.rpartition(".")
        if dot and 0 < len(suffix) <= 10:
            max_stem = _MAX_DISPLAY_FILENAME_LENGTH - len(suffix) - 1
            cleaned = f"{stem[:max_stem]}.{suffix}"
        else:
            cleaned = cleaned[:_MAX_DISPLAY_FILENAME_LENGTH]

    return cleaned


def generate_storage_key(mime: DocumentMime) -> str:
    """Génère une clé de stockage UUID v4 shardée (`ab/cd/<uuid>.ext`) sans donnée utilisateur."""
    token = uuid.uuid4().hex
    ext = _MIME_EXTENSIONS[mime]
    return f"{token[:2]}/{token[2:4]}/{token}{ext}"


def resolve_storage_path(storage_root: Path, storage_key: str) -> Path:
    """Résout le chemin absolu d'une clé de stockage avec protection stricte anti path-traversal."""
    if not _STORAGE_KEY_RE.fullmatch(storage_key):
        raise DocumentNotFoundError("Emplacement de stockage invalide.", code="INVALID_STORAGE_KEY")

    root_resolved = storage_root.expanduser().resolve()
    candidate = (root_resolved / storage_key).resolve()
    if not candidate.is_relative_to(root_resolved):
        raise DocumentNotFoundError("Emplacement de stockage invalide.", code="INVALID_STORAGE_KEY")
    return candidate


def write_document_bytes(storage_root: Path, storage_key: str, content: bytes) -> Path:
    """Écrit le contenu de manière atomique dans le répertoire de stockage privé."""
    target = resolve_storage_path(storage_root, storage_key)
    target.parent.mkdir(parents=True, exist_ok=True)

    fd, tmp_name = tempfile.mkstemp(prefix=".upload-", suffix=".tmp", dir=target.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise

    return target


def delete_document_file(storage_root: Path, storage_key: str) -> None:
    """Supprime un fichier physique (ex. rollback transactionnel), sans lever si absent."""
    try:
        target = resolve_storage_path(storage_root, storage_key)
    except DocumentNotFoundError:
        return
    target.unlink(missing_ok=True)


def iter_file_chunks(path: Path, *, chunk_size: int = _STREAM_CHUNK_SIZE) -> Iterator[bytes]:
    """Diffuse le fichier par blocs bornés afin d'éviter toute surcharge mémoire."""
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            yield chunk


def build_content_disposition(filename: str) -> str:
    """Construit un en-tête `Content-Disposition: attachment` sûr (RFC 5987 + fallback ASCII)."""
    ascii_fallback = (
        unicodedata.normalize("NFKD", filename)
        .encode("ascii", "ignore")
        .decode("ascii")
        .replace('"', "")
        .replace("\\", "")
        .strip()
    )
    if not ascii_fallback:
        ascii_fallback = "document"
    utf8_encoded = quote(filename, safe="")
    return f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{utf8_encoded}"
