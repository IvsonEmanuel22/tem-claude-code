# Module: docs (persistent notes in Markdown)

Keep durable state in files so it survives compaction and new sessions. The notes live in `docs/tem/` inside the project (create the folder when first needed; tell the user once). A project can choose another folder with `docs_dir` in `.claude/tem.json`.

## PROGRESS.md: current state (overwrite sections; keep it under ~60 lines)
```
# Progress: <task>
Updated: <YYYY-MM-DD HH:MM>
## Goal
## State           (what works now, what is in progress)
## Files changed   (path: one-line why)
## Tests           (command: PASS/FAIL, date)
## Next steps      (ordered, concrete)
## Open problems   (exact error text when unresolved)
```

## DECISIONS.md: append-only log
```
## D-001 <short title>
Date: <YYYY-MM-DD> | Why: <reason> | Alternatives rejected: <...>
```
Number sequentially. Never rewrite an old entry; supersede it with a new one that says "replaces D-00N".

## When to write
- At milestones, not every turn: a decision made, a phase finished, tests turning green or red, before a likely compaction, before ending the session.
- Write the conclusion, not the derivation. Link instead of copying.
- Refer to recorded decisions by ID instead of restating them.
- Use templates/PROGRESS.md and templates/DECISIONS.md (in this skill) as starting points.
- Do not create these files for short tasks (T0/T1); they are for long or multi-session work.
