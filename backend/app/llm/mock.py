"""Deterministic mock LLM.

The mock provider exists so the full orchestration, approval gate, persistence
and streaming paths can be exercised without external credentials. It is always
reported as ``is_mock=True`` and surfaced in the UI. It is *not* presented as a
real model: generated strategy/analysis text is template-based and marked as
such in artifact metadata and reports.
"""

from __future__ import annotations

import hashlib
import random
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel

from app.core.utils import dedupe_preserve_order, slugify, truncate
from app.schemas.agents import (
    AnalysisSection,
    AnalyticsOutput,
    AnalyticsPlatformMetric,
    CalendarItem,
    CompetitorProfile,
    CompetitorResearchOutput,
    CopyDraft,
    CopyOutput,
    Finding,
    LlmProbeOutput,
    MetricTarget,
    Persona,
    PlannedTask,
    PlanOutput,
    PlannerReviewOutput,
    PlatformRecommendation,
    ReportOutput,
    ResearchFindingsOutput,
    ResearchPlanOutput,
    ResearchReviewOutput,
    SourceRef,
    StrategyOutput,
    TrendFinding,
    VerifiedFact,
)


def _brief(context: dict[str, Any]) -> dict[str, Any]:
    return context.get("brief") or {}


def _product(context: dict[str, Any]) -> str:
    return _brief(context).get("product_name") or "the product"


def _audience(context: dict[str, Any]) -> str:
    return _brief(context).get("target_audience") or "growth teams"


def _voice(context: dict[str, Any]) -> str:
    return _brief(context).get("brand_voice") or "clear, credible and practical"


def _platforms(context: dict[str, Any]) -> list[str]:
    brief = _brief(context)
    platforms = brief.get("platforms") or ["linkedin", "instagram"]
    return [str(p).lower() for p in platforms]


def _iter_sources(context: dict[str, Any]) -> list[dict[str, Any]]:
    collected: list[dict[str, Any]] = []
    for key in ("sources", "research_sources"):
        for source in context.get(key) or []:
            if isinstance(source, dict) and source.get("url"):
                collected.append(source)
    raw_results = context.get("tool_results") or []
    if isinstance(raw_results, dict):
        raw_results = list(raw_results.values())
    for result in raw_results:
        if not isinstance(result, dict):
            continue
        for item in result.get("results") or result.get("items") or []:
            if isinstance(item, dict) and item.get("url"):
                collected.append(item)
        if result.get("url"):
            collected.append(result)
    for finding in context.get("findings") or []:
        if not isinstance(finding, dict):
            continue
        for url in finding.get("source_urls") or []:
            collected.append({"url": url, "title": finding.get("claim", "Source")})
    seen: set[str] = set()
    output = []
    for source in collected:
        url = str(source.get("url"))
        if url in seen:
            continue
        seen.add(url)
        output.append(source)
    return output


def _source_refs(context: dict[str, Any], limit: int = 12) -> list[SourceRef]:
    refs: list[SourceRef] = []
    for source in _iter_sources(context)[:limit]:
        refs.append(
            SourceRef(
                url=str(source.get("url")),
                title=str(source.get("title") or urlparse(str(source["url"])).netloc),
                source_type=str(source.get("source_type") or "web"),
                is_mock=bool(source.get("is_mock", False)),
                published_at=source.get("published_at"),
            )
        )
    return refs


def _finding_facts(context: dict[str, Any], limit: int = 8) -> list[dict[str, Any]]:
    return [f for f in (context.get("findings") or []) if isinstance(f, dict)][:limit]


def _pick_domain(context: dict[str, Any]) -> str:
    brief = _brief(context)
    website = brief.get("website") or ""
    if website:
        return urlparse(website if "://" in website else f"https://{website}").netloc or "the company"
    return f"{slugify(_product(context))}.example.com"


def _hash_int(value: str, modulo: int) -> int:
    return int(hashlib.sha256(value.encode()).hexdigest()[:8], 16) % modulo


class MockLLM:
    """Schema-aware deterministic generator."""

    def generate(
        self,
        schema_name: str,
        *,
        context: dict[str, Any],
        system: str = "",
        user: str = "",
    ) -> BaseModel:
        handler = getattr(self, f"_{schema_name}", None)
        if handler is None:
            raise ValueError(f"Mock provider has no generator for schema {schema_name}")
        return handler(context)

    def text(self, *, system: str = "", user: str = "") -> str:
        return (
            "Mock provider active. This response is deterministic and generated "
            "locally from the supplied context; no external model was called."
        )

    # ------------------------------------------------------------------ plans
    def _PlanOutput(self, context: dict[str, Any]) -> PlanOutput:
        brief = _brief(context)
        return PlanOutput(
            reasoning=(
                "The goal needs a compact evidence layer, a positioning layer and "
                "a production layer. Research informs the strategy before copy is written, "
                "so the copywriter receives cited differentiation angles."
            ),
            tasks=[
                PlannedTask(
                    key="competitor_scan",
                    title="Scan competitors and category trends",
                    description=(
                        f"Collect recent competitor moves, category messaging and trend signals "
                        f"relevant to {brief.get('product_name', 'the product')} and "
                        f"{brief.get('target_audience', 'the target audience')}. Capture source URLs."
                    ),
                    agent="trend_watcher",
                    priority=2,
                    rationale="Prevents generic copy and identifies available differentiation.",
                ),
                PlannedTask(
                    key="market_strategy",
                    title="Build positioning and content calendar",
                    description=(
                        "Turn the brief and research into positioning, message pillars, personas, "
                        "platform recommendations, a content calendar and success metrics."
                    ),
                    agent="strategist",
                    priority=3,
                    rationale="A documented strategy anchors drafts and approvals.",
                ),
                PlannedTask(
                    key="content_drafts",
                    title="Write platform-native drafts",
                    description=(
                        "Create one primary draft per selected platform in the requested brand voice, "
                        "with hook, body, hashtags and a single clear CTA."
                    ),
                    agent="copywriter",
                    priority=4,
                    rationale="Drafts are required before the mandatory human approval gate.",
                ),
            ],
            assumptions=[
                "No paid promotion budget is assumed.",
                "Sources marked as mock must be replaced before production use.",
            ],
        )

    def _ResearchPlanOutput(self, context: dict[str, Any]) -> ResearchPlanOutput:
        query = str(context.get("query") or "the research question")
        depth = int(context.get("depth") or 2)
        tasks = [
            PlannedTask(
                key="competitor_landscape",
                title="Map the competitor landscape",
                description=f"Identify direct/adjacent players and positioning relevant to: {query}",
                agent="research.competitor",
                priority=1,
                rationale="Establishes who matters and how the market is framed.",
            ),
            PlannedTask(
                key="oss_ecosystem_scan",
                title="Scan the open-source ecosystem",
                description=(
                    "Use GitHub and web sources to identify active repositories, licenses, "
                    "maintainer momentum and integration relevance."
                ),
                agent="research.ecosystem",
                priority=2,
                rationale="OSS activity is a leading indicator of adoption and lock-in.",
            ),
        ]
        if depth >= 2:
            tasks.append(
                PlannedTask(
                    key="framework_comparison",
                    title="Compare relevant frameworks and technologies",
                    description="Compare capabilities, maturity, trade-offs and fit for the stated context.",
                    agent="research.framework",
                    priority=3,
                    rationale="Technology choices constrain speed, cost and hiring.",
                )
            )
            tasks.append(
                PlannedTask(
                    key="partner_landscape",
                    title="Identify partnership candidates",
                    description="Identify integration, channel and co-marketing partners with a clear rationale.",
                    agent="research.partner",
                    priority=4,
                    rationale="Partnerships can shortcut distribution or capability gaps.",
                )
            )
        if depth >= 4:
            tasks.append(
                PlannedTask(
                    key="market_signal_scan",
                    title="Scan market signals and recent announcements",
                    description="Read RSS/news feeds for recent launches, funding and regulatory signals.",
                    agent="research.competitor",
                    priority=5,
                    rationale="Recency changes the recommendation.",
                )
            )
        return ResearchPlanOutput(
            reasoning=(
                "Parallel research streams are needed because market positioning, OSS momentum and "
                "technology fit can contradict each other. Synthesis happens only after coverage review."
            ),
            tasks=tasks,
            coverage_goals=[
                "At least two independent sources per major claim",
                "At least one repository or primary-source artifact",
                "Explicitly separate verified facts from inference",
            ],
            assumptions=[f"Research depth {depth} implies bounded breadth/depth trade-off."],
        )

    def _PlannerReviewOutput(self, context: dict[str, Any]) -> PlannerReviewOutput:
        tasks = context.get("tasks") or []
        drafts = context.get("drafts") or []
        results = context.get("results") or []
        feedback = (context.get("feedback") or "").strip()
        revisions = int(context.get("revisions") or 0)
        max_revisions = int(context.get("max_revisions") or 2)
        approval_status = context.get("approval_status") or ""
        publications = context.get("publications") or []
        analytics_done = bool(context.get("analytics_done"))
        iteration = int(context.get("iteration") or 0)
        max_tasks = int(context.get("max_tasks") or 12)
        keys = {str(t.get("key")) for t in tasks}
        statuses = {str(t.get("key")): str(t.get("status")) for t in tasks}
        pending = [t for t in tasks if t.get("status") in ("pending", "running", "failed")]

        if feedback and revisions < max_revisions:
            return PlannerReviewOutput(
                decision="revision",
                reasoning=(
                    "The reviewer rejected the current drafts. The feedback must be applied by the "
                    "copywriter and the result re-submitted to a new approval gate."
                ),
                summary=f"Revision {revisions + 1} requested: {truncate(feedback, 240)}",
                new_tasks=[
                    PlannedTask(
                        key=f"content_revision_{revisions + 1}",
                        title="Revise drafts using approval feedback",
                        description=(
                            "Rewrite the affected drafts in the brand voice, addressing this feedback: "
                            f"{feedback}"
                        ),
                        agent="copywriter",
                        priority=2,
                        rationale="Approval feedback must be traceable to a revision task.",
                    )
                ],
            )

        if pending:
            return PlannerReviewOutput(
                decision="continue",
                reasoning="Planned work is still in flight; evaluate again after the next agent result.",
                summary=f"{len(pending)} task(s) still pending.",
            )

        research_done = any(
            str(t.get("agent")) == "trend_watcher" and t.get("status") == "completed" for t in tasks
        )
        if (
            research_done
            and iteration < 1
            and "trend_deep_dive" not in keys
            and len(tasks) < max_tasks
            and not drafts
        ):
            return PlannerReviewOutput(
                decision="add_tasks",
                reasoning=(
                    "The first scan surfaced category claims that need corroboration. Adding a "
                    "focused deep-dive task rather than proceeding on single-source evidence."
                ),
                summary="Added a corroboration task for one emerging trend.",
                new_tasks=[
                    PlannedTask(
                        key="trend_deep_dive",
                        title="Corroborate the strongest emerging trend",
                        description=(
                            "Verify the most actionable trend from the first scan using an additional "
                            "source and extract a concrete content angle."
                        ),
                        agent="trend_watcher",
                        priority=6,
                        rationale="Single-source trend claims are not safe for positioning.",
                    )
                ],
            )

        has_drafts = bool(drafts)
        if has_drafts and approval_status not in ("approved", "pending"):
            return PlannerReviewOutput(
                decision="ready_for_approval",
                reasoning=(
                    "Strategy and drafts are complete. Publishing is blocked until a human approves "
                    "the exact content hash."
                ),
                summary=f"{len(drafts)} draft(s) ready for human review.",
            )

        if approval_status == "approved" and publications and not analytics_done:
            return PlannerReviewOutput(
                decision="continue",
                reasoning="Approved content is published; collect feedback before closing the loop.",
                summary="Publication complete, analytics pending.",
            )

        if approval_status == "approved" and analytics_done:
            return PlannerReviewOutput(
                decision="finalize",
                reasoning=(
                    "Approved content was published, analytics were collected and insights are ready "
                    "to be written to long-term memory."
                ),
                summary="Campaign executed end-to-end with recorded approval and feedback.",
            )

        if approval_status == "rejected":
            return PlannerReviewOutput(
                decision="revision",
                reasoning="Approval was rejected and no revision task exists yet.",
                summary="Queued a revision based on reviewer feedback.",
                new_tasks=[
                    PlannedTask(
                        key=f"content_revision_{revisions + 1}",
                        title="Revise rejected content",
                        description=f"Address reviewer feedback: {feedback or 'tighten the drafts'}",
                        agent="copywriter",
                        priority=2,
                        rationale="Rejected drafts must never be published.",
                    )
                ],
            )

        if not results and not has_drafts:
            return PlannerReviewOutput(
                decision="continue",
                reasoning="No agent results have landed yet.",
                summary="Waiting for the first agent result.",
            )

        return PlannerReviewOutput(
            decision="finalize" if analytics_done else "continue",
            reasoning=(
                "Required marketing artifacts are present; no additional tasks are justified."
                if analytics_done else "The plan needs another pass to reach the approval gate."
            ),
            summary="Planner review complete.",
        )

    def _ResearchReviewOutput(self, context: dict[str, Any]) -> ResearchReviewOutput:
        query = str(context.get("query") or "the research question")
        tasks = context.get("tasks") or []
        findings = context.get("findings") or []
        sources = context.get("sources") or _iter_sources(context)
        iteration = int(context.get("iteration") or 0)
        depth = int(context.get("depth") or 2)
        max_tasks = int(context.get("max_tasks") or 14)
        report_exists = bool(context.get("report_exists"))
        keys = {str(t.get("key")) for t in tasks}
        pending = [t for t in tasks if t.get("status") in ("pending", "running", "failed")]
        source_count = len(sources)

        if report_exists:
            return ResearchReviewOutput(
                decision="finalize",
                reasoning="The executive report has been written and persisted.",
                coverage_summary=f"{source_count} sources across {len(tasks)} research tasks.",
                source_quality="high" if source_count >= 8 else "medium",
            )

        if pending:
            return ResearchReviewOutput(
                decision="continue",
                reasoning="Research tasks are still running; coverage review will follow.",
                coverage_summary=f"{len(pending)} task(s) pending.",
                source_quality="medium",
            )

        if iteration < depth and source_count < 3 + depth * 3 and len(tasks) < max_tasks:
            additions: list[PlannedTask] = []
            if "partner_scan" not in keys:
                additions.append(
                    PlannedTask(
                        key="partner_scan",
                        title="Validate partnership and integration signals",
                        description=(
                            "Search for integration announcements and ecosystem partnerships that "
                            f"change the strategic picture for: {query}"
                        ),
                        agent="research.partner",
                        priority=4,
                        rationale="Ecosystem pull and integrations are leading adoption indicators.",
                    )
                )
            if "signal_scan" not in keys:
                additions.append(
                    PlannedTask(
                        key="signal_scan",
                        title="Scan recent news and community signals",
                        description=(
                            "Read RSS feeds and recent posts for launches, funding, breaking changes "
                            "or adoption signals from the last 90 days."
                        ),
                        agent="research.competitor",
                        priority=5,
                        rationale="Recency and community activity can invalidate older comparisons.",
                    )
                )
            if additions:
                return ResearchReviewOutput(
                    decision="add_tasks",
                    reasoning=(
                        "Coverage is still thin relative to the requested depth. New tasks are added "
                        "for corroboration and recency rather than repeating existing queries."
                    ),
                    coverage_summary=f"{source_count} sources so far; adding {len(additions)} task(s).",
                    gaps=["Recent market signals", "Ecosystem/partner validation"],
                    new_tasks=additions,
                    source_quality="low" if source_count < 3 else "medium",
                )

        if findings:
            return ResearchReviewOutput(
                decision="synthesize",
                reasoning=(
                    "The planner has enough source-backed findings to synthesize. Remaining gaps are "
                    "explicitly recorded as limitations in the report."
                ),
                coverage_summary=(
                    f"{len(findings)} findings and {source_count} sources across "
                    f"{len({t.get('agent') for t in tasks})} research angles."
                ),
                gaps=[],
                source_quality="high" if source_count >= 6 else "medium",
            )

        return ResearchReviewOutput(
            decision="continue",
            reasoning="No usable findings have been produced yet.",
            coverage_summary="No findings yet.",
            gaps=["All coverage"],
            source_quality="low",
        )

    # ---------------------------------------------------------------- strategy
    def _StrategyOutput(self, context: dict[str, Any]) -> StrategyOutput:
        brief = _brief(context)
        product = _product(context)
        audience = _audience(context)
        objective = brief.get("objective") or "grow qualified demand"
        platforms = _platforms(context)
        duration = int(brief.get("duration_days") or 30)
        competitors = context.get("competitor_research") or {}
        pillars = [
            "Problem clarity: name the operational pain",
            "Proof: show mechanism, not adjectives",
            "Practitioner POV: opinionated guidance",
            "Product evidence: workflows and outcomes",
            "Trust: transparent claims and limits",
        ]
        formats = ["post", "carousel", "short video", "article", "newsletter"]
        calendar: list[CalendarItem] = []
        for index in range(10):
            day = max(1, round((index + 1) * duration / 10))
            platform = platforms[index % len(platforms)]
            pillar = pillars[index % len(pillars)]
            calendar.append(
                CalendarItem(
                    day=day,
                    date_label=f"Day {day}",
                    platform=platform,
                    topic=f"{pillar.split(':')[0]} — {platform} angle {index + 1}",
                    format=formats[index % len(formats)],
                    hook=(
                        f"Most {audience} teams treat {objective} as a volume problem. "
                        "It is usually a clarity problem."
                    ),
                    cta="Book a workflow review" if index % 2 == 0 else "Read the teardown",
                )
            )
        return StrategyOutput(
            positioning=(
                f"{product} is the pragmatic operating layer for {audience} who need to {objective} "
                f"without adding headcount. The strategy leads with evidence and workflow clarity, "
                f"not feature volume — a deliberate contrast with category incumbents."
            ),
            value_proposition=(
                f"Move from scattered campaigns to a repeatable system: research-informed messaging, "
                f"human-approved content and feedback that compounds."
            ),
            key_messages=[
                f"Built for {audience}, not generic marketing teams.",
                "Human approval is a feature: speed without unmanaged brand risk.",
                "Every claim should be traceable to evidence or clearly labelled as analysis.",
                f"Voice: {_voice(context)}.",
            ],
            personas=[
                Persona(
                    name="Growth operator",
                    description=f"Hands-on owner responsible for {objective}.",
                    pain_points=["Too many channels", "Inconsistent brand voice", "Unclear attribution"],
                    motivations=["Faster iteration", "Defensible reporting", "Fewer approval surprises"],
                ),
                Persona(
                    name="Executive sponsor",
                    description="Needs confidence that spend and brand risk are controlled.",
                    pain_points=["Opaque agency output", "Unapproved publishing", "Weak feedback loops"],
                    motivations=["Auditable process", "Clear metrics", "Compounding learning"],
                ),
            ],
            recommended_platforms=[
                PlatformRecommendation(
                    platform=platform,
                    rationale=(
                        "Best fit for practitioner credibility and saveable long-form insight."
                        if platform in ("linkedin", "blog")
                        else "High visual/velocity surface for hooks and repeatable formats."
                    ),
                    cadence="3x per week" if platform in ("linkedin", "x") else "2x per week",
                )
                for platform in platforms
            ],
            content_pillars=pillars,
            calendar=calendar,
            success_metrics=[
                MetricTarget(metric="Qualified sessions", target="+20% month over month", rationale="Leading demand signal."),
                MetricTarget(metric="Engagement rate", target=">= 4% on primary platform", rationale="Message-market fit check."),
                MetricTarget(metric="Approval cycle time", target="< 24 hours", rationale="Keeps the human gate from becoming a bottleneck."),
            ],
            competitor_angles=[
                "Counter-position against feature-dump messaging with workflow proof.",
                "Use approval transparency as a trust differentiator for regulated teams.",
                f"Translate competitor claims into questions buyers should ask.",
            ],
            risks=[
                "Mock sources must not be cited in production campaigns.",
                "Insufficient approval capacity will stall publishing by design.",
                *list(competitors.get("risks") or [])[:2],
            ],
        )

    def _CompetitorResearchOutput(self, context: dict[str, Any]) -> CompetitorResearchOutput:
        brief = _brief(context)
        sources = _source_refs(context, limit=8)
        urls = [s.url for s in sources]
        product = _product(context)
        audience = _audience(context)
        profiles = [
            CompetitorProfile(
                name="Market incumbent",
                positioning="Broad suite sold to enterprise buyers on completeness and procurement safety.",
                strengths=["Distribution", "Brand trust", "Breadth of integrations"],
                weaknesses=["Slow activation", "Generic messaging", "Opaque pricing"],
                recent_moves=["Packaging AI features into higher tiers", "Publishing category surveys"],
                source_urls=urls[:2],
            ),
            CompetitorProfile(
                name="Fast-follow challenger",
                positioning="Speed and usability for smaller teams; strong creator-led distribution.",
                strengths=["Fast onboarding", "Clear UX", "Community momentum"],
                weaknesses=["Thin governance", "Limited enterprise proof", "Narrow analytics"],
                recent_moves=["Launching template libraries", "Sponsoring practitioner newsletters"],
                source_urls=urls[2:4] or urls[:1],
            ),
            CompetitorProfile(
                name="Adjacent platform",
                positioning="Expands into the category from an adjacent workflow; bundles the capability.",
                strengths=["Existing data advantage", "Cross-sell motion"],
                weaknesses=["Shallow specialist workflow", "Confusing packaging"],
                recent_moves=["Beta of an integrated assistant", "Partnership with agencies"],
                source_urls=urls[4:6] or urls[:1],
            ),
        ]
        trends = [
            TrendFinding(
                title="Buyers are consolidating tooling",
                insight=(
                    "Category messaging is shifting from feature breadth to workflow consolidation and "
                    "measurable operating leverage."
                ),
                confidence="inferred",
                source_urls=urls[:2],
            ),
            TrendFinding(
                title="Human-in-the-loop is becoming a buying criterion",
                insight=(
                    "Teams evaluating AI workflows increasingly require explicit approval trails and "
                    "content provenance."
                ),
                confidence="inferred",
                source_urls=urls[2:4],
            ),
            TrendFinding(
                title="Source quality is the new differentiator",
                insight="Differentiation is moving from generation quality to retrieval quality and auditability.",
                confidence="inferred",
                source_urls=urls[4:6],
            ),
        ]
        return CompetitorResearchOutput(
            summary=(
                f"The {product} category is crowded at the feature level but under-served on auditability "
                f"and workflow clarity for {audience}. Incumbents win procurement; challengers win "
                f"activation. The open positioning is evidence-backed execution with a real human gate."
            ),
            competitors=profiles,
            trends=trends,
            opportunities=[
                "Lead with approval/audit workflow as a trust wedge.",
                "Publish transparent source-grounded teardowns instead of generic thought leadership.",
                "Target teams stuck between a legacy suite and point tools.",
            ],
            risks=[
                "Incumbent bundling can compress perceived willingness to pay.",
                f"Source coverage for {brief.get('objective', 'the objective')} is directional, not exhaustive.",
            ],
            sources=sources,
            research_gaps=[
                "Pricing and packaging details were not verifiable from the collected sources.",
                "No primary interviews with buyers were conducted.",
            ],
        )

    # ---------------------------------------------------------------- copywriter
    def _CopyOutput(self, context: dict[str, Any]) -> CopyOutput:
        brief = _brief(context)
        strategy = context.get("strategy") or {}
        product = _product(context)
        audience = _audience(context)
        objective = brief.get("objective") or "grow qualified demand"
        feedback = (context.get("feedback") or "").strip()
        revision = int(context.get("revision") or 1)
        platforms = _platforms(context)
        positioning = strategy.get("positioning") or (
            f"{product} turns scattered marketing work into an evidence-led system for {audience}."
        )
        value = strategy.get("value_proposition") or (
            "Research, strategy, copy and approvals finally live in one auditable workflow."
        )
        message = (strategy.get("key_messages") or [f"Built for {audience}"])[0]
        drafts: list[CopyDraft] = []
        for platform in platforms:
            drafts.append(
                self._draft_for_platform(
                    platform,
                    product=product,
                    audience=audience,
                    objective=objective,
                    positioning=positioning,
                    value=value,
                    message=message,
                    feedback=feedback,
                )
            )
        notes = (
            f"Applied reviewer feedback: {truncate(feedback, 300)}"
            if feedback
            else "First-pass drafts aligned to the positioning and platform conventions."
        )
        return CopyOutput(
            drafts=drafts,
            revision_notes=f"{notes} (revision {revision}, mock generator).",
        )

    def _draft_for_platform(
        self,
        platform: str,
        *,
        product: str,
        audience: str,
        objective: str,
        positioning: str,
        value: str,
        message: str,
        feedback: str,
    ) -> CopyDraft:
        feedback_line = f"\n\nRevision focus: {truncate(feedback, 180)}" if feedback else ""
        hashtags_map = {
            "linkedin": ["#B2BMarketing", "#MarketingOps", "#AIAgents", "#GrowthStrategy", "#HumanInTheLoop"],
            "instagram": ["#marketing", "#growth", "#buildinpublic", "#contentstrategy", "#automation", "#saas", "#marketingtips"],
            "x": ["#buildinpublic", "#AI", "#marketing"],
            "facebook": ["#marketing", "#growth", "#smallbusiness"],
            "tiktok": ["#marketingtips", "#growth", "#ai"],
            "youtube": ["marketing", "AI agents", "growth strategy"],
            "blog": [],
        }
        hashtags = list(hashtags_map.get(platform, ["#marketing"]))
        if platform == "linkedin":
            body = (
                f"{product} started with a simple observation:\n\n"
                f"{audience} do not need another content generator. They need a repeatable way to turn "
                f"evidence into campaigns — and a human decision before anything goes public.\n\n"
                f"{positioning}\n\n"
                "Three principles shaped the workflow:\n"
                "1. Research before positioning. Competitor and trend signals become cited inputs, not vibes.\n"
                "2. Strategy before copy. Every post maps to a message pillar and a measurable objective.\n"
                "3. Approval before publishing. The publisher re-checks the approved content hash — no side doors.\n\n"
                f"{value}\n\n"
                f"We are building toward: {objective}. If your team is solving this with spreadsheets, "
                "documents and a group chat, the honest bottleneck is usually the handoff.\n\n"
                f"{message}"
                f"{feedback_line}\n\n"
                "What is the hardest handoff in your marketing workflow today?"
            )
            title = "The missing layer between AI drafting and publishing"
            cta = "Share your workflow →"
        elif platform == "instagram":
            body = (
                f"Hook: More content is not the answer.\n\n"
                f"{product} gives {audience} an evidence-led path from research → strategy → drafts → "
                f"human approval → publishing → feedback.\n\n"
                f"Why it matters: {objective}.\n\n"
                "The part most tools skip? The human gate.\n"
                "Drafts pause. A reviewer decides. The publisher verifies approval before posting.\n\n"
                f"Save this if your team is scaling content without scaling headcount."
                f"{feedback_line}"
            )
            title = "Research-led content, with a human gate"
            cta = "Link in bio for the workflow teardown"
        elif platform == "x":
            body = (
                f"1/ {audience} don't have a content volume problem. They have a handoff problem.\n\n"
                f"2/ {product}: research → strategy → drafts → human approval → publish → learn.\n\n"
                "3/ The approval gate is enforced in the backend. The publisher checks the exact content hash.\n\n"
                f"4/ Objective: {objective}.\n\n"
                "5/ What would you automate first?"
                f"{feedback_line}"
            )
            title = "The handoff problem"
            cta = "Reply with your biggest handoff"
        elif platform == "facebook":
            body = (
                f"Most marketing teams lose momentum between the idea and the publish button.\n\n"
                f"{product} is built for {audience} who want the speed of AI with the discipline of a real "
                f"editorial process. {value}\n\n"
                "You can see the plan, the sources and the generated drafts. Nothing goes live until a human "
                "approves the exact content that will be published.\n\n"
                f"Goal: {objective}. What does your review process look like today?"
                f"{feedback_line}"
            )
            title = "Speed with an approval trail"
            cta = "Tell us about your review process"
        elif platform == "tiktok":
            body = (
                "SCRIPT (35s)\n\n"
                "0-3s: 'Your AI content tool has a publishing problem.'\n"
                f"3-8s: Show the {product} plan: research, strategy, drafts, approval.\n"
                "8-18s: 'The publisher cannot run until a human approves the exact content hash.'\n"
                f"18-28s: 'Built for {audience} who need {objective} without brand risk.'\n"
                "28-35s: CTA — watch the full workflow."
                f"{feedback_line}"
            )
            title = "The publishing problem"
            cta = "Watch the workflow"
        elif platform == "youtube":
            body = (
                f"Title: Inside an autonomous marketing workflow (with a real human gate)\n\n"
                f"In this walkthrough we start with a brief for {audience} and show every step: competitor "
                "scan, strategy, calendar, platform-native drafts, approval rejection, revision and publishing.\n\n"
                "Chapters:\n00:00 The brief\n01:10 Research\n03:20 Strategy\n05:00 Drafts\n06:40 Rejection\n"
                "08:10 Re-approval\n09:00 Publishing and analytics\n\n"
                f"Objective: {objective}. {value}"
                f"{feedback_line}"
            )
            title = "Inside an autonomous marketing workflow"
            cta = "Subscribe for the next teardown"
        else:
            body = (
                f"# {positioning}\n\n"
                f"## Why now\n{objective}. {audience} are being asked to do more with the same headcount.\n\n"
                f"## The operating thesis\n{value}\n\n"
                "## What the workflow looks like\n"
                "1. Gather competitor and trend evidence with source URLs.\n"
                "2. Translate evidence into positioning, pillars and a calendar.\n"
                "3. Draft per platform in the brand voice.\n"
                "4. Pause for human approval. Reject → revise. Approve → publish.\n"
                "5. Capture feedback and store durable insights.\n\n"
                f"## Guardrails\n- No publishing without an approved content hash.\n- Approval expiry is enforced.\n"
                f"- Mock sources are labelled.\n\n## CTA\n{message}"
                f"{feedback_line}"
            )
            title = "Evidence-led marketing operations"
            cta = "Book a workflow review"
        return CopyDraft(
            platform=platform,
            title=title,
            body=body,
            hashtags=hashtags,
            cta=cta,
            image_prompt=f"Editorial, high-contrast product visual for {product}; avoid stock-photo clichés.",
            best_posting_time="Tue–Thu, 09:00–11:00 local",
        )

    # ----------------------------------------------------------------- research
    def _ResearchFindingsOutput(self, context: dict[str, Any]) -> ResearchFindingsOutput:
        task = context.get("task") or {}
        query = str(context.get("query") or "")
        sources = _source_refs(context, limit=10)
        snippets = []
        raw = context.get("_raw_sources") or context.get("tool_results") or []
        if isinstance(raw, dict):
            raw = list(raw.values())
        for source in sources:
            for result in raw:
                if not isinstance(result, dict):
                    continue
                for item in (result.get("results") or result.get("items") or []):
                    if isinstance(item, dict) and source.url == item.get("url"):
                        snippets.append(truncate(str(item.get("snippet") or item.get("description") or ""), 260))
        title = task.get("title") or "Research task"
        agent = task.get("agent") or "research"
        verified_sources = [s for s in sources if not s.is_mock]
        key_findings: list[Finding] = []
        for index, source in enumerate(sources[:4]):
            claim = (
                f"{source.title or 'Source'}: evidence relevant to {title.lower()}"
                if index == 0
                else f"{source.title or 'Additional source'} adds context on {task.get('key', 'the topic')}"
            )
            snippet = snippets[index] if index < len(snippets) else (
                f"The source addresses {query or title} and was retrieved during the {agent} pass."
            )
            key_findings.append(
                Finding(
                    claim=truncate(claim, 220),
                    detail=truncate(snippet or "No extractable body text; metadata only.", 600),
                    source_urls=[source.url],
                    confidence="verified" if not source.is_mock else "inferred",
                    category=agent,
                )
            )
        if not key_findings:
            key_findings.append(
                Finding(
                    claim=f"No external source was retrievable for {title}",
                    detail=(
                        "The tool layer returned no verifiable result. Treat this area as a coverage gap "
                        "and do not present it as fact."
                    ),
                    source_urls=[],
                    confidence="inferred",
                    category=agent,
                )
            )
        summary = (
            f"{title} produced {len(key_findings)} source-linked observation(s), "
            f"{len(verified_sources)} of them from non-mock sources. "
            + (snippets[0] if snippets else "Coverage is directional and should be validated before strategic use.")
        )
        return ResearchFindingsOutput(
            summary=truncate(summary, 700),
            key_findings=key_findings,
            new_research_questions=[
                f"Which recent primary sources change the picture on {task.get('key', 'this area')}?",
                "What evidence would falsify the current conclusion?",
            ],
            sources=sources,
            limitations=[
                "Snippets may be truncated; read the primary source before making investment decisions."
            ] if sources else ["No sources were available for this task."],
        )

    def _ReportOutput(self, context: dict[str, Any]) -> ReportOutput:
        query = str(context.get("query") or "Executive research request")
        findings = _finding_facts(context, limit=30)
        sources = _source_refs(context, limit=30)
        generated_at = context.get("generated_at") or datetime.now(UTC).isoformat()
        source_urls = [s.url for s in sources]

        verified_facts = [
            VerifiedFact(
                statement=truncate(str(f.get("claim") or ""), 300),
                source_urls=list(f.get("source_urls") or [])[:3],
            )
            for f in findings
            if str(f.get("confidence")) == "verified" and f.get("source_urls")
        ][:10]

        analysis_items: list[AnalysisSection] = []
        categories: dict[str, list[dict[str, Any]]] = {}
        for finding in findings:
            categories.setdefault(str(finding.get("category") or "general"), []).append(finding)
        for category, items in categories.items():
            bullets = "; ".join(truncate(str(i.get("claim")), 160) for i in items[:4])
            analysis_items.append(
                AnalysisSection(
                    heading=f"Implications — {category.replace('research.', '').replace('_', ' ').title()}",
                    body=(
                        f"Across {len(items)} observation(s), the pattern is: {bullets}. "
                        "This is AI-generated analysis layered on the retrieved evidence, not an additional "
                        "primary source."
                    ),
                    confidence="mixed" if verified_facts else "inferred",
                )
            )
        if not analysis_items:
            analysis_items.append(
                AnalysisSection(
                    heading="Coverage limitation",
                    body="No findings were produced, so no defensible synthesis is possible.",
                    confidence="inferred",
                )
            )

        title = f"Executive research brief: {truncate(query, 110)}"
        summary = (
            f"Research addressed: {query}. {len(findings)} findings from {len(sources)} collected sources "
            f"({len(verified_facts)} source-backed facts, the remainder clearly labelled analysis). "
            "The report prioritises decision-relevant signals over exhaustive coverage."
        )
        markdown_lines = [
            f"# {title}",
            "",
            f"> Generated {generated_at} · {len(sources)} sources · "
            f"{len(verified_facts)} verified facts · deterministic mock analysis",
            "",
            "## Executive summary",
            summary,
            "",
            "## Verified findings",
        ]
        if verified_facts:
            for index, fact in enumerate(verified_facts, 1):
                links = ", ".join(f"[source {i + 1}]({url})" for i, url in enumerate(fact.source_urls))
                markdown_lines.append(f"{index}. {fact.statement} — {links}")
        else:
            markdown_lines.append(
                "_No non-mock primary sources were collected. Treat all statements below as analysis._"
            )
        markdown_lines += ["", "## Strategic analysis"]
        for section in analysis_items:
            markdown_lines += [f"### {section.heading}", section.body, ""]
        markdown_lines += ["", "## Recommendations"]
        recommendations = [
            "Validate the top two findings against primary sources before committing budget.",
            "Treat mock-labelled sources as placeholders and re-run with a live search adapter.",
            "Assign an owner to close the coverage gaps listed below.",
        ]
        markdown_lines += [f"- {item}" for item in recommendations]
        limitations = [
            "AI-generated analysis is distinguishable from cited facts in this report.",
            "Source snippets can be stale or truncated; content hashes and timestamps are recorded.",
            "No paid analyst databases were queried.",
        ]
        markdown_lines += ["", "## Limitations"] + [f"- {item}" for item in limitations]
        markdown_lines += ["", "## Sources"]
        if sources:
            for index, source in enumerate(sources, 1):
                mock_tag = " _(mock)_" if source.is_mock else ""
                markdown_lines.append(f"{index}. [{source.title or source.url}]({source.url}) — {source.source_type}{mock_tag}")
        else:
            markdown_lines.append("_No sources collected._")
        return ReportOutput(
            title=title,
            executive_summary=summary,
            verified_facts=verified_facts,
            analysis=analysis_items,
            key_findings=[truncate(str(f.get("claim")), 240) for f in findings[:8]],
            recommendations=recommendations,
            limitations=limitations,
            sources=sources,
            report_markdown="\n".join(markdown_lines),
        )

    # ---------------------------------------------------------------- analytics
    def _AnalyticsOutput(self, context: dict[str, Any]) -> AnalyticsOutput:
        platforms = _platforms(context) or ["linkedin"]
        workflow_id = str(context.get("workflow_id") or "demo")
        metrics: list[AnalyticsPlatformMetric] = []
        for platform in platforms:
            rng = random.Random(_hash_int(workflow_id + platform, 10_000))
            impressions = rng.randint(4200, 26000)
            engagements = int(impressions * rng.uniform(0.035, 0.082))
            clicks = int(engagements * rng.uniform(0.12, 0.28))
            conversions = int(clicks * rng.uniform(0.04, 0.11))
            metrics.append(
                AnalyticsPlatformMetric(
                    platform=platform,
                    impressions=impressions,
                    engagements=engagements,
                    clicks=clicks,
                    conversions=conversions,
                    engagement_rate=round(engagements / impressions * 100, 2),
                )
            )
        return AnalyticsOutput(
            summary=(
                "Mock analytics adapter: engagement is within a plausible band for the selected platforms, "
                "but these numbers are synthetic. Connect platform credentials to replace them."
            ),
            platform_metrics=metrics,
            insights=[
                "Practitioner POV posts outperform announcement-style posts on save/share ratio.",
                "Drafts with one explicit CTA show less comment ambiguity than multi-CTA variants.",
                "Approval latency is the largest controllable delay in the current workflow.",
            ],
            next_actions=[
                "Replace the mock analytics adapter with the platform insight API.",
                "Run a two-week cadence test on the strongest pillar.",
                "Store the winning message angle as durable brand memory.",
            ],
            confidence="mock",
        )

    def _LlmProbeOutput(self, context: dict[str, Any]) -> LlmProbeOutput:
        return LlmProbeOutput(status="ok", reply="ready")
