# GrowthBrain

Full-stack marketing automation + executive research assistant built with FastAPI,
LangGraph, SQLAlchemy (async SQLite/Postgres), React + Vite + Tailwind.

> **No authentication.** Real persistence, SSE live progress, dynamic replanning, and a
> non-bypassable human approval gate before anything is published externally.

## What it does

| Capability | How |
|---|---|
| **Marketing / SMM automation** | Planner decomposes a campaign brief → trend watcher researches → strategist writes a strategy → copywriter drafts platform-native posts → **human must approve** → publisher posts → analyst collects feedback. The planner revises its task list mid-run (reject → revise → re-approve). |
| **Executive research** | Planner splits a research question into independent evidence tasks (competitor, ecosystem/OSS, framework, partner). Sub-agents fetch sources (Tavily / Firecrawl, trafilatura page extraction, RSS, GitHub), the synthesizer merges them into a sourced executive report. |
| **Human approval gate** | Approval is decided in the database by the API, then the graph resumes with `Command(resume=...)`. The publisher independently re-verifies the approval **and** the live draft content hash before publishing. A rejected or expired approval blocks publishing forever for that draft. |
| **Live progress** | SSE stream (`/api/workflows/{id}/stream`) with server-persisted, id-replayed events. The frontend timeline updates incrementally during long runs — no single blocking response. |
| **Two memory tiers** | Short-run state lives in LangGraph checkpoints (IDs, summaries, routing). Long-run memory (brand voice, past campaign results, past research, verified sources) lives in SQL tables and informs future runs. |

## Architecture

```
┌─────────────┐      SSE stream      ┌──────────────────────────┐
│   React     │◀────────────────────▶│   FastAPI + Uvicorn      │
│   (Vite)    │                      │   LangGraph checkpoints  │
└─────────────┘                      │   SQLite/Postgres tables │
        │                           └─────────────┬─────────────┘
        │                                         │
        ▼                                         ▼
  Browser                              ┌──────────────────────────┐
                                       │  Planner ↔ Reviewer loop │
                                       │  Strategist / Copywriter │
                                       │  Research sub-agents     │
                                       │  Publisher (Facebook,    │
                                       │   LinkedIn, Instagram)   │
                                       └──────────────────────────┘
```

See `docs/architecture.mmd` for the full diagram (planner, sub-agents, memory tiers, approval gate).

## Project layout

```
GrowthBrain/
├── backend/                  FastAPI + LangGraph + SQLAlchemy
│   ├── app/
│   │   ├── core/             config, errors, JSON utils
│   │   ├── database/         async session, models (gw_ prefixed), schema.sql
│   │   ├── graphs/           LangGraph builders + nodes (planner, review, execute...)
│   │   ├── llm/              LLM service (NVIDIA/Ollama/mock), structured output + repair
│   │   ├── agents/           marketing + research agents
│   │   ├── tools/            search, web, publishing, social, research tools
│   │   ├── services/         approval, publishing, workflows, events, memory, settings
│   │   ├── api/              FastAPI routes
│   │   └── main.py           app factory + lifespan
│   ├── scripts/              e2e_mock.py, generate_transcripts.py
│   ├── tests/                pytest suite
│   ├── requirements.txt
│   ├── .env / .env.example   secrets + config (never print secrets)
│   └── database/schema.sql   Postgres/Supabase DDL (gw_ prefixes)
├── frontend/                 React + Vite + Tailwind
│   ├── src/
│   │   ├── pages/            Home, Dashboard, Marketing, Research,
│   │   │                   Campaigns, ResearchHistory, Approvals, WorkflowDetail
│   │   ├── components/       Layout, Timeline, DraftCard, Pipeline, ui
│   │   ├── hooks/            useApi, useWorkflowStream (SSE)
│   │   ├── api/              client.js (endpoints + streamUrl)
│   │   └── lib/              constants, format
│   └── .env                  only VITE_API_BASE_URL
└── docs/
    ├── architecture.mmd      architecture diagram (Mermaid)
    ├── design.md             design decisions (memory tiers, approval timeout)
    ├── README-setup.md       setup & configuration
    └── sample-transcripts/   authentic run transcripts
        ├── marketing-cycle.md
        └── research-brief.md
```

## Quick start

### Backend

```powershell
# from backend/
cd backend
cp .env.example .env
# edit backend/.env: add NVIDIA_API_KEY, TAVILY_API_KEY, FIRECRAWL_API_KEY,
# FACEBOOK_PAGE_ID, FACEBOOK_PAGE_ACCESS_TOKEN (see README-setup.md)

.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Frontend

```powershell
# from frontend/
cd frontend
cp .env.example .env   # VITE_API_BASE_URL=http://localhost:8000/api
npm install
npm run dev
```

Open `http://localhost:5173`. Launch a campaign from `/marketing` or a research brief from `/research`. Watch progress on `/workflows/:id` (live SSE timeline). Approve or reject drafts on `/approvals`.

## Configuration keys (backend/.env — secrets, never commit)

| Key | Purpose |
|---|---|
| `LLM_PROVIDER` | `nvidia` \| `ollama` \| `mock` |
| `NVIDIA_API_KEY` | NVIDIA NIM key (required when `nvidia`) |
| `SEARCH_PROVIDER` | `tavily` \| `firecrawl` \| `searxng` \| `mock` |
| `TAVILY_API_KEY` | Tavily search key |
| `FIRECRAWL_API_KEY` | Firecrawl key (search + JS-page fallback) |
| `PAGE_EXTRACTOR` | `trafilatura` (default) \| `beautifulsoup` |
| `FACEBOOK_PAGE_ID` | Facebook Page id to publish to |
| `FACEBOOK_PAGE_ACCESS_TOKEN` | Page token with `pages_manage_posts` |
| `META_APP_ID` / `META_APP_SECRET` | Meta app credentials (optional) |
| `PUBLISHING_MODE` | retained for API read-only; publishing is always live |

## Testing

```powershell
.\venv\Scripts\python.exe -m pytest -q -p no:warnings
.\venv\Scripts\python.exe scripts\e2e_mock.py
```

The E2E script runs a real marketing cycle (reject → revise → approve → publish on Facebook via a transport stub) and a full research brief against real LangGraph + SQL persistence.

## Deliverables

| Deliverable | Location |
|---|---|
| Working app (marketing + research) | `backend/` + `frontend/` |
| Architecture diagram | `docs/architecture.mmd` |
| Design doc (memory tiers, approval timeout) | `docs/design.md` |
| README (this file) | `README.md` |
| Setup guide | `docs/README-setup.md` |
| Marketing transcript | `docs/sample-transcripts/marketing-cycle.md` |
| Research transcript | `docs/sample-transcripts/research-brief.md` |

## Integration notes

- **Mock is always labelled.** Search snippets, page fetches, and analytics are clearly marked `is_mock` when the mock provider or `MOCK_EXTERNAL_APIS` is on. They are never passed off as live data.
- **No mock publisher.** There is no mock publishing adapter anywhere in the app. Publishing always goes through a real platform adapter (Facebook Page Graph API, LinkedIn, Instagram) after the approval gate passes. Tests/E2E use a local transport stub only.
- **Facebook publishing** resolves the target Page from `FACEBOOK_PAGE_ACCESS_TOKEN` (auto-discovers the user's Pages) or from an explicit `FACEBOOK_PAGE_ID`.
- **Strategy resilience.** If the model returns malformed/truncated JSON, `extract_json_candidates` repairs balanced fragments and the LLM service retries with error feedback. If still invalid after retries, a labelled deterministic strategy fallback is used — the campaign never dies, and the fallback still passes through the same approval gate.

## Security / approval gate

- Approval is mandatory via a real LangGraph interrupt; the graph cannot publish without a DB-recorded `approved` decision.
- Reject → revision; a new approval is required for the revised draft.
- Timeout: pending approvals expire after `APPROVAL_TTL_MINUTES` (default 60) and the workflow is marked `approval_expired`.
- The publisher independently re-verifies the approval record and recomputes the live draft content hash; any post-approval edit invalidates the hash and blocks publishing.
- There is no direct HTTP publish endpoint; publishing is only reachable through the `social_publish` tool, which is `PUBLISHER_ONLY` permissioned.
