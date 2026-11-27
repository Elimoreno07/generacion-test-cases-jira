from __future__ import annotations

import base64
import json
import os
import re
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

from .models import SourceDocument
from .text_utils import read_text_file


def load_from_file(path: Path, title: str | None = None, url: str | None = None) -> SourceDocument:
    resolved_path = path.resolve()
    if not path.exists():
        return SourceDocument(
            title=title or path.stem,
            url=url,
            text="",
            origin=str(resolved_path),
            found=False,
            size_bytes=0,
            error="Archivo no encontrado.",
        )

    suffix = path.suffix.casefold()
    try:
        text = _read_by_extension(path, suffix)
    except Exception as exc:
        return SourceDocument(
            title=title or path.stem,
            url=url,
            text="",
            origin=str(resolved_path),
            found=False,
            size_bytes=path.stat().st_size,
            error=f"No se ha podido leer el archivo: {exc}",
        )

    return SourceDocument(
        title=title or _title_from_text(text) or path.stem,
        url=url,
        text=text,
        origin=str(resolved_path),
        found=True,
        size_bytes=path.stat().st_size,
    )


def load_from_text(text: str, title: str, url: str | None = None) -> SourceDocument:
    return SourceDocument(
        title=title,
        url=url,
        text=text,
        origin="contenido pegado manualmente",
        found=True,
        size_bytes=len(text.encode("utf-8")),
    )


def load_from_confluence_url(url: str, title: str | None = None, timeout_seconds: int = 30) -> SourceDocument:
    api_url = _confluence_api_url(url)
    target_url = api_url or url
    request = urllib.request.Request(target_url, headers=_auth_headers())

    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            body = response.read()
            content_type = response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as exc:
        return _failed_url_document(url, title, f"HTTP {exc.code}: {exc.reason}")
    except urllib.error.URLError as exc:
        return _failed_url_document(url, title, f"No se ha podido conectar: {exc.reason}")
    except TimeoutError:
        return _failed_url_document(url, title, "Tiempo de espera agotado.")

    text, detected_title = _decode_confluence_response(body, content_type, using_api=api_url is not None)
    return SourceDocument(
        title=title or detected_title or _title_from_url(url),
        url=url,
        text=text,
        origin=url,
        found=True,
        size_bytes=len(body),
    )


def _read_by_extension(path: Path, suffix: str) -> str:
    if suffix in {".md", ".txt"}:
        return read_text_file(path)
    if suffix in {".html", ".htm"}:
        return _html_to_text(read_text_file(path))
    if suffix == ".pdf":
        return _read_pdf(path)
    if suffix == ".docx":
        return _read_docx(path)
    return read_text_file(path)


def _read_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("para leer PDF instala la dependencia opcional pypdf") from exc

    reader = PdfReader(str(path))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _read_docx(path: Path) -> str:
    try:
        from docx import Document
    except ImportError as exc:
        raise RuntimeError("para leer DOCX instala la dependencia opcional python-docx") from exc

    document = Document(str(path))
    return "\n".join(paragraph.text for paragraph in document.paragraphs)


def _auth_headers() -> dict[str, str]:
    headers = {"Accept": "application/json, text/html;q=0.9, text/plain;q=0.8"}
    bearer = os.getenv("CONFLUENCE_PAT") or os.getenv("CONFLUENCE_TOKEN")
    username = os.getenv("CONFLUENCE_USERNAME")
    api_token = os.getenv("CONFLUENCE_API_TOKEN")

    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    elif username and api_token:
        token = base64.b64encode(f"{username}:{api_token}".encode("utf-8")).decode("ascii")
        headers["Authorization"] = f"Basic {token}"
    return headers


def _confluence_api_url(url: str) -> str | None:
    match = re.search(r"/pages/(?P<page_id>\d+)/", url)
    if not match:
        return None
    base_match = re.match(r"(?P<base>https?://[^/]+)", url)
    if not base_match:
        return None
    page_id = match.group("page_id")
    return f"{base_match.group('base')}/rest/api/content/{page_id}?expand=body.storage,title"


def _decode_confluence_response(body: bytes, content_type: str, using_api: bool) -> tuple[str, str | None]:
    raw = body.decode("utf-8", errors="replace")
    if using_api or "application/json" in content_type:
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            return raw, None
        title = payload.get("title")
        storage = payload.get("body", {}).get("storage", {}).get("value", "")
        return _html_to_text(storage) if storage else raw, title
    if "html" in content_type.casefold() or "<html" in raw.casefold():
        return _html_to_text(raw), _title_from_html(raw)
    return raw, None


def _html_to_text(html: str) -> str:
    parser = _TextExtractor()
    parser.feed(html)
    return parser.text()


def _title_from_text(text: str) -> str | None:
    for line in text.splitlines():
        normalized = line.strip().lstrip("#").strip()
        if normalized:
            return normalized
    return None


def _title_from_html(html: str) -> str | None:
    match = re.search(r"<title[^>]*>(?P<title>.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    if not match:
        return None
    return re.sub(r"\s+", " ", match.group("title")).strip()


def _title_from_url(url: str) -> str:
    tail = url.rstrip("/").split("/")[-1]
    return urllib.request.url2pathname(tail).replace("+", " ") or "Confluence"


def _failed_url_document(url: str, title: str | None, error: str) -> SourceDocument:
    return SourceDocument(
        title=title or _title_from_url(url),
        url=url,
        text="",
        origin=url,
        found=False,
        size_bytes=0,
        error=error,
    )


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"}:
            self._skip_depth += 1
        if tag in {"p", "br", "div", "li", "tr", "h1", "h2", "h3", "h4"}:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"} and self._skip_depth:
            self._skip_depth -= 1
        if tag in {"p", "div", "li", "tr", "h1", "h2", "h3", "h4"}:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        value = re.sub(r"\s+", " ", data).strip()
        if value:
            self._parts.append(value)

    def text(self) -> str:
        text = " ".join(self._parts)
        lines = [line.strip() for line in re.split(r"\n+", text) if line.strip()]
        return "\n".join(lines)
