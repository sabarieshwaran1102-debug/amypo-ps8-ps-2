# AMYPO Known Issues & Limitations (v2.0.0)

| ID | Area | Issue / Limitation | Severity | Status / Mitigation |
|---|---|---|---|---|
| 1 | PS8 Diversity | In mock mode, **Mathematics** (`21.57%`) and **Computer Science** (`38.27%`) still exceed the `<10%` near-duplicate rate target during 60-variation generation, even though both return **60/60 accepted variations**. | Medium | Explicitly excluded from Phase 2; `duplicate_threshold=0.85` unchanged. |
| 2 | Real-Model Throughput | Live Ollama (`qwen3:4b` + `nomic-embed-text:latest`) 2-variation 5-domain benchmark succeeded (`0` errors, `0` timeouts), but on CPU-only i3-1315U takes `~44–97 s` per 2 variations (`~22–25+ min` extrapolated for 60). | Medium | Use GPU acceleration for full 60-variation live benchmarks. |
| 3 | PS2 Formula-Constant Contradiction | **Resolved in Phase 3.** Role-aware numeric contradiction detection distinguishes formula constants (`100%`), identifiers (`log2`), ratios (`3:5`), examples, SI units, and rounding (`Chemistry` `0.4875 → 0.6875`, `CS` `0.125 → 0.20`, `0` false `"misleading"` verdicts). | Resolved | Regression-tested in `tests/test_phase3_improvements.py`. |
| 4 | PS2 Calibration | Reliability scores, `hallucination_probability` (alias for official PS2 v1.0 contract), and NLI entailment outputs are **uncalibrated heuristics**, not statistically calibrated probabilities of truth. | Inherent | Disclosed explicitly in API `score_calibration_note`, `limitations`, and UI callouts. |
| 5 | Sandboxed Code Execution | `apps/evaluator/code_sandbox.py` implements AST policy blocking + hardened Docker execution (`--network none`, read-only FS, non-root `65534:65534`, limits, timeout), **never** executing untrusted code on host. Live container execution cannot run on this host because Docker is absent (`status: "sandbox_unavailable"`). | Medium | Verify live container execution on a Docker-enabled host. |
| 6 | Rate Limiting & Scaling | Built-in rate limiter and background job cancel events are in-process (single worker). SQLite WAL handles moderate local concurrency, not multi-instance cloud scaling. | Low (local) / High (multi-node) | Move to PostgreSQL (`DATABASE_URL`) + Alembic + gateway rate limiting for multi-node deployments. |
| 7 | Auth Secret Persistence | When `SECRET_KEY` env var is unset, an ephemeral random secret is created per startup (invalidating issued tokens on restart). | Low (dev) / High (prod) | Documented in `.env.example`, `SECURITY.md`, and `DEPLOYMENT.md`. |
| 8 | Docker Validation | `Dockerfile`, `FRONTEND/Dockerfile`, `FRONTEND/nginx.conf`, `.dockerignore`, and `docker-compose.yml` are complete, but `docker compose up --build` could not run (`docker CLI not found on PATH`). | Medium | Run on a Docker-enabled host. |
| 9 | Historical DB Records | Legacy rows created before v2.0.0 may have `topic=NULL`, `verification_status='not_verified'`, or mixed-case legacy domain labels (`physics` vs `Physics`). | Low | Safe additive defaults applied; live `data/amigo.db` untouched. |
| 10 | Frontend Bundle / Vite Config | **Resolved in Phase 3.** `FRONTEND/vite.config.ts` migrated to `import.meta.dirname` + `with { type: 'json' }` (`0` Vite warnings; `261.70 kB` / `81.92 kB` gz entry chunk). | Resolved | Verified via `npm run build` (`538 ms`). |
| 11 | Qwen Thinking Residual | Even with `think: false`, `qwen3:4b` emitted brief reasoning text on an unprimed 1-word warm-up prompt (`"Hmm, the user just asked me..."`). | Low | Keep prompt constraints strict and preserve `_strip_think_blocks()`. |


## Phase 4 Status Update (2026-12-19)

- **Resolved in Phase 4:** Ownership/auth gaps on verification history/detail/reviews, `/reviews`, and `/repairs`; missing WAL-safe backup/restore CLI; missing `/health/live` & `/health/ready` component probes; missing secret-scrubbing structured event logger.
- **Still Open / Blocked (unchanged):**
  - Docker CLI/Desktop not installed on current host (`docker compose up --build`, `--profile ollama`, live coding-sandbox container execution).
  - CPU-only Intel i3-1315U host (live 60-variation Ollama `< 5 min` target requires GPU hardware).
  - Mathematics (`21.57%`) and Computer Science (`38.27%`) mock-mode duplicate rates (explicitly excluded from modification).
  - `pyproject.toml` version (`1.5.0`) vs FastAPI app version (`2.0.0`) — align during release tagging.
