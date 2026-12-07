# Module: context (long sessions and compaction)

Context is an attention budget: every token in it is re-sent on every later turn, and recall degrades as it fills.

- Retrieve just in time. Pull a file, log or doc when the current step needs it, not "in case".
- Once a large result has served its purpose, carry forward its conclusion (file:line, decision, number), not the raw output.
- Isolate wide exploration in a subagent (see `delegation`) so only the digest enters this context.
- Before a likely compaction (long session, big outputs), make sure the load-bearing facts are on disk via the `docs` module: decisions, files changed, test status, next steps. Compaction is lossy; files are not.
- After a compaction, re-read only what the next step needs; the progress notes point to the rest.
- Recommend, never run:
  - If the user asks for `/compact` or `/clear` and the `docs` module is in use, update PROGRESS.md first when there is time. Preservation across compaction is handled by the PreCompact hook.
  - A `[TEM] context ~Nk` line means a threshold was crossed: end that answer with one line that picks a single command and says why, with the command in backticks (the indicator offers it for copy): `/clear` (task done or topic changed) or `/compact <focus>` (task continues; name what to keep and what to drop). Never offer both; not in the middle of an edit. It applies only to the answer whose prompt carries it: an older `[TEM]` line in the history or in a summary is spent, so recommend nothing again until a new one arrives. Without that line, do not guess the context size.
  - `/clear` when the user switches to an unrelated task (after the notes are saved).
  - Say it in one line with the reason, at most once per situation.
- Avoid switching model or effort mid-task. Each switch rebuilds the prompt cache. A single deliberate switch between phases is fine; recommend it, the user decides.
