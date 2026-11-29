---
quick_id: 261129-sft
date: 2026-11-29
status: complete
---

# Quick 261129-sft: SEED-019 fleet telemetry steps

SEED-019 now records, from a read-only code analysis of origin/main on 2026-11-29, that
fleet telemetry capture is ready but retention, fleet read-out, per-type references and
disclosure are not, plus three ordered steps: (1) `device_health` retention and
`devices remove`/re-activate behaviour, (2) fleet read-out and token scope, with the
Caddy-tailer attribution question, (3) a reference per hardware type, then documentation
in `COMPLIANCE.md` and the companion.

Not verified: the Caddy-tailer attribution question (needs the Caddy configuration);
growth figures are estimates, not measurements. Sequencing against Phase 66 and Phase 67
is left to the owner; the seed stays at v1.3.

Files: `.planning/seeds/SEED-019-battery-discharge-and-curve-validation.md`, root
`.planning/STATE.md`. Docs only.
