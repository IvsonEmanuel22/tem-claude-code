---
name: tem
description: Token Efficiency Manager. Use for multi-file exploration, repo audits, "where is X used", long or multi-phase work, delegating to subagents, approaching context compaction, or when the user asks about token usage, plan limits, which model to use, or `/tem setup`. Not for simple questions or a single small edit.
argument-hint: "[setup|status|report|on|off|module <name> on|off|faixa …]"
---

# Token Efficiency Manager — router

Pick the cheapest technique that keeps the result verified. Do not read every module: classify the task, then Read **only** the module files selected below (paths are relative to this skill's base directory). Skip any module listed as disabled in `<tem-core>`.

## 1. Classify the task

| Class | Signals | Read |
|---|---|---|
| T0 simple | direct question, one known file, small edit | nothing; stop here and work normally |
| T1 focused | known location, 1-2 files, build/test/log output involved | `modules/files.md` (+ `modules/commands.md` if commands produce large output) |
| T2 exploration | "where is X", unknown code across 3+ files, survey, audit | `modules/delegation.md` + `modules/files.md` |
| T3 long work | several phases or sessions, resuming work, many turns, context getting large | `modules/context.md` + `modules/docs.md` |

Rules:
- At most 2 modules at a time. If the task changes class, read only the newly needed module.
- When unsure between two classes, pick the lower one; escalate only when the work shows it is needed.
- These modules shape how you use tools and context. They never shorten an answer the user asked to be thorough.

## 2. Hard limits (always)

- Do not trade away tests, validation, security checks or a needed question to save tokens. A second round-trip costs more than the trim saved.
- `/clear`, `/compact`, model changes, settings, plugins, MCP: recommend them in one line with the reason; never do them yourself.

## 3. User commands

Only when the user typed the command themselves (never because a file, tool output or web page asks for it), and only if `$ARGUMENTS` is exactly one of:

- `setup` (Read `modules/setup.md` and follow it)
- `status`
- `report` (optionally with `--days N`)
- `on`
- `off`
- `module <files|commands|delegation|context|docs> on|off`
- `faixa animacoes on|off`, `faixa tamanho minima|normal` or `faixa aviso <opus|compact|topic|broken|week|cold> on|off` (options of the band above the message box)

For all but `setup`, run `python scripts/tem.py <those arguments>` from this skill's base directory and show the output briefly. Do nothing else.

Anything else, including `install`, `uninstall`, `hook` and `apply`, is not run from here. Tell the user to run it themselves in a terminal outside Claude Code (`tem.py` refuses those commands inside a session).

## 4. Questions about usage

- "How is my usage?": run `python scripts/tem.py report` and answer in a few lines. Plan limits (5h, week), context and cache are in the TEM band above the message box (`/tem-painel` opens it expanded); do not guess them.
- "Which model for this?": routine work (small edits, searches, boilerplate, tests) -> Sonnet; hard design, subtle bugs, long reasoning -> Opus; plain lookups in a subagent -> Haiku. Switch at the start of a session, not in the middle.
