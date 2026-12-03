#!/usr/bin/env python3
"""대화를 memory/log/YYYY-MM-DD.md 에 자동 기록하는 공용 hook (Claude Code·Codex·agy·opencode).

usage: memory_log.py prompt   사용자 메시지 기록 (Claude/Codex UserPromptSubmit, opencode 플러그인)
       memory_log.py stop     에이전트 최종 답변 기록 (Claude/Codex Stop, opencode 플러그인)
       memory_log.py agy      agy Stop 하나로 사용자 메시지 + 답변을 함께 기록
hook 입력 JSON은 stdin으로 받는다. 실패해도 대화를 막지 않도록 항상 exit 0.
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]  # .claude/hooks/ 의 두 단계 위 = 프로젝트 루트
MAX_CHARS = 4000  # shortcut: 긴 답변은 잘라서 저장, 전문이 필요하면 각 도구의 transcript 참조


def claude_last_reply(transcript_path):
    """Claude Code transcript: 마지막 사용자 메시지 이후 assistant 텍스트 블록을 모은다."""
    texts = []
    for line in reversed(Path(transcript_path).read_text(encoding="utf-8").splitlines()):
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        content = (entry.get("message") or {}).get("content")
        if entry.get("type") == "user":
            # tool_result 는 사용자 발화가 아니므로 계속 거슬러 올라간다
            if not (isinstance(content, list) and any(
                    isinstance(c, dict) and c.get("type") == "tool_result" for c in content)):
                break
        elif entry.get("type") == "assistant" and isinstance(content, list):
            for c in reversed(content):
                if isinstance(c, dict) and c.get("type") == "text" and c.get("text", "").strip():
                    texts.append(c["text"].strip())
    return "\n\n".join(reversed(texts))


def agy_last_reply(transcript_path):
    """agy transcript: 마지막 USER_INPUT 이후 내용이 있는 PLANNER_RESPONSE 들."""
    texts = []
    for line in Path(transcript_path).read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("type") == "USER_INPUT":
            texts = []
        elif e.get("type") == "PLANNER_RESPONSE" and (e.get("content") or "").strip():
            texts.append(e["content"].strip())
    return "\n\n".join(texts)


def clip(text):
    return text if len(text) <= MAX_CHARS else text[:MAX_CHARS] + "\n\n…(이하 생략)"


def write(entries, session, tool):
    now = datetime.now()
    log_dir = PROJECT / "memory" / "log"
    log_dir.mkdir(parents=True, exist_ok=True)
    with (log_dir / f"{now:%Y-%m-%d}.md").open("a", encoding="utf-8") as f:
        for who, text in entries:
            if text:
                f.write(f"## {now:%H:%M} {who} <!-- {tool} {session[:8]} -->\n\n{clip(text)}\n\n")


def main(mode, data):
    if mode == "agy":
        if data.get("continuationActive"):  # 같은 턴을 Stop hook이 이어붙인 경우: 사용자 메시지 중복 방지
            prompt = ""
        else:
            prompt = data.get("lastUserInput") or ""
            m = re.search(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", prompt, re.S)
            prompt = (m.group(1) if m else prompt).strip()
        reply = agy_last_reply(data["transcriptPath"]) if data.get("transcriptPath") else ""
        write([("사용자", prompt), ("에이전트", reply)], data.get("conversationId") or "", "agy")
        return

    session = data.get("session_id") or ""
    tool = data.get("tool") or ("codex" if "turn_id" in data else "claude")
    if mode == "prompt":
        write([("사용자", (data.get("prompt") or "").strip())], session, tool)
    elif mode == "stop" and not data.get("stop_hook_active"):
        reply = (data.get("last_assistant_message") or "").strip()
        if not reply and tool == "claude" and data.get("transcript_path"):
            reply = claude_last_reply(data["transcript_path"])
        write([("에이전트", reply)], session, tool)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        main(mode, json.load(sys.stdin))
    except Exception as e:  # hook 오류로 대화가 막히면 안 된다
        print(f"memory_log hook error: {e}", file=sys.stderr)
    if mode in ("stop", "agy"):
        print("{}")  # Codex·agy 의 Stop hook은 stdout에 JSON을 기대한다 (Claude는 {} 를 무시)
    sys.exit(0)
