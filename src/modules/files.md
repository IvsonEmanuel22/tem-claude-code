# Module: files (reading and editing)

- Locate before reading: Grep/Glob for the symbol, error text or filename; use `-n`, file-type filters and a narrow path. Often the match list already answers the question.
- Read the span you need (`offset`/`limit` around the match, plus imports or the enclosing function). Expand only if it is ambiguous or cut off.
- A capped or truncated search does not prove absence. Before saying "not used anywhere", run an uncapped count (`rg -c`, `grep -rc`) or widen the scope.
- Read a file in full before editing a non-trivial part of it, or when its structure matters. Edits must be grounded in what is actually there.
- Do not re-read a file you already have in context unless it changed (your edit, a command, the user) or the context was compacted since.
- Large data files (JSON, CSV, logs, lockfiles): never Read them whole. Query them (see `commands`) or read a slice.
- Generated or vendored paths (`node_modules`, `dist`, `build`, `.venv`, minified bundles, lockfiles): exclude them from searches unless the task is about them.
- Mechanical, repetitive edits across many files: write a short script and run it, then spot-check a sample and run the tests.
