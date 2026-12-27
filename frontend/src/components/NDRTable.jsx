export default function NDRTable({ items, selectedConversationId, onSelect }) {
  return (
    <div className="table-wrapper">
      <table>
        <thead>
          <tr>
            <th>AWB</th>
            <th>Reason</th>
            <th>Attempt</th>
            <th>Language</th>
            <th>State</th>
            <th>Owner</th>
            <th>Action</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => {
            const isSelected =
              selectedConversationId &&
              item.conversation_id === selectedConversationId;
            const ownerClass =
              item.owner_mode === "HUMAN"
                ? "badge badge-human"
                : item.owner_mode === "AI"
                ? "badge badge-ai"
                : "badge";
            const stateClass =
              item.conversation_state === "RESOLVED"
                ? "badge badge-success"
                : item.conversation_state === "HUMAN_TAKEOVER"
                ? "badge badge-human"
                : "badge";

            return (
              <tr
                key={`${item.awb}-${item.ndr_id}`}
                className={isSelected ? "selected-row" : ""}
              >
                <td className="mono">{item.awb}</td>
                <td>{item.reason_code}</td>
                <td>#{item.attempt_no}</td>
                <td>{(item.language || "—").toUpperCase()}</td>
                <td>
                  <span className={stateClass}>
                    {item.conversation_state || "—"}
                  </span>
                </td>
                <td>
                  <span className={ownerClass}>{item.owner_mode || "—"}</span>
                </td>
                <td>
                  <button
                    className="btn-sm"
                    onClick={() => onSelect(item)}
                    disabled={!item.conversation_id}
                  >
                    {isSelected ? "Viewing" : "View"}
                  </button>
                </td>
              </tr>
            );
          })}
          {items.length === 0 && (
            <tr>
              <td colSpan="7" className="empty-cell">
                No NDR records found.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
