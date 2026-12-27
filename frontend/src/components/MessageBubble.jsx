export default function MessageBubble({ message }) {
  const type = message.type === "customer" ? "customer" : "agent";

  return (
    <div className={`message-row ${type}`}>
      <div className={`message-bubble ${type}`}>
        {message.text}
        <span className="message-time">{message.time || ""}</span>
      </div>
    </div>
  );
}
