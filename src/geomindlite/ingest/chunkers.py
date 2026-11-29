"""Chunkers: heading-aware markdown split + bounded-window plain text."""

from __future__ import annotations

import re

from geomindlite.ingest.loaders import SegmentDraft

_MAX_CHARS = 1200
_OVERLAP_CHARS = 120
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")


def chunk_plain(text: str) -> list[SegmentDraft]:
    """Paragraph-merge plain text into bounded windows with overlap."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    return _merge_windows(paragraphs, segment_type="paragraph")


def split_markdown(text: str) -> list[SegmentDraft]:
    """Split on headings; each section keeps its heading chain in the
    locator; oversized sections fall back to bounded windows."""
    sections: list[tuple[str, str]] = []  # (heading_path, body)
    current_path: list[str] = []
    current_lines: list[str] = []

    def flush() -> None:
        body = "\n".join(current_lines).strip()
        if body:
            sections.append((" > ".join(current_path), body))

    for line in text.splitlines():
        match = _HEADING_RE.match(line)
        if match:
            flush()
            level = len(match.group(1))
            heading = match.group(2).strip()
            del current_path[level - 1 :]
            current_path.insert(level - 1, heading)
            current_lines = [line]
        else:
            current_lines.append(line)
    flush()

    drafts: list[SegmentDraft] = []
    for index, (heading_path, body) in enumerate(sections):
        chunks = [body] if len(body) <= _MAX_CHARS else [
            c.text for c in _merge_windows(
                [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()],
                segment_type="paragraph",
            )
        ]
        for chunk_index, chunk in enumerate(chunks):
            is_heading_chunk = chunk_index == 0 and chunk.startswith("#")
            drafts.append(
                SegmentDraft(
                    text=chunk,
                    segment_type="heading" if is_heading_chunk else "paragraph",
                    locator={
                        "section": index,
                        "heading_path": heading_path,
                        "chunk": chunk_index,
                    },
                )
            )
    return drafts


def _merge_windows(
    paragraphs: list[str], *, segment_type: str
) -> list[SegmentDraft]:
    """Greedy merge into ≤_MAX_CHARS windows with _OVERLAP_CHARS carry."""
    drafts: list[SegmentDraft] = []
    window: list[str] = []
    size = 0

    def flush() -> None:
        nonlocal window, size
        if window:
            drafts.append(
                SegmentDraft(
                    text="\n\n".join(window),
                    segment_type=segment_type,
                    locator={"chunk": len(drafts)},
                )
            )
            # carry overlap tail
            tail: list[str] = []
            tail_size = 0
            for para in reversed(window):
                if tail_size + len(para) > _OVERLAP_CHARS:
                    break
                tail.insert(0, para)
                tail_size += len(para)
            window = tail
            size = tail_size

    for paragraph in paragraphs:
        if size + len(paragraph) + 2 > _MAX_CHARS and window:
            flush()
        window.append(paragraph)
        size += len(paragraph) + 2
    if window:
        flush()
    return drafts
