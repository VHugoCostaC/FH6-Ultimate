import { useEffect, useState } from "react";
import { api, formatBytes, type IssuesPage, type Meta, type Run, type Severity } from "./api";

// Phase 1 screen: provenance and validation status of the local data. Car, upgrade and build screens arrive
// with Phases 2-5; this app deliberately shows nothing it cannot back with data.

export function App() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<number | null>(null);

  useEffect(() => {
    api
      .meta()
      .then((m) => {
        setMeta(m);
        const firstValidation = m.runs.find((r) => r.kind === "validate");
        setSelected(firstValidation?.id ?? null);
      })
      .catch((e: unknown) => setError(String(e)));
  }, []);

  return (
    <div className="shell">
      <header className="top">
        <span className="brand">FH6 ULTIMATE</span>
        <nav>
          <span className="nav-item active">Data status</span>
          <span className="nav-item disabled" title="Phase 2">Vehicles</span>
          <span className="nav-item disabled" title="Phase 3">Upgrades</span>
          <span className="nav-item disabled" title="Phase 4">Build calculator</span>
        </nav>
        {meta && <span className="muted">v{meta.version}</span>}
      </header>
      <main>
        {error && (
          <div className="panel error">
            Cannot reach the local API ({error}). Start it with <code>fh6 serve</code>.
          </div>
        )}
        {meta && <DataStatus meta={meta} selected={selected} onSelect={setSelected} />}
      </main>
    </div>
  );
}

function DataStatus({
  meta,
  selected,
  onSelect,
}: {
  meta: Meta;
  selected: number | null;
  onSelect: (id: number) => void;
}) {
  if (!meta.database_present || meta.runs.length === 0) {
    return (
      <div className="panel">
        <h2>No data yet</h2>
        <p>
          Run <code>fh6 data fetch</code> to download the source file into <code>{meta.data_dir}</code> and
          validate it.
        </p>
      </div>
    );
  }
  return (
    <>
      <section className="panel">
        <h2>Source runs</h2>
        <table className="grid">
          <thead>
            <tr>
              <th>#</th>
              <th>Kind</th>
              <th>Finished (UTC)</th>
              <th>Status</th>
              <th>Records</th>
              <th>Size</th>
              <th>SHA-256</th>
              <th>Source generated</th>
            </tr>
          </thead>
          <tbody>
            {meta.runs.map((r) => (
              <RunRow key={r.id} run={r} active={r.id === selected} onSelect={onSelect} />
            ))}
          </tbody>
        </table>
        <p className="muted">Source: {meta.runs[0].source_name}</p>
      </section>
      {selected !== null && <Issues runId={selected} />}
    </>
  );
}

function RunRow({ run, active, onSelect }: { run: Run; active: boolean; onSelect: (id: number) => void }) {
  const c = run.summary.counts;
  return (
    <tr
      className={active ? "active" : run.kind === "validate" ? "clickable" : ""}
      onClick={() => run.kind === "validate" && onSelect(run.id)}
    >
      <td>{run.id}</td>
      <td>{run.kind}</td>
      <td>{run.finished_at ?? "running"}</td>
      <td>
        <span className={`badge ${run.status}`}>{run.status.replaceAll("_", " ")}</span>
        {c && (
          <span className="muted">
            {" "}
            {c.error} E · {c.warning} W · {c.info} I
          </span>
        )}
      </td>
      <td>{run.record_count ?? "—"}</td>
      <td>{formatBytes(run.file_bytes)}</td>
      <td className="mono">{run.file_sha256.slice(0, 12)}</td>
      <td>{run.source_generated ?? "not stated"}</td>
    </tr>
  );
}

function Issues({ runId }: { runId: number }) {
  const [severity, setSeverity] = useState<Severity | undefined>(undefined);
  const [page, setPage] = useState<IssuesPage | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setPage(null);
    api
      .issues(runId, severity)
      .then(setPage)
      .catch((e: unknown) => setError(String(e)));
  }, [runId, severity]);

  return (
    <section className="panel">
      <h2>Validation issues — run {runId}</h2>
      <div className="tabs">
        {(["error", "warning", "info"] as const).map((s) => (
          <button key={s} className={s === severity ? "on" : ""} onClick={() => setSeverity(s)}>
            {s}
          </button>
        ))}
        <button className={severity === undefined ? "on" : ""} onClick={() => setSeverity(undefined)}>
          all
        </button>
      </div>
      {error && <p className="error">{error}</p>}
      {page && (
        <>
          <p className="muted">
            {page.total} issues. Values are shown exactly as found in the source; nothing was corrected.
          </p>
          <ul className="codes">
            {page.by_code.map((c) => (
              <li key={c.code + c.severity}>
                <span className={`badge ${c.severity}`}>{c.severity}</span> <code>{c.code}</code> × {c.n}
              </li>
            ))}
          </ul>
          <table className="grid">
            <thead>
              <tr>
                <th>Code</th>
                <th>Car</th>
                <th>Message</th>
                <th>Path</th>
              </tr>
            </thead>
            <tbody>
              {page.items.map((i) => (
                <tr key={i.id}>
                  <td className="mono">{i.code}</td>
                  <td>{i.record_id ?? "—"}</td>
                  <td>{i.message}</td>
                  <td className="mono small">{i.path}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {page.total > page.items.length && (
            <p className="muted">Showing the first {page.items.length}. The full list is in the JSON report.</p>
          )}
        </>
      )}
    </section>
  );
}
