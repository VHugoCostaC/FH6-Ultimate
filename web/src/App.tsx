import { useEffect, useState } from "react";
import { api, formatBytes, type IssuesPage, type Meta, type Run, type Severity } from "./api";
import { Compare, GroupIndex, TopLists } from "./Browse";
import { BuildCalculator } from "./BuildCalculator";
import { CarDetail } from "./CarDetail";
import { Home } from "./Home";
import { PageHeader, Shell } from "./Layout";
import { Optimizer } from "./Optimizer";
import { useRoute } from "./router";
import { UpgradesPage } from "./Upgrades";
import { Vehicles } from "./Vehicles";

// Routes. Page structure follows the reference site (home, browse, top lists, upgrades, builds); data status keeps the
// provenance and validation view. The app deliberately shows nothing it cannot back with data.

export function App() {
  const route = useRoute();
  const section = route.path[0] ?? "";
  return (
    <Shell path={route.path}>
      {section === "vehicles" && route.path[1] ? (
        <CarDetail id={Number(route.path[1])} query={route.query} />
      ) : section === "vehicles" ? (
        <Vehicles query={route.query} />
      ) : section === "manufacturers" ? (
        <GroupIndex kind="make" />
      ) : section === "types" ? (
        <GroupIndex kind="type" />
      ) : section === "top" ? (
        <TopLists which={route.path[1]} />
      ) : section === "compare" ? (
        <Compare query={route.query} />
      ) : section === "build" ? (
        <BuildCalculator query={route.query} />
      ) : section === "optimize" ? (
        <Optimizer query={route.query} />
      ) : section === "upgrades" ? (
        <UpgradesPage tab={route.path[1]} query={route.query} />
      ) : section === "data" ? (
        <StatusPage />
      ) : (
        <Home />
      )}
    </Shell>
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
      <PageHeader
        eyebrow="Tools"
        title="Data Sources & Validation"
        sub="Every imported file, its hash, and every issue the validator found. Values are shown exactly as found in the source."
        crumbs={[{ label: "Tools" }, { label: "Data sources" }]}
      />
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
