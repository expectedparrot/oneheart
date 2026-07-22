"""Concordia transcript rendering and report-embedding.

Two operations:

- :func:`render_transcript_html` — convert a Concordia simulation log JSON
  into a chat-bubble HTML snippet.
- :func:`embed_chat` — splice rendered HTML into a ``writeup/report.md`` at
  every ``<!-- CHAT_TRANSCRIPT -->`` placeholder marker.

The CLI surface lives in ``cli.py`` under the ``export`` sub-app:

    oneheart export chat-html <log.json> [-o <output.html>]
    oneheart export embed-chat <chat.html> <report.md>

Originally lived in the standalone ``goffman`` package; folded into
``oneheart`` because rendering Concordia transcripts is a natural part of
the Concordia toolchain rather than its own package.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PLACEHOLDER = "<!-- CHAT_TRANSCRIPT -->"

_DEFAULT_COLORS = {
    "left_bg": "#dbeafe",       # light blue
    "left_name": "#1e40af",     # dark blue
    "right_bg": "#fee2e2",      # light coral/pink
    "right_name": "#b91c1c",    # dark red
    "phase_line": "#9ca3af",    # gray-400
    "annotation": "#6b7280",    # gray-500
    "container_bg": "#f9fafb",  # gray-50
}


# ---------------------------------------------------------------------------
# Turn extraction
# ---------------------------------------------------------------------------

def extract_turns_from_log(log_path: str | Path) -> list[tuple[str, str, dict]]:
    """Read a Concordia simulation JSON log and extract dialogue turns.

    Returns a list of ``(speaker, message, metadata)`` tuples. ``metadata``
    may contain keys like ``phase``, ``step``, ``timestamp``.

    Uses regex matching on action summaries; does **not** require the
    concordia package.
    """
    with open(log_path, "r", encoding="utf-8") as f:
        log_data = json.load(f)

    turns: list[tuple[str, str, dict]] = []

    # Concordia logs come in several shapes.  We try the most common ones.
    entries = []
    if isinstance(log_data, list):
        entries = log_data
    elif isinstance(log_data, dict):
        for key in ("entries", "log", "actions", "events", "data"):
            if key in log_data and isinstance(log_data[key], list):
                entries = log_data[key]
                break
        if not entries:
            for v in log_data.values():
                if isinstance(v, list):
                    entries = v
                    break

    say_patterns = [
        re.compile(r"^(.+?)\s+said[:\s]+(.+)$", re.DOTALL),
        re.compile(r"^(.+?)\s+says[:\s]+(.+)$", re.DOTALL),
        re.compile(r"^(.+?):\s+(.+)$", re.DOTALL),
    ]

    for entry in entries:
        speaker: str | None = None
        message: str | None = None
        metadata: dict[str, Any] = {}

        if isinstance(entry, str):
            text = entry
        elif isinstance(entry, dict):
            for mkey in ("phase", "step", "timestamp", "time", "round"):
                if mkey in entry:
                    metadata[mkey] = entry[mkey]
            text = ""
            for tkey in ("action", "text", "summary", "content", "message",
                         "utterance", "description"):
                if tkey in entry and isinstance(entry[tkey], str):
                    text = entry[tkey]
                    break
            for skey in ("speaker", "agent", "actor", "name", "player"):
                if skey in entry and isinstance(entry[skey], str):
                    speaker = entry[skey]
                    break
            if speaker and text:
                message = text
        else:
            continue

        if message is None:
            text_to_parse = text
            for pat in say_patterns:
                m = pat.match(text_to_parse.strip())
                if m:
                    speaker = m.group(1).strip()
                    message = m.group(2).strip()
                    break

        if speaker and message:
            turns.append((speaker, message, metadata))

    return turns


# ---------------------------------------------------------------------------
# HTML rendering
# ---------------------------------------------------------------------------

def render_transcript_html(
    turns: list[tuple[str, str, dict]],
    output_path: str | Path | None = None,
    *,
    left_speaker: str | None = None,
    colors: dict[str, str] | None = None,
    title: str | None = None,
) -> str:
    """Render dialogue turns as chat-bubble HTML.

    Parameters
    ----------
    turns : list of (speaker, message, metadata) tuples.
    output_path : optional file path to write the HTML.
    left_speaker : name of the speaker whose bubbles appear on the left.
        If ``None``, the first speaker encountered is placed on the left.
    colors : optional dict overriding keys from ``_DEFAULT_COLORS``.
    title : optional title displayed above the chat container.

    Returns the HTML snippet.
    """
    c = {**_DEFAULT_COLORS, **(colors or {})}

    if left_speaker is None and turns:
        left_speaker = turns[0][0]

    bubbles: list[str] = []
    last_phase = None

    for speaker, message, meta in turns:
        phase = meta.get("phase")
        if phase and phase != last_phase:
            bubbles.append(
                f'<div style="display:flex;align-items:center;margin:18px 0 10px 0;">'
                f'<div style="flex:1;height:1px;background:{c["phase_line"]};"></div>'
                f'<span style="padding:0 12px;font-size:12px;color:{c["phase_line"]};'
                f'font-family:system-ui,sans-serif;white-space:nowrap;">{_esc(phase)}</span>'
                f'<div style="flex:1;height:1px;background:{c["phase_line"]};"></div>'
                f'</div>'
            )
            last_phase = phase

        is_left = (speaker == left_speaker)
        bg = c["left_bg"] if is_left else c["right_bg"]
        name_color = c["left_name"] if is_left else c["right_name"]
        align = "flex-start" if is_left else "flex-end"
        text_align = "left" if is_left else "right"
        radius = "18px 18px 18px 4px" if is_left else "18px 18px 4px 18px"

        annotation_parts = []
        for akey in ("step", "round", "timestamp", "time"):
            if akey in meta:
                annotation_parts.append(f"{akey}: {meta[akey]}")
        annotation_html = ""
        if annotation_parts:
            annotation_text = _esc(" | ".join(annotation_parts))
            annotation_html = (
                f'<div style="font-size:11px;color:{c["annotation"]};'
                f'margin-top:4px;font-family:system-ui,sans-serif;">'
                f'{annotation_text}</div>'
            )

        bubble = (
            f'<div style="display:flex;justify-content:{align};margin-bottom:12px;">'
            f'<div style="max-width:70%;text-align:{text_align};">'
            f'<div style="font-size:12px;font-weight:700;color:{name_color};'
            f'margin-bottom:2px;font-family:system-ui,sans-serif;">{_esc(speaker)}</div>'
            f'<div style="background:{bg};padding:10px 14px;border-radius:{radius};'
            f'font-size:14px;line-height:1.45;font-family:system-ui,sans-serif;'
            f'color:#1f2937;">{_esc(message)}</div>'
            f'{annotation_html}'
            f'</div></div>'
        )
        bubbles.append(bubble)

    title_html = ""
    if title:
        title_html = (
            f'<div style="font-size:16px;font-weight:700;margin-bottom:14px;'
            f'font-family:system-ui,sans-serif;color:#374151;">{_esc(title)}</div>'
        )

    html = (
        f'<div style="background:{c["container_bg"]};border:1px solid #e5e7eb;'
        f'border-radius:12px;padding:20px;max-width:640px;margin:24px auto;'
        f'font-family:system-ui,sans-serif;">\n'
        f'{title_html}\n'
        + "\n".join(bubbles)
        + "\n</div>\n"
    )

    if output_path is not None:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(html)

    return html


def _esc(text: str) -> str:
    """Minimal HTML escaping."""
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


# ---------------------------------------------------------------------------
# Embed into report.md
# ---------------------------------------------------------------------------

def embed_chat(chat_html_path: str | Path, report_md_path: str | Path) -> int:
    """Replace ``<!-- CHAT_TRANSCRIPT -->`` placeholders in ``report_md_path``.

    Returns the number of replacements made.
    """
    chat_html = Path(chat_html_path).read_text(encoding="utf-8")
    report = Path(report_md_path).read_text(encoding="utf-8")

    count = report.count(PLACEHOLDER)
    if count == 0:
        return 0

    updated = report.replace(PLACEHOLDER, chat_html)
    Path(report_md_path).write_text(updated, encoding="utf-8")
    return count
