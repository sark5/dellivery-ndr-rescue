export default function MetricCard({ title, value, description }) {
  return (
    <article className="metric-card">
      <p>{title}</p>
      <h2>{value ?? "—"}</h2>
      {description && <span>{description}</span>}
    </article>
  );
}
