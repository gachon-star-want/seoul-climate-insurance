// opencode 2.x 서버 플러그인: 대화를 .claude/hooks/memory_log.py 로 memory/log 에 기록한다.
// opencode 패키지는 import 하지 않는다 (프로젝트 폴더의 단일 파일에서는 해석되지 않음).
import { spawnSync } from "node:child_process";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const script = join(root, ".claude", "hooks", "memory_log.py");
const log = (mode, data) =>
  spawnSync("python3", [script, mode], {
    input: JSON.stringify({ ...data, tool: "opencode" }),
    cwd: root,
    timeout: 10000,
  });
const buf = new Map(); // sessionID -> 마지막 프롬프트 이후 assistant 텍스트들

export default {
  id: "smartcity-memory-log",
  async setup(ctx) {
    const isChild = async (sessionID) =>
      (await ctx.session.get({ sessionID }).catch(() => null))?.parentID != null;

    await ctx.session.hook("prompt", async (e) => {
      if (await isChild(e.sessionID)) return; // 서브에이전트 세션은 기록하지 않음
      buf.set(e.sessionID, []);
      log("prompt", { prompt: e.prompt?.text ?? "", session_id: e.sessionID });
    });

    (async () => {
      for await (const ev of ctx.event.subscribe({
        types: ["session.text.ended", "session.execution.succeeded", "session.execution.interrupted", "session.execution.failed"],
      })) {
        const d = ev.data ?? ev;
        const texts = buf.get(d.sessionID);
        if (!texts) continue;
        if (ev.type === "session.text.ended") {
          if (d.text?.trim()) texts.push(d.text.trim());
          continue;
        }
        buf.delete(d.sessionID);
        if (texts.length) log("stop", { last_assistant_message: texts.join("\n\n"), session_id: d.sessionID });
      }
    })().catch(() => {});
  },
};
