import { useEffect, useMemo, useState } from "react";
import {
  api,
  optimizeApi,
  type CarListItem,
  type OptimizeOut,
  type OptimizePI,
  type OptimizeResult,
  type OptimizeSlots,
  type Spec,
} from "./api";
import { figureText } from "./BuildCalculator";
import { num } from "./format";
import { href } from "./router";
import { ClassBadge, classStyle, useClasses } from "./Cards";
import { PageHeader, Segmented } from "./Layout";

// Build optimizer (Phase 5). The search runs in the local engine; this screen only shows what it returns, with its
// labels: EXHAUSTIVE or INCOMPLETE for the search, and MEASURED / STOCK / "not confirmed" for each result's PI.

export const OBJECTIVE_LABEL: Record<string, string> = {
  max_power: "Most power",
  max_power_to_weight: "Best power-to-weight",
  min_weight: "Least weight",
};

export const RULE_LABEL: Record<string, string> = {
  additive: "If torque gains add",
  multiplicative: "If torque gains multiply",
};

const KIND_LABEL: Record<string, string> = {
  engine: "Engine swap",
  motor: "Motor and battery",
  drivetrain: "Drivetrain",
  aspiration: "Aspiration",
  body: "Body kit",
};

const LIMIT_TEXT: Record<string, string> = {
  confirmed_in: "within the limit",
  confirmed_over: "over the limit",
  estimated_in: "estimated within the limit",
  near_limit: "near the limit: uncertain",
  estimated_over: "estimated over the limit",
  unknown: "PI unknown",
};

export function piText(pi: OptimizePI): string {
  if (pi.status === "UNKNOWN") return "PI unknown (cannot be estimated)";
  const where =
    pi.status === "MEASURED"
      ? "measured"
      : pi.status === "STOCK"
        ? "stock"
        : `estimated, typical error ±${Math.round(pi.typical_error ?? 0)}`;
  const lim = pi.limit_status ? `, ${LIMIT_TEXT[pi.limit_status] ?? pi.limit_status}` : "";
  return `${where}${lim}`;
}

/** True when the PI shown is not exact: estimated or unknown. */
export function piUncertain(pi: OptimizePI): boolean {
  return pi.status === "ESTIMATED" || pi.status === "UNKNOWN";
}

export function calcLink(spec: Spec): string {
  return href("build", new URLSearchParams({ car: String(spec.car_id), spec: JSON.stringify(spec) }));
}

export function parseSpec(raw: string | null, carId: number): Spec {
  if (raw) {
    try {
      const s = JSON.parse(raw) as Partial<Spec>;
      if (s && s.car_id === carId) return { car_id: carId, conversions: s.conversions ?? {}, parts: s.parts ?? {} };
    } catch {
      /* ignore a malformed link */
    }
  }
  return { car_id: carId, conversions: {}, parts: {} };
}

export function Optimizer({ query }: { query: URLSearchParams }) {
  const carId = Number(query.get("car")) || null;
  if (!carId) return <CarPicker />;
  return (
    <OptimizerForm
      key={carId}
      carId={carId}
      start={parseSpec(query.get("start"), carId)}
      initialClass={query.get("class") ?? ""}
    />
  );
}

function CarPicker() {
  const [q, setQ] = useState("");
  const [cars, setCars] = useState<CarListItem[]>([]);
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
        title="Build Recommender"
        sub="Pick a car and a target class. The best part combinations are found automatically, exhaustively where the search space allows."
        crumbs={[{ label: "Builds" }, { label: "Build recommender" }]}
      />
      <section className="panel steps">
        <ol className="stepper">
          <li className="on">Choose a car</li>
          <li>Pick a class</li>
          <li>Get the best builds</li>
        </ol>
        <input className="search" autoFocus placeholder="Search a car: name, make or model" value={q} onChange={(e) => setQ(e.target.value)} />
        <ul className="pick-list">
          {cars.map((c) => (
            <li key={c.id}>
              <a href={href("optimize", new URLSearchParams({ car: String(c.id) }))}>
                <ClassBadge code={c.class_code} pi={c.pi} /> {c.name}
              </a>
            </li>
          ))}
        </ul>
        <p className="muted">Or press “Find best builds” on any car page.</p>
      </section>
      <section className="panel">
        <h2>What it optimizes</h2>
        <Scope />
      </section>
    </>
  );
}

function Scope() {
  return (
    <p className="muted">
      The optimizer searches the parts that change what the engine models: power (from “Torque gain”), weight and cost.
      Grip, aero, handling and the ratings are not modelled, so it never chooses parts for them. The PI of a modified
      build is <strong>estimated</strong> (from the stock PI and the change in power and weight), never measured: the
      class filter uses the estimate, and results close to the class limit are marked uncertain. A PI read in game
      always replaces the estimate.
    </p>
  );
}

function optNum(s: string): number | null {
  const v = Number(s);
  return s.trim() === "" || !Number.isFinite(v) ? null : v;
}

function OptimizerForm({ carId, start, initialClass }: { carId: number; start: Spec; initialClass: string }) {
  const classes = useClasses();
  const [cls, setCls] = useState(initialClass);
  const [info, setInfo] = useState<OptimizeSlots | null>(null);
  const [objective, setObjective] = useState("max_power_to_weight");
  const [free, setFree] = useState<string[]>([]);
  const [vary, setVary] = useState<string[]>([]);
  const [budget, setBudget] = useState("");
  const [maxMass, setMaxMass] = useState("");
  const [minPower, setMinPower] = useState("");
  const [piLimit, setPiLimit] = useState("");
  const [out, setOut] = useState<OptimizeOut | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    optimizeApi
      .slots(carId)
      .then((s) => {
        setInfo(s);
        setFree(s.defaults["max_power_to_weight"] ?? []);
      })
      .catch((e: unknown) => setError(String(e)));
  }, [carId]);

  const classLimit = classes.find((c) => c.code === cls)?.max_pi ?? null;
  // Picking a car and a class is enough: the search runs by itself, and again when the class or objective changes.
  useEffect(() => {
    if (info && (!cls || classLimit !== null)) run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [info, cls, classLimit, objective]);

  const areas = useMemo(() => {
    const a: Record<string, OptimizeSlots["slots"]> = {};
    for (const s of info?.slots ?? []) (a[s.area] ??= []).push(s);
    return a;
  }, [info]);

  if (!info) return error ? <p className="panel error">{error}</p> : <p className="muted">Loading…</p>;

  const changed = Object.keys(start.parts).length + Object.keys(start.conversions).length;
  const pickObjective = (o: string) => {
    setObjective(o);
    setFree(info.defaults[o] ?? []);
  };
  const toggle = (list: string[], set: (v: string[]) => void, v: string) =>
    set(list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
  function run() {
    if (!info) return;
    const limits = [optNum(piLimit), classLimit].filter((v): v is number => v !== null);
    setBusy(true);
    setError(null);
    optimizeApi
      .run({
        objective,
        start,
        free_slots: free,
        vary_conversions: vary,
        budget_cr: optNum(budget),
        max_mass_kg: optNum(maxMass),
        min_power_kw: optNum(minPower),
        pi_limit: limits.length ? Math.min(...limits) : null,
        top_k: 10,
      })
      .then(setOut)
      .catch((e: unknown) => setError(String(e)))
      .finally(() => setBusy(false));
  }

  return (
    <>
      <PageHeader
        eyebrow="Build Recommender"
        title={out?.car.name ?? "Loading…"}
        crumbs={[{ label: "Builds" }, { label: "Build recommender", href: href("optimize") }, { label: out?.car.name ?? `Car ${carId}` }]}
        actions={
          <>
            <a className="btn" href={href(`vehicles/${carId}`)}>Car page</a>
            <a className="btn" href={calcLink(start)}>Build calculator</a>
          </>
        }
      />
      <section className="panel">
        <h2>Target class</h2>
        <div className="classstrip big" role="radiogroup" aria-label="Target class">
          <button className={`classchip ${cls === "" ? "on" : ""}`} onClick={() => setCls("")} role="radio" aria-checked={cls === ""}>
            Any
          </button>
          {classes.map((c) => (
            <button
              key={c.code}
              role="radio"
              aria-checked={cls === c.code}
              className={`classchip ${cls === c.code ? "on" : ""}`}
              style={{ borderColor: cls === c.code ? (c.color ?? undefined) : undefined }}
              onClick={() => setCls(c.code)}
              title={`PI up to ${c.max_pi}`}
            >
              <span className="chip-code" style={classStyle(c.color)}>
                {c.code}
              </span>
              ≤ {c.max_pi}
            </button>
          ))}
        </div>
        <details className="scope">
          <summary>What the recommender optimizes, and what it cannot</summary>
          <Scope />
        </details>
        <p className="small">
          Starting point:{" "}
          {changed === 0 ? "stock car" : `the build from the calculator (${changed} choice${changed === 1 ? "" : "s"})`}. Slots
          you leave unticked keep that choice. <a href={calcLink(start)}>Open it in the calculator</a>
        </p>
        <div className="opt-form">
          <label>
            Objective
            <select value={objective} onChange={(e) => pickObjective(e.target.value)}>
              {info.objectives.map((o) => (
                <option key={o} value={o}>
                  {OBJECTIVE_LABEL[o] ?? o}
                </option>
              ))}
            </select>
          </label>
          <label>
            Budget (CR)
            <input inputMode="numeric" value={budget} onChange={(e) => setBudget(e.target.value)} placeholder="no limit" />
          </label>
          <label>
            Max weight (kg)
            <input inputMode="numeric" value={maxMass} onChange={(e) => setMaxMass(e.target.value)} placeholder="no limit" />
          </label>
          <label>
            Min power (kW)
            <input inputMode="numeric" value={minPower} onChange={(e) => setMinPower(e.target.value)} placeholder="none" />
          </label>
          <label>
            Or a PI limit
            <input inputMode="numeric" value={piLimit} onChange={(e) => setPiLimit(e.target.value)} placeholder="none" />
          </label>
        </div>
        {info.conversion_kinds.length > 0 && (
          <div className="opt-checks">
            <span className="small">Conversions the optimizer may change:</span>
            {info.conversion_kinds.map((k) => (
              <label key={k.kind}>
                <input type="checkbox" checked={vary.includes(k.kind)} onChange={() => toggle(vary, setVary, k.kind)} />{" "}
                {KIND_LABEL[k.kind] ?? k.kind} ({k.entries})
              </label>
            ))}
          </div>
        )}
        <details>
          <summary>
            Slots the optimizer chooses ({free.length} of {info.slots.length})
          </summary>
          <p className="small">
            Ticked by default: the slots with a part that changes {objective === "min_weight" ? "weight" : objective === "max_power" ? "torque" : "torque or weight"}. A slot you tick is chosen on power, weight and cost only.
          </p>
          {Object.entries(areas).map(([area, slots]) => (
            <div key={area} className="opt-checks">
              <span className="small">{area}:</span>
              {slots.map((s) => (
                <label key={s.slot_type}>
                  <input type="checkbox" checked={free.includes(s.slot_type)} onChange={() => toggle(free, setFree, s.slot_type)} />{" "}
                  {s.slot_type}
                </label>
              ))}
            </div>
          ))}
        </details>
        <p>
          <button className="btn primary" onClick={run} disabled={busy}>
            {busy ? "Searching…" : "Search again"}
          </button>
        </p>
        {error && <p className="problem error">{error}</p>}
      </section>
      {out && <Results out={out} />}
    </>
  );
}

function Results({ out }: { out: OptimizeOut }) {
  const [view, setView] = useState<"cards" | "table">("cards");
  const s = out.scope;
  const limit = out.limits.pi_limit;
  const first = out.runs[0]?.results ?? [];
  const confirmed = first.filter((r) => r.pi.within_limit === true).length;
  const near = first.filter((r) => r.pi.limit_status === "near_limit").length;
  // When both torque-gain rules rank the same builds in the same order, show the list once.
  const sameLists =
    out.runs.length === 2 &&
    out.runs[0].results.map((r) => r.fingerprint).join() === out.runs[1].results.map((r) => r.fingerprint).join();
  const runs = sameLists ? [{ ...out.runs[0], rule: null }] : out.runs;
  return (
    <>
      {limit !== null && (
        <section className="panel notice">
          <strong>PI limit {limit}.</strong> The list keeps builds whose PI is estimated at or under the limit.{" "}
          {out.pi_model
            ? `The estimate's typical error is ±${Math.round(out.pi_model.typical_error)} PI (measured across ${out.pi_model.cars} stock cars; its error on modified builds has not been measured), so `
            : "No PI estimate is available, so "}
          {near > 0 ? `${near} of these builds, marked “near the limit”, may be over it in game. ` : "builds near the limit may be over it in game. "}
          {confirmed > 0 && `${confirmed} result(s) are confirmed (measured in game or stock).`}
        </section>
      )}
      {out.measured_builds.length > 0 && (
        <section className="panel">
          <h2>Your measured builds of this car</h2>
          <p className="small">The only builds whose PI is known exactly (read in game).</p>
          <table className="grid">
            <thead>
              <tr>
                <th>Build</th>
                <th>PI</th>
                <th className="num">Power</th>
                <th className="num">Weight</th>
                <th className="num">Cost</th>
              </tr>
            </thead>
            <tbody>
              {out.measured_builds.map((b) => (
                <tr key={b.build_id}>
                  <td>
                    <a href={href("build", new URLSearchParams({ b: String(b.build_id) }))}>{b.name}</a>
                  </td>
                  <td>
                    <ClassBadge code={b.pi.class_code} pi={b.pi.pi} /> <span className="small">{piText(b.pi)}</span>
                  </td>
                  <td className="num">{figureText(b.figures.power_kw)}</td>
                  <td className="num">{figureText(b.figures.mass)}</td>
                  <td className="num">{figureText(b.figures.cost)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
      {runs.map((run) => (
        <section key={run.rule ?? "single"} className="panel">
          <h2>
            {OBJECTIVE_LABEL[out.objective]}
            {run.rule && ` · ${RULE_LABEL[run.rule]}`}
            {sameLists && " · same list under both torque-gain rules"}{" "}
            <span className={`badge ${run.status === "EXHAUSTIVE" ? "ok" : "warning"}`}>{run.status.toLowerCase()}</span>
          </h2>
          <p className="small">
            {run.status === "EXHAUSTIVE"
              ? "Every build in scope was evaluated or provably excluded. Result 1 is the best build; the others are the next best that use no pointless part (one worse on power, weight and cost than another in the same slot)."
              : "The search stopped at its node limit: these are the best builds found, not proven best."}{" "}
            {num(run.stats.nodes)} nodes, {run.stats.seconds} s
            {run.stats.rejected > 0 && `, ${run.stats.rejected} build(s) left out because their measured PI is over the limit`}.
          </p>
          {run.results.length > 0 && (
            <div className="resultbar inpanel">
              <strong>{run.results.length} builds</strong>
              <Segmented label="View" value={view} options={[{ value: "cards", label: "▦ Cards" }, { value: "table", label: "☰ Table" }]} onChange={setView} />
            </div>
          )}
          {run.results.length === 0 ? (
            <p className="muted">No build meets the limits.</p>
          ) : view === "cards" ? (
            <div className="buildgrid">
              {run.results.map((r) => (
                <BuildCard key={r.fingerprint} r={r} />
              ))}
            </div>
          ) : (
            <table className="grid">
              <thead>
                <tr>
                  <th>#</th>
                  <th>PI</th>
                  <th className="num">Power</th>
                  <th className="num">Weight</th>
                  <th className="num">Cost</th>
                  <th>Parts changed</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {run.results.map((r) => (
                  <ResultRow key={r.fingerprint} r={r} />
                ))}
              </tbody>
            </table>
          )}
        </section>
      ))}
      <section className="panel">
        <h2>Scope of this search</h2>
        <ul className="small">
          <li>
            {s.free_slots.length} slot(s) chosen by the optimizer, {s.conversion_sets} conversion set(s) searched, in {out.seconds} s.
          </li>
          {out.rules_agree_on_best !== null && (
            <li>
              How several torque gains combine is not verified, so the search ran under both rules.{" "}
              {out.rules_agree_on_best ? "Both rules give the same best build." : "The two rules give different best builds."}
            </li>
          )}
          {s.not_evaluated.map((n, i) => (
            <li key={i}>
              Not searched: {Object.entries(n.conversions).map(([k, v]) => `${KIND_LABEL[k] ?? k} ${v}`).join(", ") || "stock"} ({n.reason})
            </li>
          ))}
          {s.unpriced_options.length > 0 && (
            <li>No price in the source, counted as 0 CR: {s.unpriced_options.join("; ")}</li>
          )}
        </ul>
      </section>
    </>
  );
}

function BuildCard({ r }: { r: OptimizeResult }) {
  const eq = Object.entries(r.equivalent_options);
  return (
    <article className={`buildcard ${r.rank === 1 ? "top" : ""}`}>
      <header>
        <span className="build-rank">#{r.rank}</span>
        {r.pi.pi !== null ? (
          <span title={r.pi.note} className="build-pi">
            <ClassBadge code={r.pi.class_code} pi={r.pi.pi} size="lg" />
          </span>
        ) : (
          <span className="pi-unknown">PI ?</span>
        )}
        <span className={`fig-status s-${r.pi.status}`}>{r.pi.status === "ESTIMATED" ? "≈ estimated" : r.pi.status.toLowerCase()}</span>
      </header>
      <p className={`small ${piUncertain(r.pi) ? "warn" : "muted"}`}>{piText(r.pi)}</p>
      <dl className="build-figs">
        <div>
          <dt>Power</dt>
          <dd>{figureText(r.figures.power_kw)}</dd>
        </div>
        <div>
          <dt>Weight</dt>
          <dd>{figureText(r.figures.mass)}</dd>
        </div>
        <div>
          <dt>Cost</dt>
          <dd>{figureText(r.figures.cost)}</dd>
        </div>
      </dl>
      <h4>{r.changes.length === 0 ? "Stock car" : `${r.changes.length} upgrade${r.changes.length === 1 ? "" : "s"}`}</h4>
      <ul className="build-parts">
        {r.changes.map((c) => (
          <li key={c.what + c.name}>
            <span>{c.what}</span>
            <b>{c.name}</b>
          </li>
        ))}
      </ul>
      {eq.length > 0 && <p className="small muted">Same figures: {eq.map(([slot, names]) => `${slot}: ${names.join(", ")}`).join(" · ")}</p>}
      {r.pi.ignored && r.pi.ignored.length > 0 && <p className="small muted">Not in the PI estimate: {r.pi.ignored.join("; ")}</p>}
      <a className="btn" href={calcLink(r.spec)}>
        Open in calculator →
      </a>
    </article>
  );
}

function ResultRow({ r }: { r: OptimizeResult }) {
  const eq = Object.entries(r.equivalent_options);
  return (
    <tr>
      <td>{r.rank}</td>
      <td>
        {r.pi.pi !== null ? (
          <span title={r.pi.note}>
            {r.pi.status === "ESTIMATED" && "≈ "}
            <ClassBadge code={r.pi.class_code} pi={r.pi.pi} />
          </span>
        ) : null}{" "}
        <span className={`small ${piUncertain(r.pi) ? "warn" : ""}`}>{piText(r.pi)}</span>
        {r.pi.ignored && r.pi.ignored.length > 0 && (
          <div className="small muted">Not in the estimate: {r.pi.ignored.join("; ")}</div>
        )}
      </td>
      <td className="num">{figureText(r.figures.power_kw)}</td>
      <td className="num">{figureText(r.figures.mass)}</td>
      <td className="num">{figureText(r.figures.cost)}</td>
      <td className="small">
        {r.changes.length === 0 ? "stock" : r.changes.map((c) => `${c.what}: ${c.name}`).join(" · ")}
        {eq.length > 0 && (
          <div className="muted">Same figures: {eq.map(([slot, names]) => `${slot}: ${names.join(", ")}`).join(" · ")}</div>
        )}
      </td>
      <td>
        <a href={calcLink(r.spec)}>Open in calculator</a>
      </td>
    </tr>
  );
}
