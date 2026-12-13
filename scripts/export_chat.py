"""Export a Claude Code conversation to readable Markdown for the assignment record.

    uv run python scripts/export_chat.py                 # newest conversation that mentions this project
    uv run python scripts/export_chat.py <session-id>    # a specific one

Writes docs/CHAT_TRANSCRIPT.md (or docs/CHAT_TRANSCRIPT_<id>.md for a specific session).
Keeps: your messages, Claude's replies, and a one-line note for each tool Claude ran.
Drops: tool output, hidden system text, and Claude's internal reasoning.
Claude Code stores conversations in ~/.claude/projects/<folder>/<session-id>.jsonl.
"""
import json, re, sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECTS = Path.home() / ".claude" / "projects"


def strip_hidden(text):
    text = re.sub(r"<system-reminder>.*?</system-reminder>", "", text, flags=re.S)
    text = re.sub(r"<ide_[a-z_]+>.*?</ide_[a-z_]+>", "", text, flags=re.S)
    return text.strip()


def tool_line(block):
    name = block.get("name", "tool")
    inp = block.get("input", {}) or {}
    desc = inp.get("description") or ""
    path = inp.get("file_path") or inp.get("url") or ""
    if name == "Bash":
        first = (inp.get("command") or "").strip().splitlines()[0:1]
        detail = desc or (first[0][:100] if first else "")
    elif path:
        detail = path.replace(str(Path.home()), "~")
    else:
        detail = desc or inp.get("action", "") or ""
    return f"- *{name}*: {detail}".rstrip(": ")


def find_session(arg):
    files = sorted(PROJECTS.glob("*/*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    if arg:
        return next(p for p in files if p.stem.startswith(arg))
    for p in files:
        if "runoff_map" in p.read_text(errors="ignore"):
            return p
    raise SystemExit("No conversation mentioning runoff_map found.")


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else None
    src = find_session(arg)
    out_lines = [f"# Chat transcript: Vancouver Runoff Tracer\n",
                 f"Exported {datetime.now():%Y-%m-%d %H:%M} from Claude Code session `{src.stem}`. "
                 "Tool output and Claude's internal reasoning are omitted. Each tool call is shown as one line.\n"]
    pending_tools = []

    def flush_tools():
        if pending_tools:
            out_lines.append("<details><summary>" + f"{len(pending_tools)} tool call(s)</summary>\n")
            out_lines.extend(pending_tools)
            out_lines.append("\n</details>\n")
            pending_tools.clear()

    for line in src.read_text().splitlines():
        d = json.loads(line)
        if d.get("isSidechain"):
            continue
        t = d.get("type")
        raw_ts = d.get("timestamp") or ""
        try:
            ts = datetime.fromisoformat(raw_ts.replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d %H:%M")
        except ValueError:
            ts = raw_ts[:16]
        if t == "attachment" and d["attachment"].get("type") == "queued_command":
            flush_tools()
            text = strip_hidden(str(d["attachment"].get("prompt", "")))
            if text:
                out_lines.append(f"## Terri (sent while Claude was working) · {ts}\n\n{text}\n")
            continue
        msg = d.get("message") or {}
        content = msg.get("content")
        if t == "user":
            if isinstance(content, str):
                parts = [content]
            else:
                parts = [b.get("text", "") for b in content or [] if b.get("type") == "text"]
            text = strip_hidden("\n".join(parts))
            if text:
                flush_tools()
                out_lines.append(f"## Terri · {ts}\n\n{text}\n")
        elif t == "assistant" and isinstance(content, list):
            for b in content:
                if b.get("type") == "text" and b.get("text", "").strip():
                    flush_tools()
                    out_lines.append(f"### Claude\n\n{b['text'].strip()}\n")
                elif b.get("type") == "tool_use":
                    pending_tools.append(tool_line(b))
    flush_tools()

    name = "CHAT_TRANSCRIPT.md" if not arg else f"CHAT_TRANSCRIPT_{src.stem[:8]}.md"
    out = ROOT / "docs" / name
    out.write_text("\n".join(out_lines))
    print(f"Wrote {out} ({out.stat().st_size / 1000:.0f} KB) from {src}")


if __name__ == "__main__":
    main()
