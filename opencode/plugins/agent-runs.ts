/**
 * Connects OpenCode v2 to the agentrun script of the using-subagents skill:
 * every agent learns the rules of the shared machine, and every session shows
 * up in `agentrun ps`. Subagents count as work of their root session, which also
 * shows when each of them was last active.
 *
 * Never throws into the host: without the script or Python nothing happens.
 */
import { spawn } from "node:child_process";
import { join } from "node:path";

const SCRIPT = join(process.env.HOME ?? "", ".agents/skills/using-subagents/scripts/agentrun.py");
const HEARTBEAT_MS = 60_000;

type Session = {
  id: string;
  parentID?: string;
  agent?: string;
  title?: string;
  location: { directory: string };
};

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
  const waiting = new Map<string, Set<string>>(); // root session → sessions with an open question
  const failures = new Map<string, string>(); // root session → why it stopped
  const reported = new Map<string, number>(); // session → when it was last active

  /** The session itself and the root session it works for. */
  async function lookup(sessionID: string): Promise<{ session: Session; root: Session }> {
    const session = await ctx.session.get({ sessionID });
    let root = session;
    while (root.parentID) root = await ctx.session.get({ sessionID: root.parentID });
    return { session, root };
  }

  async function report(root: Session, session: Session, ended = false): Promise<void> {
    const error = failures.get(root.id);
    const state = error
      ? "failed"
      : waiting.get(root.id)?.size
        ? "waiting"
        : running.get(root.id)?.size
          ? "started"
          : "finished";
    reported.set(session.id, Date.now());
    const worker = session.id !== root.id && {
      agent_id: session.id,
      agent_type: [session.agent, session.title].filter(Boolean).join(" "),
      agent_ended: ended,
    };
    await agentrun({
      hook_event_name: state,
      session_id: root.id,
      cwd: root.location.directory,
      title: root.title,
      error,
      ...worker,
    });
  }

  async function handle(type: string, data: EventData): Promise<void> {
    const sessionID = data.sessionID ?? data.form?.sessionID;
    if (!sessionID) return;
    const change = CHANGES[type];
    if (!change) return;
    const { session, root } = await lookup(sessionID);
    const active = members(running, root.id);
    const asking = members(waiting, root.id);
    if (change === "start") active.add(sessionID);
    if (change === "end") active.delete(sessionID);
    if (change === "ask") asking.add(sessionID);
    if (change === "answer" || change === "end") asking.delete(sessionID);
    if (sessionID === root.id && change === "start") failures.delete(root.id);
    if (sessionID === root.id && type === "session.execution.failed") {
      failures.set(root.id, `${data.error?.type}: ${data.error?.message}`);
    }
    await report(root, session, change === "end");
  }

  // Asked once, so the text stays identical and the prompt cache keeps working.
  const rules = agentrun({ hook_event_name: "context" });
  await ctx.session.hook("context", async (event) => {
    const text = await rules;
    if (text) event.system.push({ type: "text", text });
    if (Date.now() - (reported.get(event.sessionID) ?? 0) <= HEARTBEAT_MS) return;
    lookup(event.sessionID)
      .then(({ session, root }) => report(root, session))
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

function members(sets: Map<string, Set<string>>, root: string): Set<string> {
  const found = sets.get(root) ?? new Set<string>();
  sets.set(root, found);
  return found;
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
