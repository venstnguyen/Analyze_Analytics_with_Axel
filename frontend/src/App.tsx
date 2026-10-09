import { useState } from "react";
import type { FormEvent } from "react";
import { streamMandate } from "./api";
import type { AnalysisEvent } from "./api";

const starterMandate = "Find technology stocks with low debt and assess their latest filing risks.";

function formatValue(value: unknown): string {
  if (typeof value === "number") return value.toFixed(2);
  return String(value);
}

function EvidenceCard({ event, index }: { event: AnalysisEvent; index: number }) {
  const rows = event.rows ?? [];
  return (
    <article className="evidence-card" id={`source-${index}`}>
      <div className="evidence-heading">
        <span className="source-mark">↗</span>
        <div>
          <p className="eyebrow">Source {String(index + 1).padStart(2, "0")}</p>
          <h3>{event.tool ?? event.source ?? "Tool result"}</h3>
        </div>
      </div>
      <p className="source-name">{event.source ?? "agent tool"}</p>
      <p className="source-content">{event.content}</p>
      {rows.length > 0 && (
        <div className="row-list">
          {rows.map((row, rowIndex) => (
            <a className="data-row" href={`#source-${index}-row-${rowIndex}`} key={rowIndex} id={`source-${index}-row-${rowIndex}`}>
              <strong>{String(row.ticker ?? row.company ?? `Row ${rowIndex + 1}`)}</strong>
              <span>{Object.entries(row).filter(([key]) => !["ticker", "company"].includes(key)).map(([key, value]) => `${key.replaceAll("_", " ")}: ${formatValue(value)}`).join(" · ")}</span>
            </a>
          ))}
        </div>
      )}
    </article>
  );
}

function App() {
  const [mandate, setMandate] = useState(starterMandate);
  const [events, setEvents] = useState<AnalysisEvent[]>([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (mandate.trim().length < 10 || running) return;
    setEvents([]);
    setError(null);
    setRunning(true);
    try {
      for await (const update of streamMandate(mandate)) {
        setEvents((current) => [...current, update]);
        if (update.type === "error") setError(update.content);
      }
    } catch (streamError) {
      setError(streamError instanceof Error ? streamError.message : "The analyst stream ended unexpectedly.");
    } finally {
      setRunning(false);
    }
  }

  const toolEvents = events.filter((event) => event.type === "tool");
  const finalEvent = [...events].reverse().find((event) => event.type === "final");

  return (
    <main className="shell">
      <header className="topbar">
        <a className="brand" href="/">AXEL <span>/</span> ANALYST</a>
        <div className="status"><span className={`status-dot ${running ? "live" : ""}`} /> {running ? "Live analysis" : "Ready"}</div>
      </header>

      <section className="hero">
        <div className="hero-copy">
          <p className="kicker">Investment intelligence / 03</p>
          <h1>Make the mandate<br /><em>traceable.</em></h1>
          <p className="intro">Ask Axel to screen the market, inspect filings, and show the evidence behind every conclusion as it happens.</p>
        </div>
        <div className="hero-note"><span>01</span><p>Every tool call<br />stays in view.</p></div>
      </section>

      <form className="mandate-form" onSubmit={handleSubmit}>
        <label htmlFor="mandate">Your mandate</label>
        <textarea id="mandate" value={mandate} onChange={(event) => setMandate(event.target.value)} disabled={running} />
        <div className="form-footer"><span>Natural language · max 4,000 characters</span><button type="submit" disabled={running || mandate.trim().length < 10}>{running ? "Analyzing..." : "Run analysis ↗"}</button></div>
      </form>

      {error && <div className="error-banner">{error}</div>}

      <section className="workspace-grid">
        <div className="stream-panel">
          <div className="section-heading"><div><p className="eyebrow">Live trace</p><h2>Agent activity</h2></div><span className="event-count">{events.length} events</span></div>
          <div className="timeline">
            {events.length === 0 ? <div className="empty-state"><span>◌</span><p>Submit a mandate to watch the analyst reason through its sources.</p></div> : events.map((event, index) => (
              <div className={`timeline-item ${event.type}`} key={`${event.type}-${index}`}>
                <span className="timeline-marker">{event.type === "tool" ? "↗" : event.type === "final" ? "✦" : "·"}</span>
                <div className="timeline-body"><div className="timeline-meta"><strong>{event.title}</strong><span>{event.type}</span></div><p>{event.content}</p>{event.type === "tool" && <a href={`#source-${toolEvents.indexOf(event)}`}>View source rows →</a>}</div>
              </div>
            ))}
          </div>
        </div>

        <aside className="evidence-panel">
          <div className="section-heading"><div><p className="eyebrow">Evidence ledger</p><h2>What shaped it</h2></div><span className="lock">● linked</span></div>
          {finalEvent && <div className="answer-card"><p className="eyebrow">Synthesized response</p><p>{finalEvent.content}</p><div className="citation-list">{toolEvents.map((event, index) => <a href={`#source-${index}`} key={index}>[{index + 1}] {event.tool ?? event.source}</a>)}</div></div>}
          <div className="evidence-list">{toolEvents.length === 0 ? <p className="empty-evidence">Tool results will appear here as the agent queries them.</p> : toolEvents.map((event, index) => <EvidenceCard event={event} index={index} key={`${event.tool}-${index}`} />)}</div>
        </aside>
      </section>
    </main>
  );
}

export default App;