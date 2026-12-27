import { BrowserRouter, Routes, Route, NavLink, Link } from "react-router-dom";
import CustomerChat from "./pages/CustomerChat";
import OpsDashboard from "./pages/OpsDashboard";

function Navbar() {
  return (
    <header className="topbar">
      <div className="topbar-inner">
        <Link to="/" className="brand">
          <span className="brand-mark">D</span>
          <div>
            <strong>Dellivery</strong>
            <small>NDR Rescue</small>
          </div>
        </Link>

        <nav className="topbar-nav">
          <NavLink to="/" end>
            Overview
          </NavLink>
          <NavLink to="/customer-chat">Customer Chat</NavLink>
          <NavLink to="/ops">Operations Console</NavLink>
        </nav>
      </div>
    </header>
  );
}

function Home() {
  return (
    <main className="home-page">
      <section className="hero-card">
        <span className="hero-pill">Hybrid AI + Deterministic Orchestration</span>
        <h1>Dellivery NDR Rescue</h1>
        <p>
          Automated multilingual delivery recovery with policy guardrails,
          idempotent TMS write-backs, and live human operations takeover.
        </p>
        <div className="home-links">
          <Link to="/customer-chat" className="btn-primary">
            Open Customer Chat
          </Link>
          <Link to="/ops" className="btn-secondary">
            Open Operations Console
          </Link>
        </div>
      </section>

      <section className="feature-grid">
        <article className="feature-card">
          <h3>Multilingual AI Agent</h3>
          <p>
            Handles English, Hindi, Hinglish, and Tamil with strict
            confirmation before any TMS mutation.
          </p>
        </article>
        <article className="feature-card">
          <h3>Idempotent Write-backs</h3>
          <p>
            Encrypted outbox intents, read-after-timeout reconciliation, and
            pincode serviceability checks.
          </p>
        </article>
        <article className="feature-card">
          <h3>Live Ops Takeover</h3>
          <p>
            Atomic human takeover/release, full shipment event timelines, and
            verified delivery metrics.
          </p>
        </article>
      </section>
    </main>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <Navbar />
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/customer-chat" element={<CustomerChat />} />
        <Route path="/ops" element={<OpsDashboard />} />
        <Route
          path="*"
          element={
            <main className="home-page">
              <h1>404 — Page not found</h1>
            </main>
          }
        />
      </Routes>
    </BrowserRouter>
  );
}
