import { apiRequest } from "./client";

export function getMetrics(token) {
  return apiRequest("/api/ops/metrics", { opsToken: token });
}

export function getNDRs(token, filters = {}) {
  const params = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      params.set(key, String(value));
    }
  });
  return apiRequest(`/api/ops/ndrs?${params}`, { opsToken: token });
}

export function getConversation(token, id) {
  return apiRequest(`/api/ops/conversations/${encodeURIComponent(id)}`, {
    opsToken: token,
  });
}

export function takeoverConversation(token, id, agentId) {
  return apiRequest(
    `/api/ops/conversations/${encodeURIComponent(id)}/takeover`,
    {
      method: "POST",
      opsToken: token,
      body: { agent_id: agentId },
    }
  );
}

export function releaseConversation(token, id) {
  return apiRequest(
    `/api/ops/conversations/${encodeURIComponent(id)}/release`,
    {
      method: "POST",
      opsToken: token,
      body: {},
    }
  );
}

export function sendHumanMessage(token, id, text) {
  return apiRequest(
    `/api/ops/conversations/${encodeURIComponent(id)}/messages`,
    {
      method: "POST",
      opsToken: token,
      body: { text },
    }
  );
}
