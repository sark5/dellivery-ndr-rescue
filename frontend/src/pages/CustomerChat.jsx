import { useEffect, useState } from "react";
import ChatWindow from "../components/ChatWindow";
import {
  clearCustomerToken,
  fetchCustomerMessages,
  saveCustomerToken,
  sendCustomerMessage,
  startConversation,
} from "../api/chatApi";

const TERMINAL_STATES = new Set([
  "CLOSED_RTO",
  "OPTED_OUT",
  "CLOSED_ABUSE",
  "EXPIRED_NO_REPLY",
]);

export default function CustomerChat() {
  const [awb, setAwb] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [conversationId, setConversationId] = useState(null);
  const [chatState, setChatState] = useState("INITIATED");
  const [ownerMode, setOwnerMode] = useState("AI");
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  function addMessage(type, text) {
    setMessages((previous) => [
      ...previous,
      {
        id: crypto.randomUUID(),
        type,
        text,
        time: new Date().toLocaleTimeString(),
      },
    ]);
  }

  useEffect(() => {
    if (!conversationId || TERMINAL_STATES.has(chatState)) return undefined;

    let active = true;
    const timer = setInterval(async () => {
      try {
        const data = await fetchCustomerMessages(conversationId);
        if (!active || !Array.isArray(data.messages)) return;
        const nextState = data.state || "INITIATED";
        setChatState(nextState);
        setOwnerMode(data.owner_mode || "AI");
        setMessages(
          data.messages.map((m) => ({
            id: m.id,
            type: m.direction === "INBOUND" ? "customer" : "agent",
            text: m.text,
            time: m.created_at ? new Date(m.created_at).toLocaleTimeString() : "",
          }))
        );
        if (TERMINAL_STATES.has(nextState)) {
          clearInterval(timer);
        }
      } catch (err) {
        if (active) {
          const msg = String(err.message).toLowerCase();
          if (msg.includes("401") || msg.includes("revoked") || msg.includes("expired") || msg.includes("invalid")) {
            clearCustomerToken(conversationId);
            clearInterval(timer);
          }
        }
      }
    }, 3000);

    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [conversationId, chatState]);

  async function handleStart(event) {
    event.preventDefault();
    if (!awb.trim() || !apiKey.trim()) {
      setError("Enter AWB and sandbox API key.");
      return;
    }

    setLoading(true);
    setError("");
    try {
      const result = await startConversation(awb.trim(), apiKey.trim());
      saveCustomerToken(result.conversation_id, result.session_token);
      setConversationId(result.conversation_id);
      setChatState(result.state || "INITIATED");
      setOwnerMode(result.owner_mode || "AI");
      setMessages(
        result.messages.map((message, index) => ({
          id: `initial-${index}`,
          type: "agent",
          text: message.text,
          time: new Date().toLocaleTimeString(),
        }))
      );
      setApiKey("");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleSend(text) {
    if (!conversationId) return;
    addMessage("customer", text);
    setLoading(true);
    setError("");
    try {
      const result = await sendCustomerMessage(conversationId, text);
      if (result.state) setChatState(result.state);
      if (result.owner_mode) setOwnerMode(result.owner_mode);
      result.messages.forEach((message) => {
        addMessage("agent", message.text);
      });
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  function handleReset() {
    if (conversationId) clearCustomerToken(conversationId);
    setConversationId(null);
    setMessages([]);
    setError("");
  }

  return (
    <main className="customer-page">
      {!conversationId ? (
        <form className="start-card" onSubmit={handleStart}>
          <span className="hero-pill">Sandbox Simulator</span>
          <h1>Dellivery Support</h1>
          <p className="muted-text">
            Start a secure customer session for an open NDR shipment.
          </p>

          <label>Test shipment AWB</label>
          <input
            value={awb}
            onChange={(e) => setAwb(e.target.value)}
            placeholder="e.g. AWB100200"
          />

          <label>Sandbox API key</label>
          <input
            type="password"
            autoComplete="off"
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
            placeholder="Enter sandbox TMS key"
          />

          <button disabled={loading}>
            {loading ? "Starting..." : "Start conversation"}
          </button>

          {error && <p className="error">{error}</p>}
        </form>
      ) : (
        <div className="chat-container">
          <ChatWindow
            messages={messages}
            onSend={handleSend}
            onReset={handleReset}
            loading={loading}
            state={chatState}
            ownerMode={ownerMode}
          />
          {error && <p className="error">{error}</p>}
        </div>
      )}
    </main>
  );
}
