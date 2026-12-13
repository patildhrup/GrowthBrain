import axios from "axios";

export const API_BASE = (
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api"
).replace(/\/+$/, "");

export const api = axios.create({
  baseURL: API_BASE,
  timeout: 60000,
  headers: { "Content-Type": "application/json" },
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const detail =
      error?.response?.data?.detail ||
      error?.response?.data?.message ||
      error?.message ||
      "Request failed";
    error.friendlyMessage =
      typeof detail === "string" ? detail : JSON.stringify(detail);
    return Promise.reject(error);
  },
);

export function streamUrl(workflowId) {
  return `${API_BASE}/workflows/${workflowId}/stream`;
}

export const endpoints = {
  health: () => api.get("/health").then((r) => r.data),
  providers: () => api.get("/health/providers").then((r) => r.data),
  dashboard: () => api.get("/dashboard").then((r) => r.data),
  runtime: () => api.get("/dashboard/runtime").then((r) => r.data),

  workflows: (params = {}) =>
    api.get("/workflows", { params }).then((r) => r.data),
  workflow: (id) => api.get(`/workflows/${id}`).then((r) => r.data),
  workflowBundle: (id) =>
    api.get(`/workflows/${id}/bundle`).then((r) => r.data),
  workflowEvents: (id, params = {}) =>
    api.get(`/workflows/${id}/events`, { params }).then((r) => r.data),
  cancelWorkflow: (id) =>
    api.post(`/workflows/${id}/cancel`).then((r) => r.data),

  startMarketing: (payload) =>
    api.post("/marketing/start", payload).then((r) => r.data),
  startResearch: (payload) =>
    api.post("/research/start", payload).then((r) => r.data),
  researchHistory: (params = {}) =>
    api.get("/research/history", { params }).then((r) => r.data),
  researchReport: (workflowId) =>
    api.get(`/research/reports/${workflowId}`).then((r) => r.data),

  approvals: (params = {}) =>
    api.get("/approvals", { params }).then((r) => r.data),
  approval: (id) => api.get(`/approvals/${id}`).then((r) => r.data),
  decideApproval: (id, payload) =>
    api.post(`/approvals/${id}/decision`, payload).then((r) => r.data),

  campaigns: () => api.get("/campaigns").then((r) => r.data),
  campaign: (id) => api.get(`/campaigns/${id}`).then((r) => r.data),

  llmSettings: () => api.get("/settings/llm").then((r) => r.data),
  updateLlm: (payload) =>
    api.put("/settings/llm", payload).then((r) => r.data),
  testLlm: (payload = {}) =>
    api.post("/settings/llm/test", payload).then((r) => r.data),
  agents: () => api.get("/settings/agents").then((r) => r.data),
  tools: () => api.get("/settings/tools").then((r) => r.data),
  settingsRuntime: () => api.get("/settings/runtime").then((r) => r.data),
};
