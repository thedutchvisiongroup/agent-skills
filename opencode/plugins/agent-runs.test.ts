// Runs the plugin against the real agentrun script in a temporary home.
import { afterAll, beforeEach, describe, expect, it } from "bun:test";
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, symlinkSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const home = mkdtempSync(join(tmpdir(), "agent-runs-"));
const skills = join(home, ".agents/skills");
mkdirSync(skills, { recursive: true });
symlinkSync(resolve(import.meta.dir, "../../skills/using-subagents"), join(skills, "using-subagents"));
Object.assign(process.env, {
  HOME: home,
  XDG_DATA_HOME: join(home, "data"),
  XDG_STATE_HOME: join(home, "state"),
  AGENT_RUNS_HOST: "testhost",
});
const { default: plugin } = await import("./agent-runs.ts");
afterAll(() => rmSync(home, { recursive: true, force: true }));

const sessions: Record<string, object> = {
  root: { id: "root", title: "Fix the export", location: { directory: home } },
  child: { id: "child", parentID: "root", agent: "implementer", title: "T1 CSV export", location: { directory: home } },
  grandchild: { id: "grandchild", parentID: "child", location: { directory: home } },
};

/** Feeds events to the plugin and returns what it left behind. */
async function run(events: [string, object][]) {
  let contextHook: (event: object) => Promise<void> = async () => {};
  let finished = () => {};
  const consumed = new Promise<void>((done) => (finished = done));
  await plugin.setup({
    session: {
      get: async ({ sessionID }: { sessionID: string }) => sessions[sessionID],
      hook: async (_name: string, callback: typeof contextHook) => {
        contextHook = callback;
      },
    },
    event: {
      subscribe: async function* () {
        for (const [type, data] of events) yield { type, data };
        finished();
      },
    },
  } as never);
  await consumed;
  return { contextHook, state: readState() };
}

function readState() {
  const folder = join(home, "data/agent-runs/sessions/testhost");
  const files = readdirSync(folder).filter((name) => name.endsWith(".json"));
  expect(files).toHaveLength(1);
  return JSON.parse(readFileSync(join(folder, files[0]!), "utf8"));
}

const started = (sessionID: string): [string, object] => ["session.execution.started", { sessionID }];
const succeeded = (sessionID: string): [string, object] => ["session.execution.succeeded", { sessionID }];

describe("agent-runs plugin", () => {
  beforeEach(() => rmSync(join(home, "data"), { recursive: true, force: true }));

  it("reports a running and a finished session", async () => {
    const { state } = await run([started("root")]);
    expect(state).toMatchObject({ state: "working", request: "Fix the export", harness: "opencode" });
    expect((await run([started("root"), succeeded("root")])).state.state).toBe("idle");
  });

  it("counts subagents as work of their root session", async () => {
    const events = [started("root"), started("grandchild"), succeeded("root")];
    expect((await run(events)).state.state).toBe("working");
    expect((await run([...events, succeeded("grandchild")])).state.state).toBe("idle");
  });

  it("follows every subagent until it ends", async () => {
    const events = [started("root"), started("child"), started("grandchild")];
    const { workers } = (await run(events)).state;
    expect(Object.values(workers)).toMatchObject([{ name: "implementer T1 CSV export" }, { name: "subagent" }]);
    const ended = await run([...events, succeeded("child")]);
    expect(Object.keys(ended.state.workers)).toEqual(["grandchild"]);
  });

  it("sees a model request of a subagent as its activity", async () => {
    const { contextHook } = await run([started("root")]);
    await contextHook({ sessionID: "child", system: [] });
    for (let i = 0; i < 100 && !readState().workers.child; i++) await Bun.sleep(50);
    expect(readState().workers.child.name).toBe("implementer T1 CSV export");
  });

  it("shows an open question of a subagent until it is answered", async () => {
    const asked: [string, object][] = [
      started("child"),
      ["permission.asked", { sessionID: "child" }],
      started("grandchild"),
    ];
    expect((await run(asked)).state.state).toBe("waiting");
    const answered: [string, object][] = [...asked, ["permission.replied", { sessionID: "child" }]];
    expect((await run(answered)).state.state).toBe("working");
    const form: [string, object][] = [started("root"), ["form.created", { form: { sessionID: "root" } }]];
    expect((await run(form)).state.state).toBe("waiting");
  });

  it("reports why a session failed", async () => {
    const failed: [string, object] = [
      "session.execution.failed",
      { sessionID: "root", error: { type: "provider.quota", message: "limit reached" } },
    ];
    expect((await run([started("root"), failed])).state).toMatchObject({
      state: "stopped",
      error: "provider.quota: limit reached",
    });
  });

  it("keeps waiting until every open question is answered", async () => {
    const asked: [string, object][] = [
      started("child"),
      started("grandchild"),
      ["permission.asked", { sessionID: "child" }],
      ["permission.asked", { sessionID: "grandchild" }],
      ["permission.replied", { sessionID: "child" }],
    ];
    expect((await run(asked)).state.state).toBe("waiting");
    const answered: [string, object][] = [...asked, ["permission.replied", { sessionID: "grandchild" }]];
    expect((await run(answered)).state.state).toBe("working");
  });

  it("keeps the reason of a failure when a subagent ends later, until the session starts again", async () => {
    const failed: [string, object][] = [
      started("root"),
      started("child"),
      ["session.execution.failed", { sessionID: "root", error: { type: "provider.quota", message: "limit reached" } }],
      succeeded("child"),
    ];
    expect((await run(failed)).state).toMatchObject({ state: "stopped", error: "provider.quota: limit reached" });
    expect((await run([...failed, started("root")])).state.state).toBe("working");
  });

  it("adds the same machine rules to every model request", async () => {
    const { contextHook } = await run([started("root")]);
    const requests = [{ sessionID: "root", system: [] as { text: string }[] }, { sessionID: "child", system: [] as { text: string }[] }];
    for (const request of requests) await contextHook(request);
    expect(requests[0]!.system[0]!.text).toContain("agentrun.py heavy --");
    expect(requests[1]!.system).toEqual(requests[0]!.system);
  });
});
