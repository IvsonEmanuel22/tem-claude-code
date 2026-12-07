# Module: delegation (subagents)

Delegate to keep bulk reading out of the main context, not to offload thinking. Subagent tokens count toward the same usage limit.

## Delegate when
- 3+ unfamiliar files (or a whole directory) must be read to answer one question.
- A survey or audit: "what is in this repo", "where is X used", "anything wrong in this module".
- Several independent lookups: launch them in one message so they run in parallel.

## Do not delegate when
- You already know the file and line, or the job is 1-2 small files: read directly.
- You are about to edit the code: read it yourself, since a summary is too lossy to edit from.
- The answer is already in your context.

## Pick the agent and model
- Read-only locating -> `Explore`. Reading and judging (summaries, audits) -> `general-purpose`.
- Subagents run on the session's model unless you pass `model`. Pass it explicitly:
  `haiku` for mechanical search/listing; `sonnet` for reading with light judgment. Keep the session model only when a missed detail would send the next decision the wrong way.

## Brief it (the subagent starts with no context)
```
Goal: <what you are trying to achieve>
Context: <1-2 sentences; what is already ruled out>
Scope: <dirs, files, symbols>
Discipline: search before reading; read line ranges; do not paste file contents back.
Report: <format>, under <N> words / <N> entries; file:line references.
```
- State the goal, not the answer you expect; a subagent handed a hypothesis tends to confirm it.
- Always cap the report length.

## After it returns
- Use its findings; do not restate them unless the user asked.
- Missing detail: continue the same agent (SendMessage) instead of starting a new one, when it is resumable.
- Verify anything you will act on that is critical (one targeted Read or Grep), especially before edits or claims of absence.
