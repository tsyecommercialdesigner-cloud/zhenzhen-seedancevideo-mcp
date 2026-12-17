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


def safe_text_diff(base, target, paths):
    """Preserve executable semantics, allowing only the documented release pins."""

    # Keep commands outside code fences and resolved Markdown targets in scope.
    command = re.compile(
        r"(?i)(?<![a-z0-9_])(?:uvx?|git|gh|pip3?|py|python3?|pwsh|powershell|curl|wget|winget|"
        r"seedance-maintenance|zhenzhen-seedance-video)(?:\.exe)?\s+\S|"
        r"(?<!\w)(?:invoke|start|get|set|remove|new|expand|install)-[a-z]+|"
        r"https?://|--[a-z]|\.ps1\b|\.exe\b"
    )
    release_page = re.compile(
        r"https://github\.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/"
        r"releases/tag/v[0-9]+\.[0-9]+\.[0-9]+"
    )

    def signature(ref, name):
        text = subprocess.check_output(["git", "show", f"{ref}:{name}"]).decode("utf8")
        tokens = MarkdownIt().parse(text)
        values = []
        for token in tokens:
            if token.type in ("code_block", "fence", "html_block"):
                body = token.content
                if name == "MANUAL.md":
                    body = re.sub(
                        r"(?m)^(\$ExpectedCommit = )'(待确认|[0-9a-f]{40})'$", r"\1<commit>", body
                    )
                    body = re.sub(
                        r"(?m)^(\$(?:ProofHash|BootstrapHash|Digest) = )'(待确认|[0-9a-f]{64})'$",
                        r"\1<digest>",
                        body,
                    )
                    body = re.sub(
                        r"(?m)^(\$(?:Proof|Bootstrap|Bundle)Size = )[0-9]+$", r"\1<size>", body
                    )
                values.append((token.type, token.info, body))
            # Emphasis can split an executable from its arguments. Keep the
            # entire visible inline block so argument-only edits also count.
            visible = []
            for child in token.children or []:
                if child.type in ("text", "code_inline"):
                    visible.append(child.content)
                elif child.type in ("softbreak", "hardbreak"):
                    visible.append(" ")
                if child.type in ("link_open", "image"):
                    url = str(child.attrGet("href" if child.type == "link_open" else "src"))
                    if not (
                        name == "MANUAL.md"
                        and child.type == "link_open"
                        and release_page.fullmatch(url)
                    ):
                        values.append((child.type, url))
                if child.type == "html_inline" or (
                    child.type == "text" and command.search(child.content)
                ):
                    values.append((child.type, child.content))
                if child.type == "code_inline" and not re.fullmatch(
                    "[0-9a-f]{40}|[0-9a-f]{64}", child.content
                ):
                    values.append(child.content)
            prose = "".join(visible)
            if command.search(prose):
                values.append(("command", prose))
        return values

    try:
        return all(signature(base, p) == signature(target, p) for p in paths)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
