"""Validate complete Git tree changes before narrowing branch checks."""

import re
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlsplit

from ci_backfill import SECRET
from markdown_it import MarkdownIt

DOCUMENTS = {"README.md", "MANUAL.md"}


def eligible(base, merge):
    """Only exact regular-file modifications. Never fold a rename into one path."""
    if not all(re.fullmatch("[0-9a-f]{40}", sha) for sha in (base, merge)):
        return []
    try:
        raw = subprocess.check_output(
            [
                "git",
                "diff",
                "--raw",
                "-z",
                "--no-renames",
                "--no-ext-diff",
                "--no-textconv",
                "--no-abbrev",
                base,
                merge,
                "--",
            ],
            stderr=subprocess.PIPE,
        )
        if not raw or not raw.endswith(b"\0"):
            return []
        fields = raw[:-1].split(b"\0")
        paths = []
        for header, name in zip(fields[::2], fields[1::2], strict=True):
            if not re.fullmatch(rb":100644 100644 [0-9a-f]{40} [0-9a-f]{40} M", header):
                return []
            path = name.decode("utf8")
            if path not in DOCUMENTS or path in paths:
                return []
            paths.append(path)
        return paths
    except (OSError, subprocess.CalledProcessError, ValueError):
        return []


def scope(tier, base, target, *, validator_ready, source_verified=True):
    if tier not in ("dev", "main"):
        return [], "release or unsupported tier"
    if not validator_ready or not source_verified:
        return [], "validator or source unavailable"
    paths = eligible(base, target)
    return paths, "registered documentation only" if paths else "incomplete or ineligible diff"


def check_document(root, name):
    root = Path(root).resolve()
    file = (root / name).resolve()
    if not file.is_relative_to(root):
        raise ValueError("Document outside repository")
    source = file.read_text(encoding="utf-8")
    if SECRET.search(source):
        raise ValueError("Secret pattern in documentation")
    tokens = MarkdownIt("commonmark").parse(source)
    lines = source.splitlines()
    for token in tokens:
        if token.type == "fence":
            if token.map is None:
                raise ValueError("Missing fence range")
            end = token.map[1]
            if end <= token.map[0] + 1 or not re.match(
                rf"^\s{{0,3}}{re.escape(token.markup[0])}{{{len(token.markup)},}}\s*$",
                lines[end - 1],
            ):
                raise ValueError("Unclosed Markdown fence")
        for child in token.children or []:
            if child.type not in {"link_open", "image"}:
                continue
            target = child.attrGet("href") or child.attrGet("src") or ""
            parsed = urlsplit(str(target))
            if parsed.scheme or parsed.netloc or not parsed.path:
                continue
            resolved = (file.parent / unquote(parsed.path)).resolve()
            if not resolved.is_relative_to(root) or not resolved.exists():
                raise ValueError("Invalid local link")
