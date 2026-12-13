export const AGENT_LABELS = {
  planner: "Planner",
  strategist: "Strategist",
  trend_watcher: "Trend Watcher",
  copywriter: "Copywriter",
  publisher: "Publisher",
  analyst: "Analyst",
  approval_gate: "Approval Gate",
  "research.competitor": "Competitor Analyst",
  "research.ecosystem": "Ecosystem Scout",
  "research.framework": "Framework Analyst",
  "research.partner": "Partner Scout",
  "research.synthesizer": "Report Writer",
  synthesizer: "Report Writer",
};

export function agentLabel(code) {
  if (!code) return "System";
  return AGENT_LABELS[code] || code.replace(/[_.]/g, " ");
}

export const WORKFLOW_STATUS = {
  pending: { label: "Queued", tone: "slate" },
  running: { label: "Running", tone: "mint" },
  awaiting_approval: { label: "Needs approval", tone: "amber" },
  completed: { label: "Completed", tone: "mint" },
  failed: { label: "Failed", tone: "rose" },
  blocked: { label: "Blocked", tone: "rose" },
  approval_expired: { label: "Approval expired", tone: "rose" },
  cancelled: { label: "Cancelled", tone: "slate" },
  revision: { label: "In revision", tone: "amber" },
};

export const APPROVAL_STATUS = {
  pending: { label: "Pending", tone: "amber" },
  approved: { label: "Approved", tone: "mint" },
  rejected: { label: "Rejected", tone: "rose" },
  expired: { label: "Expired", tone: "slate" },
};

export const TASK_STATUS = {
  pending: { label: "Queued", tone: "slate" },
  in_progress: { label: "In progress", tone: "mint" },
  running: { label: "Running", tone: "mint" },
  completed: { label: "Done", tone: "mint" },
  failed: { label: "Failed", tone: "rose" },
  skipped: { label: "Skipped", tone: "slate" },
};

export const PLATFORMS = [
  { id: "linkedin", label: "LinkedIn" },
  { id: "x", label: "X / Twitter" },
  { id: "instagram", label: "Instagram" },
  { id: "facebook", label: "Facebook" },
  { id: "tiktok", label: "TikTok" },
  { id: "youtube", label: "YouTube" },
  { id: "blog", label: "Blog" },
];

export const MARKETING_PIPELINE = [
  { key: "planner", label: "Plan" },
  { key: "trend_watcher", label: "Research" },
  { key: "strategist", label: "Strategy" },
  { key: "copywriter", label: "Copy" },
  { key: "approval_gate", label: "Approval" },
  { key: "publisher", label: "Publish" },
  { key: "analyst", label: "Learn" },
];

export const RESEARCH_PIPELINE = [
  { key: "planner", label: "Plan" },
  { key: "research.competitor", label: "Competitors" },
  { key: "research.ecosystem", label: "Ecosystem" },
  { key: "research.framework", label: "Frameworks" },
  { key: "research.partner", label: "Partners" },
  { key: "research.synthesizer", label: "Synthesis" },
];

export const EVENT_STYLES = {
  "workflow.started": "mint",
  "workflow.completed": "mint",
  "workflow.failed": "rose",
  "workflow.blocked": "rose",
  "workflow.cancelled": "slate",
  "task.started": "blue",
  "task.completed": "mint",
  "task.failed": "rose",
  "tool.started": "blue",
  "tool.completed": "mint",
  "tool.failed": "rose",
  "agent.message": "slate",
  "agent.thought": "slate",
  "approval.required": "amber",
  "approval.resolved": "mint",
  "approval.expired": "rose",
  "publication.created": "mint",
  "publication.failed": "rose",
  "memory.stored": "violet",
  "plan.updated": "blue",
};

export function eventTone(type) {
  return EVENT_STYLES[type] || "slate";
}
