<p align="center">
  <img src="assets/img/logo-dutch-white.svg" alt="TDVG Logo" width="300" />
</p>

<p align="center">
   Deze repository bevat de gedeelde skills voor de AI-gestuurde ontwikkeling binnen The Dutch Vision Group.
</p>

## Installatie

Het script `scripts/link.py` symlinkt de skills uit `skills/` naar de globale skills-mappen van de ondersteunde agent harnesses. Daarnaast synchroniseert het de OpenCode-, Claude Code- en Antigravity CLI-configuratie (zie de secties hieronder). Omdat het symlinks zijn, blijft deze repo het enige source of truth — een wijziging aan een skill is direct zichtbaar in elke gelinkte harness.

### Ondersteunde harnesses

| Harness                | Global path                              | Leest `~/.agents/skills/`? |
| ---------------------- | ---------------------------------------- | :-----------------------: |
| Universal (`.agents`)  | `~/.agents/skills/`                      | — (is zelf het pad)      |
| OpenCode               | `~/.config/opencode/skills/`             | ✅                        |
| Zed                    | `~/.agents/skills/`                      | ✅                        |
| Codex CLI              | `~/.agents/skills/`                      | ✅                        |
| GitHub Copilot (VS Code) | `~/.copilot/skills/`                   | ✅                        |
| Cursor                 | `~/.cursor/skills/`                      | ✅                        |
| Gemini CLI             | `~/.gemini/skills/`                      | ✅                        |
| Claude Code            | `~/.claude/skills/`                      | ❌                        |
| Windsurf (Cascade)     | `~/.codeium/windsurf/skills/`            | ❌                        |
| Google Antigravity     | `~/.gemini/config/skills/`               | CLI ≥ 1.5.16: ✅, App: ❌ |

Eén symlink naar `~/.agents/skills/` dekt zes harnesses plus de Antigravity CLI (sinds 1.5.16); Claude Code, Windsurf en de Antigravity App hebben een eigen symlink nodig. Claude Code leest niet `~/.agents/skills/`: neem daarom `claude` op in `--harnesses=` (bijv. `--harnesses=agents,claude`).

### Vereisten

- Python ≥ 3.14
- [uv](https://docs.astral.sh/uv/) (installeert automatisch dependencies bij de eerste run)

### Gebruik

**Status bekijken** — toont per (skill × harness) of er al een symlink staat:

```bash
uv run scripts/link.py status
```

**Interactief linken** — kies welke skills, OpenCode-items, Claude-items en Antigravity-items, en welke harnesses (alleen relevant voor skills). Het script detecteert aanwezige harnesses automatisch en pre-selecteert ze. Bestaande echte bestanden in de doelmap worden interactief afgehandeld (backup / overschrijven / skip):

```bash
uv run scripts/link.py link
```

**Non-interactive linken** — voor scripting of CI. Mislukt een symlink of merge, dan gaat `link` door met de rest en eindigt het met exitcode 1 (`failed=N` in de samenvatting); overgeslagen items tellen niet als fout:

```bash
uv run scripts/link.py link --skills=excel-spreadsheets,writing-skills --harnesses=agents,claude
uv run scripts/link.py link --skip-skills --opencode=opencode/agents/code-reviewer.md,opencode/configs/tdvg-standards.json
```

Met `--skip-skills`, `--skip-opencode`, `--skip-claude` of `--skip-antigravity` beperk je een run tot één categorie. `--claude=` en `--antigravity=` nemen Claude- en Antigravity-items op via hun item-key (zie de secties Claude Code- en Antigravity CLI-configuratie).

**Unlinken** — verwijdert eerder aangemaakte symlinks (geen echte bestanden) en draait eerder gemergede Claude- en Antigravity-configuratie terug. Zonder filters ruimt `unlink` alles op wat getrackt is; met filters raakt het alleen de categorieën waarvan je de vlag meegeeft (`--skills`/`--harnesses`, `--opencode`, `--claude`, `--antigravity`). Onbekende waarden geven een foutmelding en veranderen niets. Lukt het verwijderen van een item niet, dan blijft het getrackt, gaat `unlink` door met de rest en eindigt met exitcode 1 (`removed=N failed=M`):

```bash
uv run scripts/link.py unlink
uv run scripts/link.py unlink --skills=excel-spreadsheets --harnesses=agents
uv run scripts/link.py unlink --opencode=opencode/configs/tdvg-required.json
uv run scripts/link.py unlink --claude=claude/CLAUDE.md
uv run scripts/link.py unlink --antigravity=antigravity/AGENTS.md
```

**Overzicht van harnesses en skills in de repo:**

```bash
uv run scripts/link.py list
```

### Status tabel

| Symbool | Betekenis                               |
| ------- | --------------------------------------- |
| `✓`     | Symlink naar deze repo (correct)        |
| `·`     | Niets aanwezig                          |
| `↗`     | Symlink naar een andere locatie         |
| `✗`     | Broken symlink                          |
| `D`     | Echte map (wordt interactief afgehandeld) |
| `F`     | Echt bestand (wordt interactief afgehandeld) |
| `~`     | Gedeeltelijk gemerged of conflicterend (alleen merge-items van Claude en Antigravity) |
| `*`     | Trackt in `.link-state.json`           |

De aparte tabellen **Claude sync status** en **Antigravity sync status** tonen per item het type (`symlink` of `merge`).

### Wat doet het script?

1. Ontdekt alle skills in `skills/` (elke map met een `SKILL.md`), alle OpenCode-items in `opencode/`, alle Claude Code-items in `claude/` en alle Antigravity-items in `antigravity/` (zie hieronder).
2. Detecteert geïnstalleerde harnesses op basis van hun config-mappen.
3. Per geselecteerde skill × harness en per OpenCode-, Claude- en Antigravity-item: controleert de doel-locatie.
4. Bij een conflict (echte map/bestand, of een bestaande waarde die afwijkt bij een merge) vraagt het interactief om backup, overschrijven of skip — backups krijgen de suffix `.bak-<timestamp>`.
5. Maakt de symlink aan (of voert bij `claude/configs/` en `antigravity/configs/` een JSON-merge uit) en houdt dat bij in `scripts/.link-state.json`.
6. Items met een managed target (`/etc/opencode/`) vereisen root; zonder root worden ze netjes overgeslagen met een waarschuwing.

## Agent-runs: geheugenlimiet, runmap en overzicht

Meerdere agentsessies delen één machine, soms een hele nacht zonder toezicht. Het script `skills/using-subagents/scripts/agentrun.py` (alleen Python ≥ 3.10, geen dependencies) zorgt dat ze elkaar en de machine niet onderuit halen, en dat ze op één plek en in één vorm rapporteren.

```bash
alias agentrun='python3 ~/.agents/skills/using-subagents/scripts/agentrun.py'

agentrun machine                  # wat kan deze machine nu aan?
agentrun check -- npm test        # tests/lint/types: geheugenlimiet, wachtrij, hergebruikt een geslaagde run van dezelfde code
agentrun heavy -- npm run build   # builds, browsers en ander zwaar werk: zelfde limiet, draait altijd
agentrun new csv-export           # maakt een runmap buiten de repo
agentrun status                   # stand van de taken in de laatste run
agentrun ps                       # alle sessies op alle gesynchroniseerde machines, hun subagents en de wachtrij
```

- **Geheugenlimiet** — zware commando's krijgen samen hooguit 65% van het RAM en starten alleen met een limiet die 15% vrij laat. Wie eroverheen gaat, wordt zelf gestopt; de machine en andere sessies draaien door. Groeien andere programma's ondertussen, dan stopt het commando zodra de helft van die reserve op is. Er loopt één zwaar commando tegelijk per machine. Vereist Linux met systemd en cgroup v2; waar de limiet niet kan worden afgedwongen, weigert het script het commando. Aanpassen per machine in `~/.config/agent-runs/config.json`: `{ "heavy_percent": 65, "free_percent": 15 }`.
- **Containers vallen erbuiten** — Docker draait onder een eigen daemon. Geef services in Compose een `mem_limit`; `agentrun machine` telt de containers zonder limiet.
- **Runmap** — alles staat in `~/.local/share/agent-runs/`: per project de runs (plan, besluiten, rapporten, reviews, samenvatting) en het testbewijs, per machine de sessiestatus. In een project is `.agents/runs` een link daarheen, die buiten Git blijft. Het formaat staat in `skills/using-subagents/references/run-contract.md`.
- **Synchroniseren** — de map is conflictvrij opgezet: runs en sessies hebben de machinenaam in hun pad en elk bestand heeft één schrijver. Synchroniseer `~/.local/share/agent-runs/` bijvoorbeeld met Mutagen in `two-way-safe`. Locks staan er bewust buiten, in `~/.local/state/agent-runs/`. Laat de map op de tweede machine aanmaken met rechten `0700`. Zet geen secrets of persoonsgegevens in rapporten.
- **Automatisch** — hooks (Claude Code, Antigravity) en een plugin (OpenCode) geven elke agent de machineregels mee en houden de sessiestatus bij. Doel, verwachte eindtijd en benodigdheden vult de agent zelf in met `agentrun set`. Zonder doel toont `ps` de sessietitel of de eerste regel van je opdracht, met alles wat op een sleutel lijkt weggelaten.
- **Subagents en crashes** — `ps` toont per sessie de lopende subagents, met hoe lang ze bezig zijn en wanneer ze voor het laatst iets deden. In Antigravity ontbreekt hun naam. `crashed` betekent dat het programma van een bezige sessie weg is; dat is alleen te zien op de machine waar die sessie draaide.
- **Update per uur** — bij een run van langer dan ongeveer een uur zet de coordinator een timer en meldt hij elk uur in de chat hoeveel procent af is, hoeveel uur werk er nog is en wanneer hij klaar denkt te zijn, plus wat af is, wat loopt en wat wacht. Het percentage volgt uit de grootte die elke taak in het plan krijgt, de tijd uit het tempo van de run tot dan toe; het blijft een schatting. De timer gaat af zodra de coordinator niets te doen heeft, in Claude Code tot een half uur later. Is een update meer dan een half uur te laat, kijk dan met `agentrun ps` in een terminal.
- **Secrets in commando's** — het script verbergt wat het als sleutel of wachtwoord herkent in vastgelegde commando's en doelen. Dat is een vangnet: korte opties zoals `-p` en `-u` en ongewone namen glippen erdoor, en de uitvoer in de logs wordt niet opgeschoond.

## OpenCode-configuratie

Naast skills synchroniseert de repo ook OpenCode-specifieke configuratie. De map `opencode/` wordt **per bestand** gesymlinkt naar `~/.config/opencode/` — met één uitzondering: de gereserveerde submap `opencode/configs/` wordt niet 1-op-1 gekopieerd, maar heeft een vaste doel-mapping.

### Drie-lagen config-model

OpenCode laadt en merget meerdere config-bestanden (later wint bij conflicten; niet-conflicterende keys blijven behouden). De repo gebruikt dat voor een drie-lagen-model:

| Laag | Repo-bron | Symlink-doel | Rol |
| ---- | --------- | ------------ | --- |
| TDVG-standards | `opencode/configs/tdvg-standards.json` | `~/.config/opencode/config.json` | Gedeelde defaults. Persoonlijke config mag dit overriden. |
| Persoonlijk | — (niet in repo) | `~/.config/opencode/opencode.jsonc` | **Wordt nooit door de sync aangeraakt.** Persoonlijke overwrites, aanvullingen, MCP-servers en secrets. |
| TDVG-required | `opencode/configs/tdvg-required.json` | `/etc/opencode/opencode.jsonc` | Managed laag (hoogste precedentie, deep-merge per key): afgedwongen, niet te overriden. Vereist root om te linken. |

> ⚠️ **`subagent_depth` vereist OpenCode ≥ 1.18.2** — Deze key is geïntroduceerd in 1.18.2; oudere versies weigeren te starten met een onbekende key. Voeg `"subagent_depth": 3` toe aan `tdvg-standards.json` zodra je geminimumde versie ≥ 1.18.2 is. Tot die tijd werkt de handoff-fallback in de agents (zie hieronder).

> ⚠️ **Nooit secrets committen** — API-keys, tokens en MCP-credentials horen uitsluitend thuis in je persoonlijke `~/.config/opencode/opencode.jsonc`, nooit in `opencode/configs/` of ergens anders in deze repo.

### Afgedwongen agent-beleid

Naast `share: disabled` en de bash-permissions dwingt `tdvg-required.json` ook agent-beleid af (niet te overriden):

- De ingebouwde `plan` agent is volledig uitgeschakeld (`agent.plan.disable: true`) — Tab-cyclen tussen Build en Plan bevat Plan niet meer.
- De ingebouwde `general` is volledig uitgeschakeld (`agent.general.disable: true`); gedelegeerde implementaties/fixes gaan naar `implementer`.
- De verborgen systeem-agents `compaction`, `summary` en `title` draaien op `openrouter/z-ai/glm-5.3-flash` i.p.v. de provider-default (`anthropic/claude-haiku-4.5`); ook `small_model` is op dit model gepind als vangnet voor overige lichte taken.

Verifieer na elke wijziging aan deze laag de merge met `opencode debug config`.

### Agents

De map `opencode/agents/` bevat custom agents (markdown met YAML-frontmatter; de body is de system prompt):

| Agent | Rolskill (altijd eerst) | Rol |
| ----- | ---------------------- | --- |
| `orchestrator` | `using-subagents` | Primary coordinator: expliciet akkoord op het plan, alle uitvoering naar implementer, review naar risico. Neemt zonder toezicht omkeerbare besluiten zelf en parkeert de rest. Wijzigt zelf geen projectbestanden. |
| `implementer` | `test-driven-development` | Schrijft tests én broncode via Red–Green–Refactor, verifieert en levert één bewijsrapport. Geen eigen subagents, gebruikersvragen of pushes; commit alleen eigen bestanden als het plan dat toestaat. Model erft van de aanroeper. |
| `code-reviewer` | `code-review` | Advisory-only: leest checkbewijs, onderzoekt twijfel gericht en beoordeelt logica/design zelfstandig. Beoordeelt in het lichte reviewniveau ook de tests. Test-/securitysignalen gaan tijdens orchestration naar coordinator. |
| `security-reviewer` | `security-review` | Advisory-only security review (dataflow, 11 vulnerability classes, online onderzoek waar het oordeel ervan afhangt). Fixt nooit. Kwaliteitsissues → `code-reviewer`. |
| `tdd-expert` | `test-driven-development` | Onafhankelijke testreview achteraf, in de reviewniveaus standaard en gevoelig. Gedelegeerd review-only; direct aangeroepen mag hij tests schrijven/verbeteren, nooit productiecode. |
| `ui-reviewer` | `ui-ux-expertise` | Optionele, puur visuele review van gerenderde UI (screenshots of browser) tegen brief, mode en craft floor. Beoordeelt nooit code; zonder visueel bewijs BLOCKED. De coordinator beslist of hij wordt ingezet. |
| `simple-code-checker` | `writing-simple-code` | Advisory-only: onderzoekt of de wijzigingen simpeler kunnen met behoud van al het vereiste gedrag en alle garanties. Optioneel per taak, verplicht één keer aan het eind van elke gedelegeerde implementatie over al het geschreven werk. Bevindingen zijn adviezen; de gebruiker beslist. Wijzigt nooit code. |

Alle zeven gebruiken `temperature: 0.1`. Orchestrator is `primary`, implementer `subagent`, de vijf specialisten `all`. Engelse XML-prompts laden eerst hun rolskill, dan `writing-simple-code` (behalve de puur visuele `ui-reviewer`); dynamische eisen staan in delegation contracts.

**Per taak:** goedgekeurd plan → implementer (tests + broncode, Red–Green–Refactor) → onafhankelijke review naar risico → één fixronde bij dezelfde implementer → gerichte herbeoordeling → taken die erop wachten. Een taak start zodra zijn afhankelijkheden klaar zijn. Elke gedelegeerde implementatie eindigt met één verplichte `simple-code-checker`-run over al het geschreven werk; de gebruiker beslist welke bevindingen worden opgepakt. In een goedgekeurde run zonder toezicht worden alleen bevindingen met veel effect en aantoonbaar gelijk gedrag toegepast, in een aparte commit.

| Reviewniveau | Voor | Reviewers |
| --- | --- | --- |
| Licht | Klein en afgebakend, laag risico | `code-reviewer` voor code en tests |
| Standaard | Gewone features, refactors en fixes | `code-reviewer` en `tdd-expert`, tegelijk |
| Gevoelig | Auth, betalingen, persoonsgegevens, crypto/secrets, uploads/externe input, dependencies, security-relevante configuratie | Standaard plus `security-reviewer` |

Het niveau staat per taak in het plan. Alle reviewers beoordelen dezelfde bevroren versie en schrijven elk een eigen rapport.

Uitzonderingen op nieuwe tests, op testreview en een lager reviewniveau zijn **afzonderlijke vooraf expliciet goedgekeurde besluiten**, met reden en alternatieve checks. Geen nieuwe tests betekent niet automatisch geen testreview. Gedelegeerde TDD-review wijzigt geen tests; fixes gaan naar implementer.

Iedere agent schrijft zijn benoemde rapport in de runmap (zie [Agent-runs](#agent-runs-geheugenlimiet-runmap-en-overzicht)). De volledige testsuite draait één keer per versie, na integratie; reviewers lezen dat bewijs, draaien hooguit de ene test die een twijfel beslecht en beoordelen zelfstandig. Implementers mogen dependencies alleen binnen expliciet goedgekeurde scope/permissions aanpassen of installeren; reviewers installeren niets. Tests worden niet afgezwakt voor Green; echte correcties vereisen specificatiegebonden redenen en onafhankelijke review.

Na het linken van nieuwe/gewijzigde agent- of config-bestanden: **herstart OpenCode** — config wordt alleen bij opstarten geladen.

### Agent-runs plugin

`opencode/plugins/agent-runs.ts` geeft elke agent de machineregels mee en houdt de sessiestatus bij voor `agentrun ps`. Vereist OpenCode v2 en de gelinkte skill `using-subagents`; ontbreekt het script, dan doet de plugin niets.

```bash
uv run scripts/link.py link --skip-skills --opencode=opencode/plugins/agent-runs.ts
devbox run -- bun test opencode/plugins/agent-runs.test.ts
```

### Usage-tracking plugin

De plugin `opencode/plugins/usage-tracking/` legt real-time gebruik en kosten van elke OpenCode-sessie vast (modellen, tokens, kosten, tools, active time, subagents — recursief), als append-only event stream plus afgeleide sessie-aggregaten. Data landt standaard in `~/.local/share/opencode-usage/<hash>/` (per project een deterministische hash-submap met `events.jsonl`, `sessions/` en `overview.json`, buiten de werkrepo's); de hash is deterministisch per device+project en merge-safe over devices — er is geen register nodig. Er worden nooit berichtteksten, prompts of tool-output weggeschreven.

**Activeren** — de plugin laadt via auto-discovery met het platte entry-bestand `opencode/plugins/usage-tracking.ts` (OpenCode scant alleen bestanden direct in de plugins-map):

```bash
uv run scripts/link.py link --skip-skills --opencode=opencode/plugins/usage-tracking.ts,opencode/plugins/usage-tracking/,opencode/command/usage-status.md
```

…gevolgd door een **herstart van OpenCode** (plugins laden bij opstarten). Schrijfgezondheid en actuele sessietotallen zijn daarna in elke sessie op te vragen met het commando `/usage-status`.

**Verificatie** — statisch (offline):

```bash
devbox run -- scripts/smoke_usage_tracking.sh --check
```

Live smoke-test (provider-backed, draaien terwijl er geen andere OpenCode-sessies actief zijn):

```bash
devbox run -- scripts/smoke_usage_tracking.sh --run --model PROVIDER/MODEL
```

**Rollback** — `uv run scripts/link.py unlink` met dezelfde item-keys als hierboven, daarna OpenCode herstarten. Verzamelde data is afgeleid en disposabel; het event stream blijft bij als bron van herstel staan.

## Claude Code-configuratie

Naast OpenCode ondersteunt de repo ook Claude Code; beide blijven naast elkaar werken. De map `claude/` wordt gesynchroniseerd naar `~/.claude/` en `~/.claude.json`:

| Repo | Doel | Sync-mechanisme |
| ---- | ---- | --------------- |
| `claude/CLAUDE.md` | `~/.claude/CLAUDE.md` | Symlink. User-level instructies voor elk project: verplichte `writing-simple-code`, vragen bij twijfel, kostenregels, routekeuze (zelf / `implementer` / `using-subagents`), Devbox/Just-tooling, kwaliteit, conventional commits (scope `a > b`), veiligheid en secrets. |
| `claude/agents/*.md` (`implementer`, `code-reviewer`, `security-reviewer`, `tdd-expert`, `ui-reviewer`, `simple-code-checker`) | `~/.claude/agents/` | Symlink per bestand. |
| `claude/configs/tdvg-settings.json` | `~/.claude/settings.json` | **JSON-merge**, geen symlink. `permissions.allow`: lezen en schrijven in `~/.local/share/agent-runs/` en de onschuldige `agentrun`-commando's (niet `check` en `heavy`, die voeren elk commando uit). `permissions.ask`: `Bash(rm -rf *)`, `Bash(rm -fr *)`. `permissions.deny`: `Read(**/.env.keys)` en force-push (`--force*`, `-f`, `+refspec`, ook met `git -C`). `hooks`: machineregels en sessiestatus via `agentrun`. `env.CLAUDE_CODE_TOOL_MEMORY_LIMIT`: `8G`, een vangnet per sessie voor commando's die niet via `agentrun` lopen. |
| `claude/configs/tdvg-mcp.json` | `~/.claude.json` (`mcpServers`) | **JSON-merge**: context7 en deepwiki (http). Sluit eerst alle Claude Code-sessies en -apps: Claude herschrijft dit bestand zelf. |

### Merge-regels

Objecten worden deep-merged, arrays worden samengevoegd (unie) en ontbrekende keys worden toegevoegd. Wijkt een bestaande waarde af, dan vraagt `link.py` interactief: behouden, overschrijven of overslaan. Kies bij een conflict **behouden** om je eigen waarde te houden; andere persoonlijke keys blijven onaangeroerd.

Vóór elke schrijfactie komt er een backup `.bak-<timestamp>`. Het schrijven is atomisch en de bestandsmodus blijft behouden; een nieuw doelbestand krijgt 0600. `scripts/.link-state.json` (v3) registreert precies wat is toegevoegd of overschreven. `unlink` herstelt alleen dat: overschreven waarden worden teruggezet, en waarden die je sindsdien zelf hebt gewijzigd blijven staan.

### Gebruik

```bash
uv run scripts/link.py link --skip-skills --skip-opencode --claude=claude/CLAUDE.md,claude/agents/implementer.md
uv run scripts/link.py link --skip-skills --skip-opencode --claude=claude/configs/tdvg-settings.json
uv run scripts/link.py unlink --claude=claude/CLAUDE.md
uv run scripts/link.py list
```

`--claude=` accepteert repo-relatieve item-keys (CSV); `--skip-claude` slaat de hele categorie over. `status` toont een tabel **Claude sync status** met per item het type (`symlink` of `merge`); het symbool `~` betekent gedeeltelijk gemerged of conflicterend.

### Skills

Claude Code leest alleen `~/.claude/skills/`. Link skills daarom met `--harnesses=agents,claude` (`agents` vult `~/.agents/skills/`, `claude` vult `~/.claude/skills/`). De TDVG-skills `code-review` en `security-review` overschrijven de ingebouwde `/code-review` en `/security-review` van Claude Code; dat is voorlopig geaccepteerd.

### Subagents ten opzichte van OpenCode

- Claude kent geen `temperature`, `mode` of permissions per pad. De rolskill en `writing-simple-code` worden vooraf geladen via het `skills:`-frontmatterveld (`ui-reviewer`: alleen `ui-ux-expertise`; `simple-code-checker`: alleen `writing-simple-code`); references leest een agent pas als een fase erom vraagt, in alle drie de harnesses.
- `code-reviewer`, `security-reviewer` en `simple-code-checker` gebruiken `model: opus`, `tdd-expert` en `ui-reviewer` `model: sonnet`; alle reviewers `effort: high`. Modellen zijn aliassen en schuiven mee met nieuwe versies. De implementer gebruikt `model: inherit`; implementer en `simple-code-checker` hebben `disallowedTools: Agent` (geen eigen subagents).
- Er is geen write-guard-hook: dat reviewers alleen hun rapport schrijven is een promptregel, net als bij shell-writes.
- Er zijn geen primary agents. De orchestrator is nog niet geporteerd (vervolg: output style); het hoofdgesprek fungeert als coordinator.

> ⚠️ **Herstart na linken** — Claude Code leest `CLAUDE.md`, agents en settings alleen bij sessiestart. Start na het linken een nieuwe sessie. Skills worden wel direct opgepakt.

## Antigravity CLI-configuratie

Naast OpenCode en Claude Code ondersteunt de repo de Antigravity CLI (`agy`); alle drie blijven naast elkaar werken. De map `antigravity/` wordt gesynchroniseerd naar `~/.gemini/config/` en `~/.gemini/antigravity-cli/settings.json`:

| Repo | Doel | Sync-mechanisme |
| ---- | ---- | --------------- |
| `antigravity/AGENTS.md` | `~/.gemini/config/AGENTS.md` | Symlink. Globale regels, altijd actief: dezelfde inhoud als `claude/CLAUDE.md`, maar met Antigravity-toolnamen (`ask_question`, `invoke_subagent`, skills activeren). **Houd beide bestanden synchroon.** |
| `antigravity/agents/*.md` (`orchestrator`, `implementer`, `code-reviewer`, `security-reviewer`, `tdd-expert`, `ui-reviewer`, `simple-code-checker`) | `~/.gemini/config/agents/` | Symlink per bestand. |
| `antigravity/configs/tdvg-settings.json` | `~/.gemini/antigravity-cli/settings.json` | **JSON-merge**, geen symlink: de CLI herschrijft dit bestand zelf. `permissions.deny`: `read_file(.env.keys)`, shell-commando's met `.env.keys` als 2e t/m 5e woord, en force-push (`git push` met `--force*` of een `-f`-vlag als 3e t/m 6e woord, ook gecombineerd zoals `-fu`). |
| `antigravity/configs/tdvg-hooks.json` | `~/.gemini/config/hooks.json` | **JSON-merge**: machineregels en sessiestatus via `agentrun`. Live getest met `agy` 1.6.4; geen enkele hook noemt de naam van een subagent, dus `ps` toont alleen een kort id. |
| `antigravity/configs/tdvg-mcp.json` | `~/.gemini/config/mcp_config.json` | **JSON-merge**: context7 en deepwiki (Streamable HTTP via `url`). Een leeg bestand telt als leeg object. |

De merge-regels, backups en het terugdraaien zijn gelijk aan die van Claude Code (zie [Merge-regels](#merge-regels)). Persoonlijke keuzes zoals `agentMode`, `toolPermission`, de sandbox en het model blijven buiten de TDVG-laag.

> ⚠️ **Sluit eerst alle `agy`-sessies** — de CLI normaliseert `settings.json` bij elke start en schrijft het bestand opnieuw weg bij elke instellingswijziging. Een sessie die al draaide kan de gemergede regels anders overschrijven.

### Gebruik

```bash
uv run scripts/link.py link --skip-skills --skip-opencode --skip-claude --antigravity=antigravity/AGENTS.md,antigravity/agents/implementer.md
uv run scripts/link.py link --skip-skills --skip-opencode --skip-claude --antigravity=antigravity/configs/tdvg-settings.json,antigravity/configs/tdvg-mcp.json
uv run scripts/link.py link --skills=writing-simple-code --harnesses=antigravity --skip-opencode --skip-claude --skip-antigravity
uv run scripts/link.py unlink --antigravity=antigravity/AGENTS.md
```

`--antigravity=` accepteert repo-relatieve item-keys (CSV); `--skip-antigravity` slaat de hele categorie over. De CLI leest sinds 1.5.16 ook `~/.agents/skills/`, dus `--harnesses=agents` is genoeg; `--harnesses=antigravity` (naar `~/.gemini/config/skills/`) is nodig voor de Antigravity App en wint bij een naamconflict. Controleer na het linken met `agy agents` (of `/agents` in de TUI) welke agents geladen zijn.

### Agents ten opzichte van OpenCode en Claude Code

- **Rollen zoals in OpenCode**: `orchestrator` is alleen hoofdagent (`mainAgent: true`, kies hem via `/agents` of `agy --agent orchestrator`), `implementer` is alleen subagent en de vijf specialisten zijn beide. Zonder gekozen agent is het hoofdgesprek de coordinator, net als in Claude Code.
- **Modellen**: Antigravity kent per agent alleen `inherit`, `flash` of `pro` en geen `effort` of `temperature`. `code-reviewer`, `security-reviewer` en `simple-code-checker` draaien op `pro`, `tdd-expert` en `ui-reviewer` op `flash`, `implementer` en `orchestrator` op `inherit`.
- **Tools**: elke agent heeft een expliciete `tools`-lijst (zonder lijst krijgt een agent alleen een kleine read-only set). Een onbekende toolnaam laat de agent niet starten (`call_mcp_tool` bijvoorbeeld staat niet in het register, ondanks de hooks-docs). MCP-servers uit `mcp_config.json` krijgt elke agent los van de `tools`-lijst (live getest: de `implementer` ziet context7 en deepwiki). `implementer` mist `invoke_subagent` en `ask_question`, `simple-code-checker` mist `invoke_subagent`; de specialisten gebruiken `ask_question` alleen bij direct werk.
- **Skills**: het `skills`-frontmatterveld laadt geen inhoud vooraf (getest met `agy` 1.5.27). Agents activeren daarom als eerste actie hun rolskill en `writing-simple-code` (ze lezen de `SKILL.md`).
- **Schrijfrechten**: Antigravity kent geen padrechten per agent en hooks weten niet welke agent een tool aanroept. Dat reviewers en de orchestrator alleen in de runmap schrijven, is een promptregel. Voor runs zonder toezicht heb je een persoonlijke allow-regel met absoluut pad nodig: `write_file(/home/<jij>/.local/share/agent-runs)`.
- **Permissieregels matchen per woord**: op POSIX-shells knipt agy een `command(regex:...)`-regel op spaties en matcht elk deel als volledige regex tegen het overeenkomstige woord van het commando (als prefix). Een groep met een spatie erin maakt de regel ongeldig, en `.*` dekt precies één woord. Daarom staat er per woordpositie een regel (live getest met `agy` 1.5.28). Gekoppelde commando's (`&&`, `;`) splitst agy zelf.
- **Grenzen**: de deny-regels vangen direct en per ongeluk gebruik, geen kwaadwillende omwegen (`cat .env.k*`, variabelen, meerregelige argumenten, een vlag voorbij het 6e woord, `git -C dir push -f`, `/usr/bin/git push -f`, `bash -c 'git push -f'`, `xargs`/`command git push -f`, `+refspec`, `--mirror`). De Claude Code-regels hebben vergelijkbare gaten. `read_file`-regels kennen geen globs: `read_file(.env.keys)` dekt alleen de root van de workspace. Gebruik agy ≥ 1.5.22: in oudere versies brak deze relatieve regel de terminal-sandbox.
- `commandExecutionPolicy` is niet gezet: agents gebruiken de standaard (`sandbox`) en erven de sandbox-instellingen van de sessie.

> ⚠️ **Nieuwe sessie na linken** — start na het linken een nieuwe `agy`-sessie zodat regels, agents, permissies en MCP-servers opnieuw geladen worden. Skills herlaad je in een lopende sessie met `/skills reload`.

De usage-tracking plugin is alleen voor OpenCode.
