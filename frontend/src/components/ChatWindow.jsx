import { useEffect, useRef, useState } from "react";
import MessageBubble from "./MessageBubble";

const QUICK_REPLIES = [
  "Reschedule tomorrow morning",
  "Change address",
  "I want prepaid",
  "STOP",
];

export default function ChatWindow({
  messages,
  onSend,
  onReset,
  loading,
  state,
  ownerMode,
}) {
  const [text, setText] = useState("");
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  function handleSubmit(event) {
    event.preventDefault();
    const value = text.trim();
    if (!value || loading) return;
    onSend(value);
    setText("");
  }

  return (
    <section className="chat-window">
      <div className="chat-heading">
        <div className="chat-heading-left">
          <div className="chat-avatar">D</div>
          <div>
            <h3>Dellivery Support</h3>
            <span className="chat-subtitle">
              {ownerMode === "HUMAN" ? "Human Agent Connected" : "AI Delivery Assistant"}
              {state ? ` · ${state}` : ""}
            </span>
          </div>
        </div>
        {onReset && (
          <button
            type="button"
            className="btn-ghost-light"
            onClick={onReset}
          >
            New chat
          </button>
        )}
      </div>

      <div className="chat-messages">
        {messages.map((message) => (
          <MessageBubble key={message.id} message={message} />
        ))}
        {loading && (
          <div className="typing-indicator">Processing your message...</div>
        )}
        <div ref={endRef} />
      </div>

      <div className="quick-replies">
        {QUICK_REPLIES.map((item) => (
          <button
            key={item}
            type="button"
            className="chip-btn"
            disabled={loading}
            onClick={() => onSend(item)}
          >
            {item}
          </button>
        ))}
      </div>

      <form className="chat-input-area" onSubmit={handleSubmit}>
        <input
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder="Type your message..."
          maxLength={5000}
          disabled={loading}
        />
        <button type="submit" disabled={loading || !text.trim()}>
          Send
        </button>
      </form>
    </section>
  );
}
