import { useEffect, useState } from "react";
import { api, formatBytes, type IssuesPage, type Meta, type Run, type Severity } from "./api";
import { BuildCalculator } from "./BuildCalculator";
import { CarDetail } from "./CarDetail";
import { Optimizer } from "./Optimizer";
import { href, useRoute } from "./router";
import { UpgradesPage } from "./Upgrades";
import { Vehicles } from "./Vehicles";

// Screens: data status (provenance and validation), vehicle list, car detail. Upgrade catalogue (Phase 3), build calculator (Phase 4).
// Optimizer (Phase 5). This app deliberately shows nothing it cannot back with data.

export function App() {
  const route = useRoute();
  const [lastList, setLastList] = useState("#/vehicles");
  const section = route.path[0] ?? "";
  useEffect(() => {
    if (section === "vehicles" && route.path.length === 1) setLastList(window.location.hash);
  }, [section, route]);

  return (
    <div className="shell">
      <header className="top">
        <span className="brand">FH6 ULTIMATE</span>
        <nav>
          <a className={`nav-item ${section === "vehicles" ? "active" : ""}`} href={lastList}>
            Vehicles
          </a>
          <a className={`nav-item ${section === "upgrades" ? "active" : ""}`} href={href("upgrades")}>
            Upgrades
          </a>
          <a className={`nav-item ${section === "build" ? "active" : ""}`} href={href("build")}>
            Build calculator
          </a>
          <a className={`nav-item ${section === "optimize" ? "active" : ""}`} href={href("optimize")}>
            Optimizer
          </a>
          <a className={`nav-item ${section === "" ? "active" : ""}`} href={href("")}>
            Data status
          </a>
        </nav>
      </header>
      <main>
        {section === "vehicles" && route.path[1] ? (
          <CarDetail id={Number(route.path[1])} back={lastList} />
        ) : section === "vehicles" ? (
          <Vehicles query={route.query} />
        ) : section === "build" ? (
          <BuildCalculator query={route.query} />
        ) : section === "optimize" ? (
          <Optimizer query={route.query} />
        ) : section === "upgrades" ? (
          <UpgradesPage tab={route.path[1]} query={route.query} />
        ) : (
          <StatusPage />
        )}
      </main>
    </div>
  );
}

function StatusPage() {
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
    <>
      {error && (
        <div className="panel error">
          Cannot reach the local API ({error}). Start it with <code>fh6 serve</code>.
        </div>
      )}
      {meta && <DataStatus meta={meta} selected={selected} onSelect={setSelected} />}
      {meta && <p className="muted">FH6 Ultimate v{meta.version}</p>}
    </>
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
          Run <code>fh6 data fetch</code> to download the source file into <code>{meta.data_dir}</code>, validate it
          and import its cars.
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
        <p className="muted">
          Source: {meta.runs[0].source_name}. Cars in the database: {meta.catalog.cars}
          {meta.catalog.import_run_id !== null ? ` (from import run #${meta.catalog.import_run_id})` : ""}.
        </p>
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
      <h2>Validation issues — import run #{runId}</h2>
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
