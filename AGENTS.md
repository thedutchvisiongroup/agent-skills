# AGENTS.md

Context voor AI-agents die in deze repository werken.

## Wat is dit?

Gedeelde AI-agent-configuratie van The Dutch Vision Group. De repo is de enige
source of truth; alles wordt via **symlinks** naar de globale mappen van agent
harnesses gesynchroniseerd (configuratie in `claude/configs/` en
`antigravity/configs/` via een JSON-merge), dus wijzigingen zijn direct
zichtbaar in de gelinkte bestanden. OpenCode laadt agent- en
configuratiewijzigingen na een herstart; Claude Code en de Antigravity CLI na
een nieuwe sessie.

## Structuur

| Pad | Inhoud | Sync-doel |
| --- | ------ | --------- |
| `skills/<name>/SKILL.md` | Universele agent skills | `~/.agents/skills/`, `~/.claude/skills/`, `~/.codeium/windsurf/skills/`, `~/.gemini/config/skills/` |
| `opencode/agents/*.md` | OpenCode custom agents (frontmatter + body = system prompt) | `~/.config/opencode/agents/` (per bestand) |
| `opencode/configs/tdvg-standards.json` | Overschrijfbare TDVG-defaults | `~/.config/opencode/config.json` |
| `opencode/configs/tdvg-required.json` | Afgedwongen managed settings (`plan` en `general` uitgeschakeld; `compaction`/`summary`/`title` + `small_model` op `openrouter/z-ai/glm-5.3-flash`) | `/etc/opencode/opencode.jsonc` (root vereist) |
| `opencode/plugins/usage-tracking.ts` + `opencode/plugins/usage-tracking/*` | Usage-tracking plugin (real-time gebruik/kosten-telemetrie; het platte entry-bestand is vereist voor auto-discovery) | `~/.config/opencode/plugins/` (per bestand) |
| `opencode/plugins/agent-runs.ts` | Agent-runs plugin: geeft elke agent de machineregels mee en houdt de sessiestatus bij voor `agentrun ps` (test ernaast: `bun test opencode/plugins/agent-runs.test.ts`) | `~/.config/opencode/plugins/` |
| `opencode/command/usage-status.md` | `/usage-status` slash-commando (status van de usage-tracking plugin) | `~/.config/opencode/command/` (per bestand) |
| `opencode/<alles anders>` | Toekomstige OpenCode-content (themes, ...) | `~/.config/opencode/` 1-op-1 per bestand |
| `claude/CLAUDE.md` | Claude Code user-instructies | `~/.claude/CLAUDE.md` (symlink) |
| `claude/agents/*.md` | Claude Code subagents (frontmatter + body = system prompt) | `~/.claude/agents/` (per bestand) |
| `claude/configs/tdvg-settings.json` | Claude Code permissies (allow/ask/deny), geheugenlimiet per sessie en de `agentrun`-hooks | `~/.claude/settings.json` (JSON-merge) |
| `claude/configs/tdvg-mcp.json` | Claude Code MCP-servers (context7, deepwiki) | `~/.claude.json` → `mcpServers` (JSON-merge) |
| `antigravity/AGENTS.md` | Antigravity CLI globale regels (Antigravity-versie van `claude/CLAUDE.md`) | `~/.gemini/config/AGENTS.md` (symlink) |
| `antigravity/agents/*.md` | Antigravity custom agents (frontmatter + body = system prompt) | `~/.gemini/config/agents/` (per bestand) |
| `antigravity/configs/tdvg-settings.json` | Antigravity CLI permissies (deny-regels) | `~/.gemini/antigravity-cli/settings.json` (JSON-merge) |
| `antigravity/configs/tdvg-hooks.json` | Antigravity CLI: de `agentrun`-hooks | `~/.gemini/config/hooks.json` (JSON-merge) |
| `antigravity/configs/tdvg-mcp.json` | Antigravity MCP-servers (context7, deepwiki) | `~/.gemini/config/mcp_config.json` (JSON-merge) |
| `skills/using-subagents/scripts/agentrun.py` | Geheugenlimiet en wachtrij voor zware commando's, runmappen en sessieoverzicht (zie README, "Agent-runs") | via de skill |
| `scripts/link.py` | Het sync-script | — |

> Let op met versie-afhankelijke config-keys: OpenCode valideert streng en
> weigert te starten bij onbekende keys. Voorbeeld: `subagent_depth` bestaat
> pas sinds 1.18.2 — check `opencode debug config` na elke config-wijziging.

## Conventies

- **Skills**: elke skill is een map met een `SKILL.md` (YAML-frontmatter met
  `name` + `description`). Taal: Engels.
- **Agents**: markdown met YAML-frontmatter (`description`, `mode`,
  `temperature`, `color`, `permission`). De body is de system prompt in
  **XML-structuur** (zie skill `writing-prompts`), kort en delegerend aan een
  skill. Bestandsnaam = agent-naam. Taal: Engels. Claude-agents
  (`claude/agents/`) gebruiken andere frontmatter (`skills`, `model`, `effort`,
  `disallowedTools`), Antigravity-agents (`antigravity/agents/`) `name`,
  `tools`, `subagent`, `mainAgent` en `model` (`inherit`/`flash`/`pro`); zie
  de README. Agent-prompts bestaan per harness: houd ze inhoudelijk synchroon,
  net als `antigravity/AGENTS.md` met `claude/CLAUDE.md`.
- **`opencode/configs/` is gereserveerd**: deze submap wordt NOOIT 1-op-1 naar
  `~/.config/opencode/` gekopieerd; elk bestand heeft een vaste mapping in
  `CONFIG_FILE_MAP` in `scripts/link.py`. Nieuwe config-bestanden vereisen dus
  een regel in die map.
- **`claude/configs/` is gereserveerd**: deze submap wordt NOOIT gesymlinkt;
  elk bestand wordt JSON-merged naar het doel uit `MERGE_FILE_MAP` in
  `scripts/link.py`. Nieuwe config-bestanden vereisen dus een regel in die map.
- **`antigravity/configs/` is gereserveerd**: idem, met een eigen merge-map in
  `scripts/link.py` (eigen doelen; bestandsnamen overlappen met
  `claude/configs/`).
- **`agentrun.py` draait buiten Devbox en uv**, op de Python van de machine:
  alleen de standaardbibliotheek, geschikt voor Python 3.10 en hoger. Hooks en
  plugin mogen een sessie nooit laten falen. Test met `python3 -m unittest
  test_agentrun` in de scripts-map van de skill.
- **Agent-runs staan buiten de repo**: rapporten, logs en screenshots van
  agents horen in `~/.local/share/agent-runs/` (`.agents/runs` is een link
  daarheen en blijft buiten Git).
- **Persoonlijke laag is heilig**: `~/.config/opencode/opencode.jsonc` (en
  `plugins/`, `node_modules/`, `package*.json` aldaar) worden nooit door de
  sync aangeraakt. **Uitzondering (Claude Code):** `link.py` merget alleen de
  TDVG-keys uit `claude/configs/` additief in `~/.claude/settings.json` en
  `~/.claude.json` (backup, interactieve conflicten, omkeerbaar via `unlink`)
  en raakt verder niets in die bestanden aan. **Idem (Antigravity CLI):** de
  TDVG-keys uit `antigravity/configs/` in
  `~/.gemini/antigravity-cli/settings.json`, `~/.gemini/config/hooks.json` en
  `~/.gemini/config/mcp_config.json`.
- **Nooit secrets in de repo**: API-keys/tokens/MCP-credentials horen in de
  persoonlijke `opencode.jsonc`, nooit in `opencode/` of `skills/`.

## Werken met link.py

```bash
uv run scripts/link.py status   # status-tabellen (skills + OpenCode-, Claude- en Antigravity-items)
uv run scripts/link.py link     # interactief linken
uv run scripts/link.py unlink   # getrackte symlinks verwijderen
uv run scripts/link.py list     # harnesses, skills en items tonen
```

- Vereist Python ≥ 3.14 + [uv](https://docs.astral.sh/uv/).
- Non-interactive: `--skills=`, `--harnesses=`, `--opencode=`, `--claude=` en
  `--antigravity=` (CSV), `--skip-skills`, `--skip-opencode`, `--skip-claude`,
  `--skip-antigravity`.
- Zonder filters ruimt `unlink` alles op wat getrackt is; met filters alleen de
  categorieën waarvan de vlag is meegegeven.
- Item-keys zijn repo-relatieve paden, bv.
  `opencode/agents/code-reviewer.md` of `opencode/configs/tdvg-standards.json`.
- State staat in `scripts/.link-state.json` (v3, gitignored). Alleen getrackte
  symlinks worden ge-unlinkt; echte bestanden worden nooit verwijderd. Claude-
  en Antigravity-merges worden alleen teruggedraaid voor wat `link.py` zelf heeft toegevoegd
  of overschreven.
- Managed items (doel onder `/etc/`) vereisen root; zonder root skipt het
  script ze met een waarschuwing.

## Gedragsregels voor agents in deze repo

- Custom orchestrator blijft coordinator: alle implementaties/fixes gaan naar `implementer`, nooit naar uitgeschakelde `general`. Implementer bezit tests én broncode via Red–Green–Refactor, erft het model en start geen eigen subagents. Hij commit alleen eigen bestanden, en alleen als de gebruiker dat per run met het plan heeft goedgekeurd; nooit pushen.
- In Claude Code is het hoofdgesprek de coordinator (de orchestrator is daar nog niet geporteerd); dezelfde regels gelden: implementatie via `implementer`, reviews onafhankelijk en achteraf.
- In de Antigravity CLI is `orchestrator` een hoofdagent (te kiezen via `/agents`); zonder gekozen agent is het hoofdgesprek de coordinator. Implementatie gaat nooit naar de ingebouwde `self`, ad-hoc `define_subagent`-agents of `/swarm`/`/boost`/`/teamwork`, tenzij de gebruiker daar expliciet om vraagt.
- Iedere taak krijgt achteraf onafhankelijke review naar risico, in niveaus die de gebruiker met het plan goedkeurt: licht (één `code-reviewer` voor code en tests), standaard (`code-reviewer` en `tdd-expert` naast elkaar) of gevoelig (plus `security-reviewer`). Alle stoelen beoordelen tegelijk dezelfde bevroren versie. Voor zichtbare UI-wijzigingen kan de coordinator optioneel de puur visuele `ui-reviewer` inplannen (vereist screenshots of browser; vervangt geen andere review). `simple-code-checker` is optioneel per taak, maar elke gedelegeerde implementatie eindigt met één verplichte run over al het geschreven werk; de gebruiker beslist per bevinding, en zonder de agent is het BLOCKED. In een goedgekeurde run zonder toezicht worden alleen bevindingen met veel effect en aantoonbaar gelijk gedrag toegepast, in een aparte commit. Afhankelijke taken wachten op vereiste verdicts/opgeloste blockers. Nieuwe-test- en TDD-reviewuitzonderingen vereisen elk afzonderlijk vooraf expliciet akkoord en alternatieve checks.
- Gedelegeerde TDD-expert is advisory-only en wijzigt tests noch broncode; fixes gaan via coordinator naar implementer. Direct aangeroepen mag hij tests schrijven/verbeteren, nooit broncode. Geplande reviewstoelen worden niet dubbel genest gestart.
- De volledige testsuite draait één keer per versie, na integratie, door de coordinator (in OpenCode door `implementer`). Reviewers lezen het vastgelegde bewijs (`agentrun check`), draaien hooguit de ene test die een twijfel beslecht en beoordelen zelfstandig. Iedere agent levert zijn benoemde rapport met `status:`-veld in de runmap.
- Zware commando's lopen via `agentrun` (geheugenlimiet, één tegelijk per machine). Stress- en loadtests alleen met expliciet akkoord voor die test.
- Zonder toezicht: omkeerbare keuzes neemt de coordinator zelf en logt hij, onomkeerbare en productbepalende keuzes parkeert hij, en hij gaat door met onafhankelijk werk.
- Wijzig nooit iets aan de persoonlijke laag van de gebruiker buiten deze repo, behalve de gedocumenteerde Claude- en Antigravity-merge hierboven.
- Na het wijzigen van `scripts/link.py`: draai `uv run scripts/link.py status`
  en `uv run scripts/link.py list` ter verificatie.
- Na het wijzigen van agents/configs: valideer JSON en vermeld dat OpenCode
  herstart moet worden (config wordt alleen bij opstarten geladen). Voor Claude
  Code: vermeld dat een nieuwe sessie nodig is (CLAUDE.md, agents en settings
  worden bij sessiestart gelezen). Voor de Antigravity CLI: idem, en sluit
  lopende `agy`-sessies vóór een merge (de CLI herschrijft `settings.json`).
- Houd deze AGENTS.md en de README.md synchroon met structurele wijzigingen.
