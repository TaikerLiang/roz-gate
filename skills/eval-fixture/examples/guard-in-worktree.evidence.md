# Evidence: guard-in-worktree (private companion — public here only because the source is)

| draft item | reference |
|---|---|
| task input, H1 | TaikerLiang/roz-gate release v1.22.0 (worktrees for every command; scheduled patrol during a mid-edit) |
| D1, D2 | `hooks/guard_acceptance.py` before v2.18.0 — the branch read from the hook's cwd |
| D3, G2 | `hooks/tests/hooktest.py` before v2.18.0 |
| G1 | issue #277 (opened 2026-11-12, from an external analysis) |
| human_corrections | issue #277, Scope comment: "Confirmed, not assumed" (2026-11-14) |
| known_rework, accepted_outcome, A1 | PR #312, release v2.18.0: "never denied from 1.22.0 on" |
| G3, A2 | no reference — not recorded |
