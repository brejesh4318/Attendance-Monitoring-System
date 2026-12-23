# EMIS Nilgiris Assistant — Build + Learning Roadmap

## Context
Today the repo is a Playwright Page Object scaffold (`pages/login_page.py`, `pages/attendance_page.py`, `run.py`) that logs into EMIS and downloads one Excel file, the "General Attendance" report. The goal is a production-ready, hosted conversational assistant that answers any question about Nilgiris district education data that can be extracted from EMIS. It should double as a portfolio project.

Decisions made:
- **Two deployments:** a private instance with real data, login-protected, for officials; and a public demo running on synthetic data for the portfolio.
- **LLM:** a hosted API first (Claude). A self-hosted open model comes later as the inference-engineering showcase.
- **Budget:** ≤ $20/month plus free tiers. A GPU is used only for short benchmark runs on free Colab or Kaggle.
- **Level:** has built LLM apps before and wants production depth.

## Key architecture call
This data is **tabular**: attendance, enrolment, staff and schools. Answers must be exact numbers, so the core is **structured data + LLM tool calling (text-to-SQL over a curated semantic layer)**, not vector RAG over Excel dumps. RAG is added only for unstructured content such as circulars, GOs and the portal's help text.

```
EMIS portal ──Playwright extractors (scheduled)──> raw/ (xlsx, dated)
        └─> parse + validate (pandas/pydantic) ──> Postgres (facts + dims)
                                                     │  read-only views, RLS per block
User ─> Next.js chat UI ─> FastAPI (auth, streaming SSE) ─> Agent loop
                                                     ├─ tools: run_sql(view), get_school, compare_periods, chart
                                                     ├─ LLM: Claude API  |  self-hosted vLLM (benchmark path)
                                                     └─ traces + evals + cost logging
```

## How the pasted inference roadmap fits
It is useful, but it belongs in a **later phase** (Phase 6). Production does not need self-hosting at this scale; the value is the **benchmark report on your own workload**, which almost no portfolio has.
- **Serving (vLLM, continuous batching):** serve a 3–8B open model (e.g. Qwen/Llama instruct) on Colab and point the agent at it through an OpenAI-compatible endpoint.
- **Cost per token:** compare quantization (16/8/4-bit) on *your* eval set, i.e. SQL accuracy vs memory. Also turn on **prompt caching** in production for the long schema+system prompt, which gives real savings.
- **Latency:** add TTFT and tokens/sec to the app's own metrics, and stream responses in the UI.
- **Capstone = this project's Phase 6 report:** "Claude API vs self-hosted 4-bit model on 100 EMIS questions: accuracy, TTFT at 1/10/50 users, cost per 1,000 questions."

Skip the weeks that ask you to train or tune kernels (FlashAttention internals, speculative decoding papers). Read them only if time allows.

---

## Phase 0 — Foundations & guardrails (week 1)
- Get **written permission** from the district/department for automated extraction and for hosting the data. Also check the EMIS terms of use. Without it, the project cannot honestly be called production.
- Data privacy (India DPDP Act 2023): keep student-level PII out of the LLM. Store aggregates, or pseudonymise IDs. Names go to the LLM only when an authorised official asks.
- Restructure the repo into packages: `scraper/` (the existing `pages/` + `config/`), `etl/`, `api/`, `web/`, `evals/`, `infra/`. Add `pyproject.toml`, ruff, mypy, pre-commit, and GitHub Actions CI.
- **Learn:** 12-factor apps, Docker basics, Postgres fundamentals.

## Phase 1 — Data platform (weeks 2–4)
- Generalise `AttendancePage.select_general_attendance()` into a **report registry**: one config entry per EMIS report (menu path, dropdown option, filters, parser). Reuse the `download_excel()` pattern in `pages/attendance_page.py`.
- Inventory every report Nilgiris can export (attendance, enrolment, staff, infrastructure, schemes, assessments) and prioritise the top 5.
- Make the scraper production-grade: headless (`HEADLESS` already exists in `config/settings.py`), retries with backoff, session reuse through `storage_state`, screenshots on failure, structured logs, and an idempotent run per date.
- ETL: raw file → pandas → **pydantic/pandera validation** → upsert into Postgres. Use a star schema: `dim_school`, `dim_block`, `dim_date`, `fact_attendance`, etc. Track data freshness in an `etl_runs` table.
- Schedule a daily cron on the VPS. Fallback if EMIS blocks datacenter IPs: run the scraper on a home machine and push the files to the server.
- **Synthetic data generator** that has the same schema with fake schools and numbers. The public demo runs on it.
- **Learn:** data modelling (Kimball star schema), Alembic migrations, pytest for data.

## Phase 2 — LLM agent core (weeks 5–7)
- Build a **semantic layer**: curated read-only SQL views with documented columns and a glossary (e.g. "attendance % = present / enrolled", Tamil and English school names, block names).
- Agent with tool calling (Anthropic SDK, plain loop with no heavy framework):
  - `run_sql`: read-only DB role, views allowlisted, `statement_timeout`, and a row limit. SQL is parsed with sqlglot to reject anything that is not a SELECT.
  - Typed tools for common questions: `get_school_summary`, `compare_periods`, `top_n`, `make_chart`.
- Every answer cites the query used and the data date ("as of 2026-12-14").
- Handle "I don't know" and ambiguous questions with a clarifying question instead of guessing.
- Prompt caching on the system prompt and schema.
- **Learn:** the Anthropic tool-use and prompt-caching docs, and text-to-SQL failure modes (Spider/BIRD benchmarks for context).

## Phase 3 — Evals before UI (week 8)
- **Golden set of 100+ questions**, each with its answer computed by hand-written SQL. Answers are graded automatically: exact numeric match, plus LLM-as-judge for wording.
- Run it in CI on every prompt or model change, and track accuracy, latency and cost per question.
- Add red-team cases: prompt injection, attempts to see other blocks' data, PII requests.
- **This is the single biggest differentiator for an "AI engineer" portfolio.**

## Phase 4 — API + UI (weeks 9–11)
- FastAPI: `/chat` with SSE streaming, `/health`, `/feedback`. Use Pydantic models and rate limiting.
- Auth: email/OTP or Google login. Roles are `district`, `block` and `school`, enforced by **Postgres Row-Level Security** so the LLM physically cannot read other blocks' rows.
- Next.js chat UI: streaming tokens, rendered tables and charts, a "show SQL" toggle, suggested questions, a thumbs up/down that feeds into the eval set, and Tamil/English support.
- Separate login-free demo mode that connects to the synthetic DB.

## Phase 5 — Production & hosting (weeks 12–13), within $20/month
- **One VPS** (Hetzner CX22 / DigitalOcean basic, ~$5–7) running Docker Compose with Caddy (auto-HTTPS), FastAPI, Postgres, and the scraper cron. The Next.js frontend goes on the Vercel free tier.
- Two compose profiles: `prod` (real data, private) and `demo` (synthetic data, public). They use separate databases and separate API keys.
- Observability: Langfuse (free, self-host or cloud) for LLM traces, plus structured logs and uptime checks (UptimeRobot free). A spend cap and alert on the API key.
- Nightly `pg_dump` backups to free object storage (Cloudflare R2 free tier). Secrets live in `.env` on the server, never in git.
- CI/CD: GitHub Actions runs tests and evals, builds images, and deploys over SSH.

## Phase 6 — Inference engineering showcase (weeks 14–17)
This is the pasted roadmap, applied to this project.
- Weeks 14–15: vLLM on Colab/Kaggle with an open instruct model behind an OpenAI-compatible URL. Use a provider abstraction in the agent so one env var switches between Claude and the self-hosted model. Measure throughput at 1/10/50 concurrent users with llmperf.
- Week 16: 16 vs 8 vs 4-bit runs on **your golden eval set**, comparing SQL accuracy against memory and tokens/sec. Try Ollama locally on a laptop.
- Week 17: a TTFT before/after comparison (streaming, prompt caching, speculative decoding if supported). Write it all up as `BENCHMARKS.md`.

## Phase 7 — Portfolio packaging (week 18)
- README with an architecture diagram, demo GIF, live demo link, eval scores, benchmark table and a cost-per-1k-questions figure.
- A blog post: "Building a text-to-SQL assistant for a district education system: what broke and how evals fixed it."
- A 2-minute video walkthrough. Real officials as users (even 5) is the strongest line on a resume.

## Skills you will be able to claim (the "best AI engineer" checklist)
Data pipelines, agent/tool design, text-to-SQL safety, evals and LLM-as-judge, RAG (when it is the right tool), streaming APIs, auth/RLS, observability, cost control, Docker/CI/CD, and self-hosted inference with benchmarks. Beyond this project, keep up by reading the Anthropic and OpenAI cookbooks, Hamel Husain's eval posts and Chip Huyen's *AI Engineering*, and by shipping one small write-up a month.

## Critical files to start with (Phase 1)
- `pages/attendance_page.py`: generalise into a report registry.
- `run.py`: becomes a headless CLI: `python -m scraper run --report general_attendance --date ...`.
- `config/settings.py`: add DB URL, report list, storage paths.
- New: `etl/`, `db/migrations/`, `infra/docker-compose.yml`.

## Verification (per phase)
- Phase 1: the scraper runs headless twice for the same date without creating duplicates, and the `etl_runs` table shows freshness.
- Phase 2–3: `pytest evals/` reports ≥ 85% exact-answer accuracy on the golden set, and the red-team cases are all blocked.
- Phase 4: a block-level login cannot retrieve another block's numbers, even through an adversarial prompt (checked by an RLS test).
- Phase 5: the public demo URL loads over HTTPS, the private URL requires login, the backup restore is tested once, and an alert fires on a forced failure.
- Phase 6: `BENCHMARKS.md` contains real numbers that can be reproduced with a script.

## Suggested first step after approval
Phase 1 kickoff: restructure the repo and turn `AttendancePage` into a report registry plus an ETL into Postgres for General Attendance, end to end.
