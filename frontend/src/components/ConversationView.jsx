export default function ConversationView({
  details,
  onTakeover,
  onRelease,
  onSendReply,
}) {
  if (!details) return null;

  const { conversation, messages, timeline } = details;
  const isHuman = conversation.owner_mode === "HUMAN";

  return (
    <section className="detail-panel">
      <div className="detail-heading">
        <div>
          <div className="detail-title-row">
            <h2>{conversation.awb}</h2>
            <span className={`badge ${isHuman ? "badge-human" : "badge-ai"}`}>
              {conversation.owner_mode}
            </span>
            <span className="badge">{conversation.state}</span>
          </div>
          <p className="muted-text">
            Language: {(conversation.language || "en").toUpperCase()}
            {conversation.assigned_agent_id
              ? ` · Agent: ${conversation.assigned_agent_id}`
              : ""}
          </p>
        </div>

        <div className="action-buttons">
          <button onClick={onTakeover} disabled={isHuman}>
            Take over
          </button>
          <button
            className="btn-secondary"
            onClick={onRelease}
            disabled={!isHuman}
          >
            Release to AI
          </button>
        </div>
      </div>

      <div className="detail-columns">
        <div>
          <h3>Conversation history</h3>
          <div className="history-list">
            {messages.map((message, index) => {
              const isInbound = message.direction === "INBOUND";
              return (
                <div
                  className={`history-message ${isInbound ? "inbound" : "outbound"}`}
                  key={message.id || index}
                >
                  <div className="history-meta">
                    <strong>{isInbound ? "Customer" : "Agent"}</strong>
                    <small>
                      {message.created_at
                        ? new Date(message.created_at).toLocaleString()
                        : ""}
                    </small>
                  </div>
                  <p>{message.text}</p>
                </div>
              );
            })}
          </div>

          {isHuman && (
            <form
              className="ops-reply-form"
              onSubmit={(event) => {
                event.preventDefault();
                const value = event.currentTarget.reply.value.trim();
                if (value) onSendReply(value);
                event.currentTarget.reset();
              }}
            >
              <textarea
                name="reply"
                rows={3}
                placeholder="Write an operations reply to the customer..."
                maxLength={2000}
                required
              />
              <button type="submit">Send human reply</button>
            </form>
          )}
        </div>

        <div>
          <h3>Shipment timeline</h3>
          <div className="timeline-list">
            {timeline.map((event, index) => (
              <article className="timeline-entry" key={event.id || index}>
                <div className="history-meta">
                  <strong>{event.event_type}</strong>
                  <small>
                    {event.created_at
                      ? new Date(event.created_at).toLocaleString()
                      : ""}
                  </small>
                </div>
                <p className="muted-text">Actor: {event.actor}</p>
              </article>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
