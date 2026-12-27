import { useCallback, useState } from "react";
import {
  getMetrics,
  getNDRs,
  getConversation,
  takeoverConversation,
  releaseConversation,
  sendHumanMessage,
} from "../api/opsApi";
import MetricCard from "../components/MetricCard";
import NDRTable from "../components/NDRTable";
import ConversationView from "../components/ConversationView";

export default function OpsDashboard() {
  const [token, setToken] = useState("");
  const [metrics, setMetrics] = useState(null);
  const [items, setItems] = useState([]);
  const [details, setDetails] = useState(null);
  const [filters, setFilters] = useState({
    awb: "",
    status: "",
    reason: "",
    language: "",
    owner_mode: "",
  });
  const [page, setPage] = useState(1);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [agentId, setAgentId] = useState("");

  const refresh = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      const [metricData, ndrData] = await Promise.all([
        getMetrics(token),
        getNDRs(token, { ...filters, page, per_page: 25 }),
      ]);
      setMetrics(metricData);
      setItems(ndrData.items);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [token, filters, page]);

  async function selectConversation(item) {
    try {
      const result = await getConversation(token, item.conversation_id);
      setDetails(result);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleTakeover() {
    if (!agentId.trim() || !details) {
      setError("Enter an operations agent ID.");
      return;
    }
    try {
      await takeoverConversation(token, details.conversation.id, agentId);
      await selectConversation({ conversation_id: details.conversation.id });
      await refresh();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleRelease() {
    if (!details) return;
    try {
      await releaseConversation(token, details.conversation.id);
      await selectConversation({ conversation_id: details.conversation.id });
      await refresh();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleHumanReply(text) {
    if (!details) return;
    try {
      await sendHumanMessage(token, details.conversation.id, text);
      await selectConversation({ conversation_id: details.conversation.id });
    } catch (err) {
      setError(err.message);
    }
  }

  function updateFilter(key, value) {
    setFilters((old) => ({ ...old, [key]: value }));
    setPage(1);
  }

  return (
    <main className="dashboard">
      <header className="dashboard-header">
        <div>
          <h1>Dellivery Operations</h1>
          <p>NDR management and customer rescue console</p>
        </div>
        <button onClick={refresh} disabled={loading}>
          {loading ? "Refreshing..." : "Refresh"}
        </button>
      </header>

      <section className="auth-panel">
        <input
          type="password"
          autoComplete="off"
          placeholder="Operations access token"
          value={token}
          onChange={(event) => setToken(event.target.value)}
        />
        <input
          placeholder="Your agent ID"
          value={agentId}
          onChange={(event) => setAgentId(event.target.value)}
        />
        <button onClick={refresh}>Connect</button>
      </section>

      {error && <p className="error">{error}</p>}

      {metrics && (
        <section className="metrics-grid">
          <MetricCard title="Total NDRs" value={metrics.total_ndrs} />
          <MetricCard title="Contacted" value={metrics.contacted} />
          <MetricCard title="Resolved" value={metrics.resolved} />
          <MetricCard
            title="Verified rescued"
            value={`${metrics.rescued_pct}%`}
          />
          <MetricCard
            title="Avg time to resolve"
            value={`${metrics.avg_time_to_resolve_minutes ?? 0} min`}
          />
        </section>
      )}

      <section className="panel">
        <h2>NDR Queue</h2>
        <div className="filter-grid">
          <input
            placeholder="Search AWB"
            value={filters.awb}
            onChange={(e) => updateFilter("awb", e.target.value)}
          />
          <select
            value={filters.status}
            onChange={(e) => updateFilter("status", e.target.value)}
          >
            <option value="">All statuses</option>
            <option value="open">Open</option>
            <option value="closed">Closed</option>
          </select>
          <select
            value={filters.language}
            onChange={(e) => updateFilter("language", e.target.value)}
          >
            <option value="">All languages</option>
            <option value="en">English</option>
            <option value="hi">Hindi</option>
            <option value="hinglish">Hinglish</option>
            <option value="ta">Tamil</option>
          </select>
          <select
            value={filters.owner_mode}
            onChange={(e) => updateFilter("owner_mode", e.target.value)}
          >
            <option value="">All owners</option>
            <option value="AI">AI</option>
            <option value="HUMAN">Human</option>
          </select>
          <input
            placeholder="Reason code"
            value={filters.reason}
            onChange={(e) => updateFilter("reason", e.target.value)}
          />
        </div>

        <button onClick={refresh}>Apply filters</button>

        <NDRTable
          items={items}
          selectedConversationId={details?.conversation?.id}
          onSelect={selectConversation}
        />

        <div className="pagination">
          <button
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
          >
            Previous
          </button>
          <span>Page {page}</span>
          <button
            disabled={items.length < 25}
            onClick={() => setPage((p) => p + 1)}
          >
            Next
          </button>
        </div>
      </section>

      <ConversationView
        details={details}
        onTakeover={handleTakeover}
        onRelease={handleRelease}
        onSendReply={handleHumanReply}
      />
    </main>
  );
}
