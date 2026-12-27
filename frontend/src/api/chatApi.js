import { apiRequest } from "./client";

const SESSION_KEY_PREFIX = "ndr_customer_session:";

export function saveCustomerToken(conversationId, token) {
  sessionStorage.setItem(`${SESSION_KEY_PREFIX}${conversationId}`, token);
}

export function getCustomerToken(conversationId) {
  return sessionStorage.getItem(`${SESSION_KEY_PREFIX}${conversationId}`);
}

export function clearCustomerToken(conversationId) {
  sessionStorage.removeItem(`${SESSION_KEY_PREFIX}${conversationId}`);
}

export function startConversation(awb, tmsApiKey) {
  return apiRequest("/api/chat/conversations", {
    method: "POST",
    body: { awb, tms_api_key: tmsApiKey },
  });
}

export function sendCustomerMessage(conversationId, text) {
  const token = getCustomerToken(conversationId);
  return apiRequest(
    `/api/chat/conversations/${encodeURIComponent(conversationId)}/messages`,
    {
      method: "POST",
      body: { text },
      headers: token ? { "X-Customer-Token": token } : undefined,
    }
  );
}

export function fetchCustomerMessages(conversationId) {
  const token = getCustomerToken(conversationId);
  return apiRequest(
    `/api/chat/conversations/${encodeURIComponent(conversationId)}/messages`,
    {
      method: "GET",
      headers: token ? { "X-Customer-Token": token } : undefined,
    }
  );
}
