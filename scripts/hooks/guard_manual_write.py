"""Report edits to this workspace's member manual without granting tool permissions."""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATCH_PATH = re.compile(r"^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+)$", re.M)
MESSAGES = {
    "PreToolUse": (
        "写入 MANUAL.md 前，请完整阅读本项目 openspec/specs/manual-writing/spec.md "
        "和 openspec/specs/manual-writing/guide.md。重写时核对必需章节，"
        "发布回填时核对正式标签、完整 SHA 和验收证据。"
    ),
    "PostToolUse": (
        "请对最终 MANUAL.md 运行本项目 AGENTS.md 中的手册校验命令并逐项复核内容。"
        "未运行或失败时报告原因，修复后复验。此提醒未执行校验。"
    ),
}


def targets(tool, args):
    if tool in {"Write", "Edit", "MultiEdit"}:
        path = args.get("file_path")
        return [path] if isinstance(path, str) else []
    if tool == "apply_patch":
        patch = args.get("command") or args.get("patch")
        if isinstance(patch, str):
            return PATCH_PATH.findall(patch.replace("\r\n", "\n"))
    return []


def main():
    event = json.load(sys.stdin)
    phase = event.get("hook_event_name")
    args = event.get("tool_input")
    if phase not in MESSAGES or not isinstance(args, dict):
        return
    cwd = Path(event.get("cwd") or ROOT)
    manual = ROOT / "MANUAL.md"
    for path in targets(event.get("tool_name"), args):
        target = cwd / path
        if not target.is_relative_to(ROOT):
            continue
        name = target.relative_to(ROOT).as_posix()
        if target == manual:
            label = "根手册"
        elif re.fullmatch(r"\.local/manuals/v[0-9]+\.[0-9]+\.[0-9]+/MANUAL\.md", name):
            label = (
                "授权副本 "
                + target.parent.name
                + "，须传实际路径、--authorized、--tag 和可信 --commit"
            )
        else:
            continue
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": phase,
                        "additionalContext": label
                        + "。"
                        + MESSAGES[phase]
                        + " 提醒不授予权限，须复核最终文件。",
                    }
                }
            )
        )
        return


if __name__ == "__main__":
    main()
