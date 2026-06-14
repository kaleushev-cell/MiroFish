# MiroFish — local pilot runbook (Ollama + Zep)

How to run a market-simulation pilot on this machine with a local Ollama LLM, plus the gotchas
found while validating the pipeline end-to-end.

## Bottom line
- Works end-to-end. On **local CPU (no GPU)** one pilot ≈ **~2 days wall-clock** and 7B quality is "rough draft".
- For usable speed/quality switch `.env` to a **cheap cloud LLM** (Qwen/DeepSeek, ~$2–60, ~1–2h). One line, no other change.

## Prereqs
- Ollama (`ollama pull qwen2.5:7b`), Python 3.11–3.12, `uv`, Node 18+.
- **Zep Cloud** API key (agent memory) — https://app.getzep.com/ (free tier ok).
- `.env` (do NOT commit): `LLM_API_KEY=ollama`, `LLM_BASE_URL=http://localhost:11434/v1`,
  `LLM_MODEL_NAME=qwen2.5:7b`, `MODEL_TIMEOUT=1200`, `ZEP_API_KEY=<key>`.
- Ollama context must fit the seed: `setx OLLAMA_CONTEXT_LENGTH 8192` (default 4096 truncates a 30 KB seed → degenerate ontology). Restart `ollama serve` after changing.

## Start servers
`npm run dev` (frontend :3000, backend :5001). If the backend keeps dying between sessions,
run it detached: `Start-Process powershell -Args '-NoProfile','-Command','cd backend; $env:MODEL_TIMEOUT="1200"; uv run python run.py *> backend-detached.log' -WindowStyle Hidden`.

## Pipeline (all via :5001 API; each step is a slow LLM job on CPU)
1. **Seed**: write `seeds/<project>-seed.md` — market context + NAMED actors (role/goals/pains) + relationships + the simulation question. English, short sentences, repeat full names. (See `seeds/smoke-test.md` for a minimal template.)
2. **Ontology**: `POST /api/graph/ontology/generate` (multipart: files, project_name, simulation_requirement, additional_context). Verify it returns rich entity_types/edge_types — if only Person/Organization with 0 edges, the context window truncated the seed (raise OLLAMA_CONTEXT_LENGTH / MODEL_TIMEOUT and regenerate). → `project_id`.
3. **Graph**: `POST /api/graph/build {project_id}` → poll `/api/graph/task/<id>` to `completed`. Builds the Zep graph (node/edge counts in result).
4. **Simulation**: `POST /api/simulation/create {project_id, enable_twitter:false, enable_reddit:true}` → `simulation_id`.
5. **Prepare**: `POST /api/simulation/prepare {simulation_id, parallel_profile_count:3}` → poll `/api/simulation/prepare/status`. Generates **one agent profile per graph entity** (resumable; partial profiles persist in `reddit_profiles.json`).
6. **PATCH config** before starting (see gotchas) — `uploads/simulations/<sim>/simulation_config.json`:
   - normalize `agent_configs[].active_hours` to int hour lists,
   - cap `time_config.agents_per_hour_max` (e.g. 8) so each round is tractable.
   (Patch script lives in chat history / journal; `backend/scripts/inspect_db.py` dumps sim DB content.)
7. **Run**: `POST /api/simulation/start {simulation_id, platform:"reddit", max_rounds:24}` → poll `/api/simulation/<id>/run-status`. Round N ≈ hour N; activity only in active hours (~8–22).
8. **Report**: `POST /api/report/generate {simulation_id[, force_regenerate:true]}` → poll `/api/report/generate/status` → `GET /api/report/<report_id>/download`.

## Gotchas (all hit during the pilot)
- **active_hours as strings**: small models (esp. llama3.1) emit `"08:00-17:00"` instead of `[8..16]` → simulation runs with 0 actions. Parse ranges→int list in the config before `/start`. (qwen2.5 mostly emits ints.)
- **OpenAI timeout**: `LLMClient` defaulted to 600s with no override → ontology timed out on big seeds. Patched to honor `MODEL_TIMEOUT` (see `backend/app/utils/llm_client.py`). camel models already read `MODEL_TIMEOUT` (default 180).
- **agents_per_hour_max** can be auto-set to 50 → hundreds of LLM calls/round. Cap it.
- **DB lock**: a zombie runner process holds `reddit_simulation.db` → next start fails `WinError 32`. Kill the old PID and delete the db before re-running.
- **Machine sleep** suspends the run for hours. Disable on AC during long runs: `powercfg /change standby-timeout-ac 0` (restore after).
- **Report language**: ReportAgent prompts are Chinese → report comes out in Chinese even with an English seed. Translate, or change the report prompts.
- **Agent count = entity count**: a 30 KB seed → ~70 entities → ~70 profiles → multi-hour prepare on CPU. Smaller seed = fewer agents = faster.

## Validation artifact
`seeds/smoke-test.md` (a toy coffee-market seed) + `seeds/smoke-report.md` (its generated report) —
a fast end-to-end check that the whole pipeline works before committing to a large seed.
