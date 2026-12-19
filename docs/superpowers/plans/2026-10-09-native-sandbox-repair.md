# Native sandbox repair implementation plan

**Goal:** Enable verified Python and Coding Agent execution with task-level network permissions.

**Architecture:** Keep Codex App Server as the executor, use verified MXC on Windows, persist network grants in run input, and gate offline/online execution independently. Changes stay in the current workspace so the running local app can be reviewed. The user approved the design in the preceding discussion and requested implementation.

**Tech stack:** Existing Python/FastAPI/SQLite, Codex 0.162 App Server, React/TypeScript.

## Files and sequence

- [x] Reproduce native failure and verify MXC plus its required Windows environment variables using the existing sentinel probe.
- [x] Add failing tests in `backend/tests/test_sandbox_network.py` for retained platform variables, secret exclusion, per-run network grants, approval boundaries, and independent profile readiness.
- [x] Update `backend/src/config.py`, `runtime/codex.py`, `runtime/sandbox.py`, `runtime/queue.py`, and `runtime/handlers.py`. Preserve runtime cancellation, source acceptance and existing model gateway boundaries.
- [x] Add strict network flags to `learning/router.py` and `work/router.py`; verify saved flags via actual ASGI APIs.
- [x] Update `web/src/api.ts`, `ui.tsx`, `App.tsx`, `Learning.tsx`, `Work.tsx`, and `Settings.tsx` to expose task networking and independent readiness. Browser tests must check submitted grants and disabled unavailable profiles.
- [x] Run backend tests/Ruff and browser checks/typecheck/build. Commands: backend `.venv/Scripts/python.exe -m pytest tests -q`; `.venv/Scripts/python.exe -m ruff check src tests migrations`; web `npm run test:e2e`; `npm run typecheck`; `npm run build`. After admin-API review, final results: 99 backend tests, 13 browser tests, Ruff, TypeScript and production build passed. Vite denies private trace and control-file paths.
- [x] Restart the owned local API/Worker; run `/api/v1/runtime/probe` and real offline/online exercises, cancellation, and a temporary coding task. Record native evidence separately from simulated tests. Real coding reached review, passed three tests, preserved original source until acceptance, and applied the reviewed diff.
- [x] Update `docs/VERIFICATION.md`, `ARCHITECTURE.md`, `API_CONTRACT.md`, `.env.example`, and README, check the Git diff, and leave the local app available for review.
