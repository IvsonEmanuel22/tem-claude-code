# Module: commands (shell and tool output)

Bound the output at the source, but never hide the evidence you need.

- Ask for one screen when you need one fact: `git log -n 20 --oneline`, `git diff --stat` before a full diff, `ls`/`find -maxdepth 2`, `npm ls --depth=0`, `rg -l` or `rg -c` before `rg -n`.
- Quiet flags where they keep failures visible: `pytest -q`, `npm test --silent`, `--no-color`. Never suppress stderr on a command whose failure matters.
- Long or unpredictable output: save it to a file, then inspect the parts that matter:
  `cmd > out.log 2>&1; echo "exit=$?"; tail -n 40 out.log` or `grep -n -m 20 -i "error|fail" out.log`.
- Keep the real exit status. `cmd | tail` reports tail's status; use `set -o pipefail` or the `> file; echo exit=$?` pattern above.
- Structured data: query it instead of dumping it. `jq` is not installed here; use Python:
  `python -c "import json,sys; d=json.load(open(sys.argv[1])); print(d['key'])" file.json`
- Do not rerun a command to recover output you already have; reuse it or its saved file. Rerun only after something it depends on changed, or to confirm a fix.
- Independent commands go in one turn (parallel tool calls); dependent ones can be chained with `&&`.
- Windows/Git Bash: quote paths with spaces; prefer forward slashes; `python` is the interpreter name.
