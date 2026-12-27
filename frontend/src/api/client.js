const BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/+$/, "");

export async function apiRequest(
  path,
  { method = "GET", body, opsToken, headers: customHeaders, signal } = {}
) {
  const headers = { ...(customHeaders || {}) };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (opsToken) {
    headers["X-Ops-Token"] = opsToken;
  }

  const response = await fetch(`${BASE_URL}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  });

  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(data?.detail || `API error: ${response.status}`);
  }
  return data;
}
