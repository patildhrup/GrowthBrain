# GrowthBrain Design Document

## 1. Dynamic replanning architecture

Both workflows share a single LangGraph skeleton:

```
START → planner → execute → review → (planner | execute | finalize) → END
```

The `review` node does not merely gate completion — it runs a **planner-review LLM** that can:
- `add_tasks`: append new evidence/draft tasks discovered mid-run.
- `remove_task_keys`: cancel tasks that are no longer relevant.
- `synthesize`/`finalize`: move to report-writing or termination.

Because `review → execute` is an allowed edge, the planner revises its own task list **during execution** rather than following a static upfront plan. The marketing reviewer also emits `ready_for_approval` to route into the approval gate, and `revision` to send drafts back to the copywriter after a human rejection.

### Marketing replanning example (from the real transcript)

1. Planner creates 3 tasks: competitor scan, strategy, copy.
2. Copywriter generates revision-1 drafts → reviewer routes to `prepare_approval`.
3. Human **rejects** → reviewer adds a `Revise drafts using approval feedback` task → copywriter produces revision 2 → reviewer routes to `prepare_approval` again.
4. Human **approves** → publisher runs → analyst collects feedback → finalize.

This loop is visible in `docs/sample-transcripts/marketing-cycle.md`.

### Research replanning example

The planner launches four parallel sub-agents (competitor, ecosystem, framework, partner). As each reports back, the reviewer decides whether to add coverage tasks or proceed to the synthesizer. See `docs/sample-transcripts/research-brief.md`.

## 2. Memory tiers

### Tier 1 — Short-run state (LangGraph checkpoints)

Stored in the LangGraph checkpointer (SQLite default, optional Postgres). The graph state (`WorkflowState`) is intentionally compact:

- `tasks`, `results`, `iteration`, `planner_notes`, `current_agent`, `current_task`, `status`, `error`, `next_action`.
- Only IDs, summaries, counters and routing metadata — **not** full drafts or research notes.

Checkpoints are small, fast, and replayable on resume (approval interrupt/resume uses `Command(resume=...)` under a per-workflow lock).

### Tier 2 — Long-run memory (SQL tables)

Durable data that persists across runs and informs future behavior lives in `gw_`-prefixed SQL tables:

| Table | Holds | Informs future runs |
|---|---|---|
| `gw_brand_profiles` | product, audience, voice, website | brand voice & audience reused by later campaigns |
| `gw_campaigns` | strategy, platforms, status | past campaign results & strategy |
| `gw_content_drafts` | draft body, hash, status, revision | content history & hash-pinned approvals |
| `gw_research_sources` | URL, canonical URL, hash, verified/mock flags | source reuse & change detection via `gw_research_cache` |
| `gw_research_reports` | executive summary, facts, analysis, sources | prior research summaries |
| `gw_long_term_memory` | research report summaries, brand facts | semantic memory across workflows |
| `gw_approvals` / `gw_publications` | approval decisions, publish records | audit trail & hash verification |

Research notes are stored by ID in graph state; the full Markdown artifact lives in `gw_agent_outputs`. The synthesizer reloads findings from `gw_agent_outputs` and sources from `gw_research_sources` rather than trusting compact graph state.

### How persisted memory stops redundant research

`gw_research_sources` registers each fetched source by **canonical URL + content hash**. On a later run, `research_cache.reuse_cached()` returns a cache hit for the same URL+hash, and the within-workflow dedup skips re-registering identical sources. If the same URL returns different content (new hash), a new version is recorded — so the research agent re-fetches changed pages but never redoes work on unchanged ones. Verified facts and report sections are keyed to source URLs, so unsupported claims are labelled `[Unverified — mock or inferred source]` rather than silently repeated.

## 3. Human approval gate

### Where it sits

The marketing graph has an `approval_gate` node between copywriting and publishing. The research graph has no approval gate (research reports are not published externally).

### Flow

1. `prepare_approval_node` creates an `Approval` row pinning the `content_hash` of the approved draft bundle, sets drafts to `awaiting_approval`, emits `approval.required`.
2. `approval_gate_node` interrupts (`langgraph` interrupt) and waits. The graph cannot proceed without a DB decision.
3. The API endpoint `POST /api/approvals/{id}/decision` atomically updates the approval (`WHERE status='pending'`), then calls `runtime.resume()` with `Command(resume=...)`.
4. The publisher agent runs `social_publish`, which calls `approval_service.verify_draft_publishable()`: it re-checks approval status, workflow/draft membership, the live `draft_bundle_hash` vs the pinned `content_hash`, draft status, and that no prior `Publication` exists. Any mismatch fails closed.

### What happens if a human never responds

- The approval row gets `expires_at = requested_at + APPROVAL_TTL_MINUTES` (default 60 minutes).
- A background `approval-sweeper` loop (every `APPROVAL_SWEEP_SECONDS`, default 30s) marks overdue pending approvals `expired`, marks their drafts `expired`, and sets the workflow to `approval_expired`.
- `approval_gate_node` treats a pending-but-expired approval as `"expired"` and routes to `finalize` with status `blocked` — nothing is published.
- `verify_draft_publishable` rejects any publish attempt on an expired/rejected approval, and `publish_scheduled_due` blocks scheduled posts whose approval is no longer valid.
- There is no bypass: publishing is only reachable via the `social_publish` tool (`PUBLISHER_ONLY` permission), and there is no direct HTTP publish endpoint.

## 4. Publishing (live only)

There is **no mock publisher** in the app. Publishing always uses a real platform adapter:

- **Facebook** — Page Graph API `/{page_id}/feed` with a Page Access Token (`pages_manage_posts`). Page id resolved explicitly (`FACEBOOK_PAGE_ID`) or auto-discovered from the token via `/me/accounts`.
- **LinkedIn** — UGC posts (`author`, `lifecycleState: PUBLISHED`).
- **Instagram** — Graph API media container + publish (requires `image_url`).

Each publish call independently verifies the approval and content hash; a post-approval draft edit invalidates the hash and blocks publishing. Scheduled posts are re-verified at execution time.

## 5. Search & page extraction

Providers: Tavily (default), Firecrawl (fallback + JS-heavy pages), Searxng, mock (labelled). Full-page extraction prefers trafilatura, falls back to beautifulsoup, then Firecrawl scrape. All mock results carry `is_mock=True` and are clearly labelled in the UI.

## 6. LLM resilience

The strategist (and all structured-output calls) use `LLMService.structured()`:
- `extract_json_candidates()` recovers JSON from markdown fences, repairs truncated/unbalanced objects, fixes trailing commas and literal newlines in strings, and selects the first candidate that validates against the Pydantic schema.
- Retries with error-feedback repair hints up to `llm_max_retries + 1` attempts.
- If still invalid, the strategist uses a **labelled deterministic strategy fallback** (rule-based, derived from the brief) so the campaign never dies. The fallback still passes through the same approval gate.

## 7. Files of note

- `backend/app/core/config.py` — settings (pydantic-settings, `.env`, `case_sensitive=False`).
- `backend/app/core/utils.py` — `extract_json_candidates`, `extract_json_object`, URL canonicalization.
- `backend/app/llm/service.py` — `LLMService.structured` with retry + repair.
- `backend/app/graphs/common.py` — planner, review, execute, finalize, approval nodes.
- `backend/app/graphs/builder.py` — marketing & research graph registration.
- `backend/app/services/approval.py` — approval CRUD, hash pinning, expiry, sweeper.
- `backend/app/services/publishing.py` — adapters, independent verification, scheduled publishing.
- `backend/app/database/models.py` — all `gw_`-prefixed tables.
- `backend/database/schema.sql` — Postgres/Supabase DDL mirroring the models.
- `frontend/src/hooks/useWorkflowStream.js` — SSE client with id-based dedup/replay.
- `docs/architecture.mmd` — architecture diagram.
- `docs/sample-transcripts/` — authentic run transcripts (marketing cycle, research brief).
