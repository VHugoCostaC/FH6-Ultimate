import { useEffect, useMemo, useState } from "react";
import {
  api,
  buildsApi,
  type BuildListItem,
  type CalcOption,
  type CalcResult,
  type CarListItem,
  type Figure,
  type SavedBuild,
  type Spec,
} from "./api";
import { Capture } from "./Capture";
import { parseSpec } from "./Optimizer";
import { MISSING, num, value } from "./format";
import { go, href } from "./router";
import { ClassBadge } from "./Cards";
import { PageHeader } from "./Layout";

// Build calculator. Every figure comes from the local engine (POST /api/calc) with its status; this screen never
// computes or rounds a value into something more certain than the engine says it is.

const KIND_LABEL: Record<string, string> = {
  engine: "Engine swap",
  motor: "Motor and battery",
  drivetrain: "Drivetrain",
  aspiration: "Aspiration",
  body: "Body kit",
};

const STATUS_TEXT: Record<string, string> = {
  EXACT: "exact",
  ESTIMATED: "estimate, not measured",
  UNVERIFIED: "unverified rule",
  NOT_COMPUTED: "not computed",
  MEASURED: "measured in game",
  STOCK: "stock (game data)",
  UNKNOWN: "unknown",
};

const METRICS: { key: string; label: string; units: (string | null)[] }[] = [
  { key: "pi", label: "PI", units: [null] },
  { key: "power", label: "Power", units: ["hp", "kW"] },
  { key: "torque", label: "Torque", units: ["lb-ft", "N·m"] },
  { key: "weight", label: "Weight", units: ["lb", "kg"] },
  { key: "front_pct", label: "Front weight", units: ["%"] },
  { key: "top_speed", label: "Top speed", units: ["mph", "km/h"] },
  { key: "r_speed", label: "Speed rating", units: [null] },
  { key: "r_handling", label: "Handling rating", units: [null] },
  { key: "r_accel", label: "Acceleration rating", units: [null] },
  { key: "r_launch", label: "Launch rating", units: [null] },
  { key: "r_braking", label: "Braking rating", units: [null] },
  { key: "r_offroad", label: "Offroad rating", units: [null] },
];

export function figureText(f: Figure): string {
  if (f.status === "NOT_COMPUTED") return MISSING;
  const u = f.unit ? ` ${f.unit}` : "";
  if (f.status === "UNVERIFIED" && f.low !== null && f.high !== null) {
    return Math.abs(f.high - f.low) < 0.05 ? `${num(f.low, 1)}${u}` : `${num(f.low, 1)} – ${num(f.high, 1)}${u}`;
  }
  return f.value === null ? MISSING : `${num(f.value, f.unit === "CR" ? 0 : 1)}${u}`;
}

export function optionLabel(o: CalcOption): string {
  const bits = [o.name];
  if (o.is_stock) bits.push("(stock)");
  if (!o.is_stock && o.price_cr !== null) bits.push(`· ${num(o.price_cr)} CR`);
  if (o.mass_kg !== null && o.mass_kg !== 0) bits.push(`· ${o.mass_kg > 0 ? "+" : ""}${value(o.mass_kg)} kg`);
  const gain = o.attrs["Torque gain"];
  if (typeof gain === "string") bits.push(`· torque ${gain}`);
  return bits.join(" ");
}

export function BuildCalculator({ query }: { query: URLSearchParams }) {
  const carId = Number(query.get("car")) || null;
  const buildId = Number(query.get("b")) || null;
  const specParam = query.get("spec");
  if (!carId && !buildId) return <BuildHome />;
  return (
    <Calculator
      key={`${carId}-${buildId}-${specParam}`}
      buildId={buildId}
      initial={carId ? parseSpec(specParam, carId) : null}
    />
  );
}

function BuildHome() {
  const [builds, setBuilds] = useState<BuildListItem[] | null>(null);
  const [q, setQ] = useState("");
  const [cars, setCars] = useState<CarListItem[]>([]);
  useEffect(() => {
    void buildsApi.list().then((r) => setBuilds(r.items));
  }, []);
  useEffect(() => {
    if (q.trim().length < 2) return setCars([]);
    const t = setTimeout(() => {
      void api.cars(new URLSearchParams({ q, limit: "20", sort: "name" })).then((r) => setCars(r.items));
    }, 200);
    return () => clearTimeout(t);
  }, [q]);
  return (
    <>
    <PageHeader
      eyebrow="Builds"
      title="Build Calculator"
      sub="Pick a car, then choose parts slot by slot. Cost, weight, power and PI update as you go; PI is labelled measured or estimated."
      crumbs={[{ label: "Builds" }, { label: "Build calculator" }]}
      actions={<a className="btn" href={href("optimize")}>Let the recommender pick →</a>}
    />
    <div className="split">
      <section className="panel">
        <h2>New build</h2>
        <input className="search" placeholder="Search a car" value={q} onChange={(e) => setQ(e.target.value)} />
        <ul className="pick-list">
          {cars.map((c) => (
            <li key={c.id}>
              <a href={href("build", new URLSearchParams({ car: String(c.id) }))}>
                <ClassBadge code={c.class_code} pi={c.pi} /> {c.name}
              </a>
            </li>
          ))}
        </ul>
        <p className="muted">Or open any car page and press “Build calculator”.</p>
      </section>
      <section className="panel">
        <h2>Saved builds</h2>
        {!builds ? (
          <p className="muted">Loading…</p>
        ) : builds.length === 0 ? (
          <p className="muted">No saved builds yet.</p>
        ) : (
          <table className="grid">
            <thead>
              <tr>
                <th>Build</th>
                <th>Car</th>
                <th className="num">PI (measured)</th>
                <th>Updated</th>
              </tr>
            </thead>
            <tbody>
              {builds.map((b) => (
                <tr key={b.id}>
                  <td>
                    <a href={href("build", new URLSearchParams({ b: String(b.id) }))}>{b.name}</a>
                  </td>
                  <td>{b.car_name ?? `car ${b.car_id} (not in the current data)`}</td>
                  <td className="num">{b.measured_pi ?? "not measured"}</td>
                  <td className="small">{b.updated_at}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
    </>
  );
}

function Calculator({ buildId, initial }: { buildId: number | null; initial: Spec | null }) {
  const [spec, setSpec] = useState<Spec | null>(buildId ? null : initial);
  const [saved, setSaved] = useState<SavedBuild | null>(null);
  const [result, setResult] = useState<CalcResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!buildId) return;
    buildsApi
      .get(buildId)
      .then((b) => {
        setSaved(b);
        setSpec(b.spec);
      })
      .catch((e: unknown) => setError(String(e)));
  }, [buildId]);

  // Recalculate when the parts change and when measurements change (a new in-game PI turns UNKNOWN into MEASURED).
  const specKey = useMemo(
    () => JSON.stringify([spec, saved?.build.parts_sha1, saved?.observations.map((o) => o.id)]),
    [spec, saved],
  );
  useEffect(() => {
    if (!spec) return;
    let live = true;
    buildsApi
      .calc(spec)
      .then((r) => live && (setResult(r), setError(null)))
      .catch((e: unknown) => live && setError(String(e)));
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [specKey]);

  if (error && !result) return <p className="panel error">{error}</p>;
  if (!spec || !result) return <p className="muted">Loading…</p>;

  const setConversion = (kind: string, id: number) =>
    setSpec({ ...spec, conversions: { ...spec.conversions, [kind]: id } });
  const setPart = (slot: string, id: number | null) => {
    const parts = { ...spec.parts };
    if (id === null) delete parts[slot];
    else parts[slot] = id;
    setSpec({ ...spec, parts });
  };
  const reset = () => setSpec({ car_id: spec.car_id, conversions: {}, parts: {} });

  const areas: Record<string, CalcResult["slots"]> = {};
  for (const s of result.slots) (areas[s.area] ??= []).push(s);
  const errorsBySlot = new Map(result.problems.filter((p) => p.slot_type).map((p) => [p.slot_type, p]));

  return (
    <>
      <PageHeader
        eyebrow="Build Calculator"
        title={result.car.name}
        crumbs={[{ label: "Builds" }, { label: "Build calculator", href: href("build") }, { label: result.car.name }]}
        actions={
          <>
            <a className="btn" href={href(`vehicles/${result.car.id}`)}>Car page</a>
            <a className="btn primary" href={href("optimize", new URLSearchParams({ car: String(spec.car_id), start: JSON.stringify(spec) }))}>Optimize this build</a>
          </>
        }
      />
      <div className="calc">
        <div>
          <section className="panel">
            <h2>Build: {result.car.name}</h2>
            <p className="muted">
              Pick conversions first: they change which slots exist. Unchosen slots stay stock. <button className="link" onClick={reset}>Reset to stock</button>{" "}
              · <a href={href("optimize", new URLSearchParams({ car: String(spec.car_id), start: JSON.stringify(spec) }))}>Optimize from this build →</a>
            </p>
            {result.conversions.length > 0 && (
              <div className="conv-grid">
                {result.conversions.map((k) => (
                  <label key={k.kind}>
                    {KIND_LABEL[k.kind] ?? k.kind}
                    <select value={k.chosen_id ?? ""} onChange={(e) => setConversion(k.kind, Number(e.target.value))}>
                      {k.entries.map((o) => (
                        <option key={o.id} value={o.id}>
                          {optionLabel(o)}
                        </option>
                      ))}
                    </select>
                  </label>
                ))}
              </div>
            )}
          </section>
          {Object.entries(areas).map(([area, slots]) => (
            <section key={area} className="panel">
              <h2>{area}</h2>
              {slots.map((s) => {
                const problem = errorsBySlot.get(s.slot_type);
                const stockId = s.options.find((o) => o.is_stock)?.id;
                return (
                  <div key={s.slot_type} className={`calc-slot ${problem ? "has-problem" : ""}`}>
                    <span>
                      {s.slot_type}
                      {s.origin && <span className="badge info">from {s.origin} conversion</span>}
                    </span>
                    <select
                      value={spec.parts[s.slot_type] ?? s.chosen_id ?? ""}
                      onChange={(e) => {
                        const id = e.target.value === "" ? null : Number(e.target.value);
                        setPart(s.slot_type, id === stockId ? null : id);
                      }}
                    >
                      {stockId === undefined && <option value="">Choose…</option>}
                      {s.options.map((o) => (
                        <option key={o.id} value={o.id}>
                          {optionLabel(o)}
                        </option>
                      ))}
                    </select>
                    {problem && <span className={`problem ${problem.level}`}>{problem.message}</span>}
                  </div>
                );
              })}
            </section>
          ))}
        </div>
        <aside className="summary">
          <Summary result={result} />
          <SaveBox spec={spec} result={result} saved={saved} onSaved={setSaved} />
          {saved && <Measurements saved={saved} result={result} onChange={setSaved} />}
        </aside>
      </div>
    </>
  );
}

function StatusBadge({ status }: { status: string }) {
  return <span className={`fig-status s-${status}`}>{STATUS_TEXT[status] ?? status}</span>;
}

function Summary({ result }: { result: CalcResult }) {
  const f = result.figures;
  const rows: [string, Figure, string | null, string | null][] = [
    ["Upgrade cost", f.cost, null, null],
    ["Weight", f.mass, result.car.mass_kg === null ? null : `stock ${num(result.car.mass_kg)} kg`, "weight"],
    ["Peak torque", f.torque_nm, result.car.torque_nm === null ? null : `stock ${num(result.car.torque_nm)} N·m`, "torque"],
    ["Peak power", f.power_kw, result.car.power_kw === null ? null : `stock ${num(result.car.power_kw)} kW`, "power"],
  ];
  const pi = result.pi;
  return (
    <section className="panel">
      <h2>Result</h2>
      <div className="pi-box">
        {pi && pi.pi !== null ? (
          <span>
            {pi.status === "ESTIMATED" && "≈ "}
            <ClassBadge code={pi.class_code} pi={pi.pi} />
          </span>
        ) : (
          <span className="pi-unknown">PI ?</span>
        )}
        <div>
          {pi ? <StatusBadge status={pi.status} /> : <span className="fig-status s-NOT_COMPUTED">build not valid</span>}
          {pi?.status === "ESTIMATED" && pi.low != null && pi.high != null && (
            <p className="small">
              Range {pi.low}–{pi.high} (both torque rules and the fit's uncertainty); typical model error ±
              {Math.round(pi.typical_error ?? 0)} PI.
            </p>
          )}
          <p className="small">{pi ? pi.note : "Fix the problems below to see the result."}</p>
        </div>
      </div>
      {!result.valid && <p className="problem error">The build is not valid yet, so no figures are shown.</p>}
      <table className={`kv ${result.valid ? "" : "invalid"}`}>
        <tbody>
          {(result.valid ? rows : []).map(([label, fig, stock, metric]) => (
            <tr key={label}>
              <th>{label}</th>
              <td>
                <div>
                  {figureText(fig)} <StatusBadge status={fig.status} />
                </div>
                {metric && result.measured[metric] && (
                  <div>
                    {value(result.measured[metric].value)} {result.measured[metric].unit ?? ""} <StatusBadge status="MEASURED" />
                  </div>
                )}
                <div className="small" title={fig.note}>
                  {stock}
                  {stock && " · "}
                  {fig.note}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {result.problems.length > 0 && (
        <ul className="problems">
          {result.problems.map((p, i) => (
            <li key={i} className={p.level}>
              {p.message}
            </li>
          ))}
        </ul>
      )}
      <p className="small">
        Not calculated yet: ratings, top speed, acceleration, braking, front weight. They need the measured data from the
        game (doc 05).
      </p>
    </section>
  );
}

function SaveBox({
  spec,
  result,
  saved,
  onSaved,
}: {
  spec: Spec;
  result: CalcResult;
  saved: SavedBuild | null;
  onSaved: (b: SavedBuild) => void;
}) {
  const [name, setName] = useState(saved?.build.name ?? "");
  const [notes, setNotes] = useState(saved?.build.notes ?? "");
  const [msg, setMsg] = useState<string | null>(null);
  useEffect(() => {
    setName(saved?.build.name ?? "");
    setNotes(saved?.build.notes ?? "");
  }, [saved?.build.id]);

  const changed = saved !== null && saved.build.parts_sha1 !== result.fingerprint;
  const save = async (asNew: boolean) => {
    try {
      const b =
        saved && !asNew
          ? await buildsApi.update(saved.build.id, spec, name, notes)
          : await buildsApi.create(spec, name, notes);
      onSaved(b);
      setMsg("Saved.");
      if (!saved || asNew) go("build", new URLSearchParams({ b: String(b.build.id) }), true);
    } catch (e) {
      setMsg(String(e));
    }
  };
  return (
    <section className="panel">
      <h2>{saved ? "Saved build" : "Save build"}</h2>
      <label className="stack">
        Name
        <input value={name} onChange={(e) => setName(e.target.value)} maxLength={120} />
      </label>
      <label className="stack">
        Notes
        <textarea value={notes} onChange={(e) => setNotes(e.target.value)} rows={2} />
      </label>
      {saved && saved.missing.length > 0 && (
        <p className="problem warning">
          Not in the current data any more (left out): {saved.missing.join(", ")}
        </p>
      )}
      {changed && <p className="problem warning">Parts changed since the last save. Measurements apply to the saved parts.</p>}
      <div className="row">
        <button className="primary" disabled={!result.valid || !name.trim()} onClick={() => void save(false)}>
          {saved ? "Save changes" : "Save"}
        </button>
        {saved && (
          <button disabled={!result.valid || !name.trim()} onClick={() => void save(true)}>
            Save as new
          </button>
        )}
      </div>
      {msg && <p className="small">{msg}</p>}
      {!saved && result.saved_builds.length > 0 && (
        <p className="small">
          Same parts as:{" "}
          {result.saved_builds.map((b) => (
            <a key={b.id} href={href("build", new URLSearchParams({ b: String(b.id) }))}>
              {b.name}{" "}
            </a>
          ))}
        </p>
      )}
    </section>
  );
}

function Measurements({
  saved,
  result,
  onChange,
}: {
  saved: SavedBuild;
  result: CalcResult;
  onChange: (b: SavedBuild) => void;
}) {
  const [metric, setMetric] = useState("pi");
  const m = METRICS.find((x) => x.key === metric) ?? METRICS[0];
  const [unit, setUnit] = useState<string | null>(m.units[0]);
  const [val, setVal] = useState("");
  const [note, setNote] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const changed = saved.build.parts_sha1 !== result.fingerprint;

  const add = async () => {
    try {
      onChange(await buildsApi.observe(saved.build.id, metric, Number(val), unit, note));
      setVal("");
      setNote("");
      setMsg(null);
    } catch (e) {
      setMsg(String(e));
    }
  };
  const remove = async (id: number) => {
    await buildsApi.removeObservation(id);
    onChange(await buildsApi.get(saved.build.id));
  };

  return (
    <section className="panel">
      <h2>Measured in game</h2>
      <p className="small">
        Read the values on the in-game upgrade screen for exactly this build and enter them here. They become the build's
        MEASURED figures, or capture the PI straight from the game below.
      </p>
      {!changed && <Capture buildId={saved.build.id} onSaved={() => void buildsApi.get(saved.build.id).then(onChange)} />}
      {changed ? (
        <p className="problem warning">Save the build first: measurements are tied to the saved parts.</p>
      ) : (
        <div className="obs-form">
          <select
            value={metric}
            onChange={(e) => {
              setMetric(e.target.value);
              setUnit(METRICS.find((x) => x.key === e.target.value)?.units[0] ?? null);
            }}
          >
            {METRICS.map((x) => (
              <option key={x.key} value={x.key}>
                {x.label}
              </option>
            ))}
          </select>
          <input type="number" step="any" value={val} onChange={(e) => setVal(e.target.value)} placeholder="value" />
          {m.units[0] !== null && (
            <select value={unit ?? ""} onChange={(e) => setUnit(e.target.value)}>
              {m.units.map((u) => (
                <option key={u} value={u ?? ""}>
                  {u}
                </option>
              ))}
            </select>
          )}
          <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="note (optional)" />
          <button className="primary" disabled={val === "" || !Number.isFinite(Number(val))} onClick={() => void add()}>
            Add
          </button>
        </div>
      )}
      {msg && <p className="problem error">{msg}</p>}
      {saved.observations.length > 0 && (
        <table className="grid">
          <tbody>
            {saved.observations.map((o) => (
              <tr key={o.id} className={o.current ? "" : "stale"}>
                <td>{METRICS.find((x) => x.key === o.metric)?.label ?? o.metric}</td>
                <td className="num">
                  {value(o.value)} {o.unit ?? ""}
                </td>
                <td className="small">
                  {o.method === "telemetry" ? "Data Out · " : ""}
                  {o.observed_at.slice(0, 16).replace("T", " ")}
                  {!o.current && " · for an earlier version of this build"}
                  {o.note && ` · ${o.note}`}
                </td>
                <td>
                  <button className="link" onClick={() => void remove(o.id)}>
                    delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
