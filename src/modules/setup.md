# Module: setup (`/tem setup`)

Goal: make every future session cheaper, one change at a time, with the user's yes.

1. Run `python scripts/tem.py audit` (read-only).
2. Show only the items worth changing, one line each, as `X -> Y, because ...`:
   - Default model: Sonnet for routine work; Opus only when asked for, since it uses the plan limit faster.
   - Subagent model: Sonnet (or Haiku for plain searches) instead of inheriting Opus.
   - MCP servers with 0 calls in 14 days: their tools weigh on the base of every session.
   - CLAUDE.md above ~2k tokens: move rarely needed text elsewhere.
   - Auto compact: keep the default; compacting at a low limit costs more.
3. Say nothing about items that are already fine. No percentages or savings figures.
4. You do not apply anything. For each item the user wants, give the command to run in a terminal OUTSIDE Claude Code:
   - `python <skill dir>/scripts/tem.py apply model sonnet`
   - `python <skill dir>/scripts/tem.py apply subagent-model sonnet`
   It shows the change, backs up settings.json and asks before writing. For the other items, give the manual step.
5. A change of model or MCP takes effect in the next session; do not switch in the middle of this one.
