/**
 * Connects OpenCode v2 to the agentrun script of the using-subagents skill:
 * every agent learns the rules of the shared machine, and every session shows
 * up in `agentrun ps`. Subagents count as work of their root session.
 *
 * Never throws into the host: without the script or Python nothing happens.
 */
import { spawn } from "node:child_process";
import { join } from "node:path";

const SCRIPT = join(process.env.HOME ?? "", ".agents/skills/using-subagents/scripts/agentrun.py");
const HEARTBEAT_MS = 60_000;

type Session = { id: string; parentID?: string; title?: string; location: { directory: string } };

/** The part of the v2 plugin context this plugin uses. */
type Context = {
  session: {
    get(input: { sessionID: string }): Promise<Session>;
    hook(name: "context", callback: (event: ContextEvent) => Promise<void>): Promise<unknown>;
  };
  event: {
    subscribe(options: { signal: AbortSignal }): AsyncIterable<{ type: string; data: EventData }>;
  };
};
type ContextEvent = { sessionID: string; system: { type: "text"; text: string }[] };
type EventData = {
  sessionID?: string;
  form?: { sessionID: string };
  error?: { type?: string; message?: string };
};

/** Sends one hook event to agentrun and returns its output, "" on failure. */
function agentrun(event: Record<string, unknown>): Promise<string> {
  return new Promise((resolve) => {
    let output = "";
    const child = spawn("python3", [SCRIPT, "hook", "opencode"], {
      stdio: ["pipe", "pipe", "ignore"],
      timeout: 10_000,
      env: process.env,
    });
    child.stdout.on("data", (chunk) => (output += chunk));
    child.on("error", () => resolve(""));
    child.on("close", () => resolve(output.trim()));
    child.stdin.on("error", () => {});
    child.stdin.end(JSON.stringify(event));
  });
}

async function setup(ctx: Context): Promise<() => void> {
  const running = new Map<string, Set<string>>(); // root session → running sessions
  const waiting = new Set<string>(); // root sessions with an open question
  const reported = new Map<string, number>();

  async function rootOf(sessionID: string): Promise<Session> {
    let session = await ctx.session.get({ sessionID });
    while (session.parentID) session = await ctx.session.get({ sessionID: session.parentID });
    return session;
  }

  async function report(root: Session, error?: string): Promise<void> {
    const busy = running.get(root.id)?.size;
    const state = error ? "failed" : waiting.has(root.id) ? "waiting" : busy ? "started" : "finished";
    reported.set(root.id, Date.now());
    await agentrun({
      hook_event_name: state,
      session_id: root.id,
      cwd: root.location.directory,
      title: root.title,
      error,
    });
  }

  async function handle(type: string, data: EventData): Promise<void> {
    const sessionID = data.sessionID ?? data.form?.sessionID;
    if (!sessionID) return;
    const change = CHANGES[type];
    if (!change) return;
    const root = await rootOf(sessionID);
    const active = running.get(root.id) ?? new Set();
    running.set(root.id, active);
    if (change === "start") active.add(sessionID);
    if (change === "end") active.delete(sessionID);
    if (change === "ask") waiting.add(root.id);
    if (change === "answer" || (change === "end" && sessionID === root.id)) waiting.delete(root.id);
    const failed = type === "session.execution.failed" && sessionID === root.id;
    await report(root, failed ? `${data.error?.type}: ${data.error?.message}` : undefined);
  }

  // Asked once, so the text stays identical and the prompt cache keeps working.
  const rules = agentrun({ hook_event_name: "context" });
  await ctx.session.hook("context", async (event) => {
    const text = await rules;
    if (text) event.system.push({ type: "text", text });
    rootOf(event.sessionID)
      .then((root) => {
        if (Date.now() - (reported.get(root.id) ?? 0) > HEARTBEAT_MS) return report(root);
      })
      .catch(() => {});
  });

  const controller = new AbortController();
  void (async () => {
    for await (const { type, data } of ctx.event.subscribe({ signal: controller.signal })) {
      await handle(type, data).catch(() => {});
    }
  })().catch(() => {});
  return () => controller.abort();
}

const CHANGES: Record<string, "start" | "end" | "ask" | "answer"> = {
  "session.execution.started": "start",
  "session.execution.succeeded": "end",
  "session.execution.failed": "end",
  "session.execution.interrupted": "end",
  "permission.asked": "ask",
  "form.created": "ask",
  "permission.replied": "answer",
  "form.replied": "answer",
  "form.cancelled": "answer",
};

export default { id: "agent-runs", setup };
