import { useEffect, useMemo, useState, type CSSProperties } from "react";
import { api, type CarDetail as Detail, type CarListItem, type FieldInfo, type FieldsPayload } from "./api";
import { CarCard, ClassBadge, RatingBar, classColor, credits, modelTitle, useClasses, type Units } from "./Cards";
import { MISSING, num, value, withUnit } from "./format";
import { Breadcrumbs, PageHeader, Segmented } from "./Layout";
import { go, href } from "./router";
import { AllBuilds } from "./AllBuilds";
import { CarUpgrades } from "./Upgrades";

// Car page in the reference site's order: hero (class, PI, drive, price), simulation results, performance ratings,
// technical specs, then our own extras (curves, upgrades, swaps, all fields with provenance) and "more from the make".

// Counts and years print without thousands separators.
const PLAIN = new Set(["year", "added_update", "gears", "cylinders"]);
const plain = (v: unknown) => (v === null || v === undefined ? MISSING : String(v));
const RATINGS: [string, string][] = [
  ["r_speed", "Speed"],
  ["r_handling", "Handling"],
  ["r_accel", "Acceleration"],
  ["r_launch", "Launch"],
  ["r_braking", "Braking"],
  ["r_offroad", "Offroad"],
];

// Simulation results and technical specs: [metric column, imperial column]. The label and status come from /fields.
export const SIM: [string, string][] = [
  ["t0_60_s", "t0_60_s"],
  ["t0_100_s", "t0_100_s"],
  ["brake_60_m", "brake_60_ft"],
  ["brake_100_m", "brake_100_ft"],
  ["lat_g_60", "lat_g_60"],
  ["lat_g_120", "lat_g_120"],
  ["top_kph", "top_mph"],
  ["qm_s", "qm_s"],
  ["qm_mph", "qm_mph"],
];
export const TECH: [string, string][] = [
  ["power_kw", "power_hp"],
  ["torque_nm", "torque_lbft"],
  ["mass_kg", "mass_lb"],
  ["front_pct", "front_pct"],
  ["kg_per_hp", "kg_per_hp"],
  ["displacement_l", "displacement_l"],
  ["engine", "engine"],
  ["aspiration", "aspiration"],
  ["drive", "drive"],
  ["placement", "placement"],
  ["gears", "gears"],
  ["redline_rpm", "redline_rpm"],
];
const ALL_GROUPS = [
  { key: "performance index", title: "Performance index" },
  { key: "identity", title: "Identity" },
  { key: "availability", title: "Availability" },
  { key: "engine", title: "Engine" },
  { key: "output", title: "Output" },
  { key: "mass", title: "Weight" },
  { key: "drivetrain", title: "Drivetrain" },
  { key: "performance", title: "Performance" },
  { key: "tyres", title: "Tyres" },
];

export function CarDetail({ id, query }: { id: number; query: URLSearchParams }) {
  const [detail, setDetail] = useState<Detail | null>(null);
  const [fields, setFields] = useState<FieldsPayload | null>(null);
  const [error, setError] = useState<string | null>(null);
  const units: Units = query.get("units") === "imperial" ? "imperial" : "metric";
  const tab = query.get("tab") ?? "upgrades";
  const classes = useClasses();

  useEffect(() => {
    setDetail(null);
    setError(null);
    Promise.all([api.car(id), api.fields()])
      .then(([d, f]) => {
        setDetail(d);
        setFields(f);
      })
      .catch((e: unknown) => setError(String(e)));
  }, [id]);
  useEffect(() => window.scrollTo(0, 0), [id]);

  const setQ = (k: string, v: string) => {
    const q = new URLSearchParams(query);
    if (v) q.set(k, v);
    else q.delete(k);
    go(`vehicles/${id}`, q, true);
  };

  if (error)
    return (
      <>
        <PageHeader title="Car not found" crumbs={[{ label: "Cars", href: href("vehicles") }, { label: `#${id}` }]} />
        <p className="panel error">{error}</p>
      </>
    );
  if (!detail || !fields) return <p className="muted pad">Loading…</p>;

  const car = detail.car;
  const f = (col: string) => fields.fields.find((x) => x.column === col);
  const make = car.make as string | null;
  const type = car.type as string | null;
  const cls = detail.class?.code ?? (car.class_code as string | null);
  const color = detail.class?.color ?? classColor(cls, classes) ?? "#5b6470";
  const carId = String(car.id);
  const title = modelTitle({ name: car.name, year: car.year as number | null, make, model: car.model as string | null });

  return (
    <>
      <Breadcrumbs
        items={[
          { label: "Cars", href: href("vehicles") },
          ...(make ? [{ label: make, href: href("vehicles", new URLSearchParams({ make })) }] : []),
          { label: title },
        ]}
      />
      <section className="carhero" style={{ "--cls": color } as CSSProperties}>
        <div className="carhero-visual">
          <span className="carhero-cls">{cls ?? "?"}</span>
          {car.rarity != null && <span className="rarity">{String(car.rarity)}</span>}
          <DriveGlyph drive={car.drive as string | null} />
        </div>
        <div className="carhero-info">
          <div className="eyebrow">{plain(car.year)}</div>
          <h1 className="carhero-title">{title}</h1>
          <div className="carhero-links">
            {make && <a href={href("vehicles", new URLSearchParams({ make }))}>{make}</a>}
            {type && <a className="typelink" href={href("vehicles", new URLSearchParams({ type }))}>{type}</a>}
            {car.country != null && <span className="muted">{String(car.country)}</span>}
          </div>
          <div className="specstrip">
            <div>
              <small>PI</small>
              <ClassBadge code={cls} pi={car.pi as number | null} classes={detail.class ? [detail.class] : classes} size="lg" />
            </div>
            <div>
              <small>Class</small>
              <b>{cls ?? MISSING}</b>
            </div>
            <div>
              <small>Drivetrain</small>
              <b>{value(car.drive)}</b>
            </div>
            <div>
              <small>Price</small>
              <b>{credits(car.price_cr as number | null)}</b>
            </div>
            <div title="Quick-upgrade maximum listed by the source">
              <small>Max PI</small>
              <b>{car.max_pi == null ? MISSING : `${car.max_class ?? ""} ${car.max_pi}`.trim()}</b>
            </div>
          </div>
          <div className="carhero-actions">
            <a className="btn primary" href={href("optimize", new URLSearchParams({ car: carId }))}>
              Find best builds
            </a>
            <a className="btn" href={href("build", new URLSearchParams({ car: carId }))}>
              Build calculator
            </a>
            <a className="btn ghost" href={href("compare", new URLSearchParams({ ids: carId }))}>
              Compare
            </a>
          </div>
          <p className="muted small-note">
            {[car.engine, car.aspiration, car.placement ? `${car.placement} engine` : null].map(value).filter((s) => s !== MISSING).join(" · ")}
          </p>
        </div>
      </section>

      <div className="sectionbar">
        <h2 className="section-title">Stock car</h2>
        <Segmented label="Units" value={units} options={[{ value: "metric", label: "Metric" }, { value: "imperial", label: "Imperial" }]} onChange={(v) => setQ("units", v === "metric" ? "" : v)} />
      </div>
      <div className="twocol">
        <section className="panel">
          <h2>Simulation results</h2>
          <SpecList car={car} cols={SIM} units={units} f={f} statuses={fields.statuses} />
        </section>
        <section className="panel">
          <h2>Performance</h2>
          {RATINGS.map(([k, label]) => (
            <RatingBar key={k} label={label} v={car[k] as number | null} />
          ))}
          <p className="muted">Ratings out of 10, stock car, default tune.</p>
          <h2 className="mt">Technical specs</h2>
          <SpecList car={car} cols={TECH} units={units} f={f} statuses={fields.statuses} />
        </section>
      </div>

      <section className="panel">
        <h2>Torque and power curve</h2>
        {detail.curve ? <Curves curve={detail.curve} /> : <p className="muted">The source has no curve for this car.</p>}
      </section>

      <section className="panel">
        <div className="tabbar">
          {[
            ["upgrades", "Upgrades"],
            ["builds", "Builds"],
            ["engines", `Engine swaps (${detail.engine_swaps.length})`],
            ["data", "All data & provenance"],
          ].map(([k, label]) => (
            <button key={k} className={tab === k ? "on" : ""} onClick={() => setQ("tab", k === "upgrades" ? "" : k)}>
              {label}
            </button>
          ))}
        </div>
        {tab === "builds" ? (
          <AllBuilds query={query} path={`vehicles/${id}`} carId={id} embedded />
        ) : tab === "engines" ? (
          <EngineSwaps detail={detail} />
        ) : tab === "data" ? (
          <AllFields car={car} fields={fields} />
        ) : (
          <CarUpgrades carId={id} />
        )}
        {tab === "data" && detail.import && (
          <p className="muted">
            Car id {car.id}. Source: {detail.import.source_name}, file generated {detail.import.source_generated ?? "(date not stated)"}, SHA-256{" "}
            {detail.import.file_sha256.slice(0, 12)}, import run #{detail.import.id}.
          </p>
        )}
      </section>

      {make && <MoreFrom make={make} exclude={car.id} units={units} />}
    </>
  );
}

function SpecList({
  car,
  cols,
  units,
  f,
  statuses,
}: {
  car: Detail["car"];
  cols: [string, string][];
  units: Units;
  f: (c: string) => FieldInfo | undefined;
  statuses: FieldsPayload["statuses"];
}) {
  return (
    <dl className="speclist">
      {cols.map(([m, i]) => {
        const col = units === "metric" ? m : i;
        const info = f(col);
        if (!info) return null;
        return (
          <div key={col}>
            <dt>{info.label}</dt>
            <dd>
              {PLAIN.has(col) ? plain(car[col]) : withUnit(car[col], info.unit)}
              <StatusMark info={info} statuses={statuses} />
            </dd>
          </div>
        );
      })}
    </dl>
  );
}

function StatusMark({ info, statuses }: { info: FieldInfo; statuses: FieldsPayload["statuses"] }) {
  if (info.status === "game") return null;
  return (
    <span className={`status ${info.status}`} title={statuses[info.status]}>
      {info.status === "source_derived" ? "derived" : "≈ est."}
    </span>
  );
}

function AllFields({ car, fields }: { car: Detail["car"]; fields: FieldsPayload }) {
  return (
    <div className="detail-grid">
      {ALL_GROUPS.map((g) => (
        <div key={g.key}>
          <h3>{g.title}</h3>
          <table className="kv">
            <tbody>
              {fields.fields
                .filter((x) => x.group === g.key)
                .map((x) => (
                  <tr key={x.column}>
                    <th title={`Source field: ${x.source_field}`}>{x.label}</th>
                    <td>
                      {PLAIN.has(x.column) ? plain(car[x.column]) : withUnit(car[x.column], x.unit)}
                      <StatusMark info={x} statuses={fields.statuses} />
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      ))}
    </div>
  );
}

function EngineSwaps({ detail }: { detail: Detail }) {
  return (
    <>
      {detail.engine_swaps.length === 0 ? (
        <p className="muted">The source lists no engine swaps for this car.</p>
      ) : (
        <div className="table-wrap">
          <table className="grid">
            <thead>
              <tr>
                <th>Engine</th>
                <th>Layout</th>
                <th>Aspiration</th>
                <th className="num">Displacement</th>
                <th className="num">Power</th>
                <th className="num">Torque</th>
                <th className="num">Price</th>
                <th>From</th>
              </tr>
            </thead>
            <tbody>
              {detail.engine_swaps.map((s) => (
                <tr key={s.seq}>
                  <td>
                    {value(s.name)}
                    {s.diesel ? " (diesel)" : ""}
                  </td>
                  <td>{[s.layout, s.cylinders].map(value).filter((x) => x !== MISSING).join("") || MISSING}</td>
                  <td>{value(s.aspiration)}</td>
                  <td className="num">{withUnit(s.displacement_l, "L")}</td>
                  <td className="num">{s.power_hp === null ? MISSING : `${num(s.power_hp)} hp / ${num(s.power_kw)} kW`}</td>
                  <td className="num">{s.torque_nm === null ? MISSING : `${num(s.torque_nm)} N·m / ${num(s.torque_lbft)} lb-ft`}</td>
                  <td className="num">{credits(s.price_cr)}</td>
                  <td>{s.from_car_id !== null ? <a href={href(`vehicles/${s.from_car_id}`)}>{value(s.from_car)}</a> : value(s.from_car)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="muted">Drivetrain swaps: {detail.drive_swaps.length ? detail.drive_swaps.join(", ") : "none listed by the source"}.</p>
    </>
  );
}

function MoreFrom({ make, exclude, units }: { make: string; exclude: number; units: Units }) {
  const [cars, setCars] = useState<CarListItem[] | null>(null);
  const classes = useClasses();
  useEffect(() => {
    api
      .cars(new URLSearchParams({ make, sort: "pi", order: "desc", limit: "5" }))
      .then((p) => setCars(p.items.filter((c) => c.id !== exclude).slice(0, 4)))
      .catch(() => setCars([]));
  }, [make, exclude]);
  if (!cars || cars.length === 0) return null;
  return (
    <section className="morefrom">
      <div className="sectionbar">
        <h2 className="section-title">More from {make}</h2>
        <a href={href("vehicles", new URLSearchParams({ make }))}>View all {make} cars →</a>
      </div>
      <div className="cardgrid">
        {cars.map((c) => (
          <CarCard key={c.id} car={c} units={units} classes={classes} />
        ))}
      </div>
    </section>
  );
}

function DriveGlyph({ drive }: { drive: string | null }) {
  // Plan view of a chassis; driven axles are highlighted. Purely illustrative, drawn from the drivetrain value.
  const front = drive === "FWD" || drive === "AWD";
  const rear = drive === "RWD" || drive === "AWD";
  return (
    <svg className="driveglyph" viewBox="0 0 60 100" aria-label={drive ? `${drive} layout` : "drivetrain unknown"}>
      <rect x="14" y="8" width="32" height="84" rx="12" fill="none" stroke="currentColor" strokeOpacity=".35" strokeWidth="2" />
      {[22, 78].map((y, i) => {
        const on = i === 0 ? front : rear;
        return (
          <g key={y} className={on ? "on" : ""}>
            <line x1="10" x2="50" y1={y} y2={y} strokeWidth="2" />
            <rect x="4" y={y - 9} width="8" height="18" rx="2" />
            <rect x="48" y={y - 9} width="8" height="18" rx="2" />
          </g>
        );
      })}
    </svg>
  );
}

// Two small charts sharing the rpm axis (never one chart with two y-scales). Hover shows the exact source values.
function Curves({ curve }: { curve: NonNullable<Detail["curve"]> }) {
  const [hover, setHover] = useState<number | null>(null);
  const [table, setTable] = useState(false);
  return (
    <>
      <div className="tabs">
        <button className={table ? "" : "on"} onClick={() => setTable(false)}>
          chart
        </button>
        <button className={table ? "on" : ""} onClick={() => setTable(true)}>
          table
        </button>
      </div>
      {table ? (
        <div className="table-wrap curve-table">
          <table className="grid">
            <thead>
              <tr>
                <th className="num">rpm</th>
                <th className="num">Torque (N·m)</th>
                <th className="num">Power (kW)</th>
              </tr>
            </thead>
            <tbody>
              {curve.rpm.map((r, i) => (
                <tr key={i}>
                  <td className="num">{num(r)}</td>
                  <td className="num">{value(curve.torque_nm[i])}</td>
                  <td className="num">{value(curve.power_kw[i])}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="curves">
          <LineChart title="Torque" unit="N·m" x={curve.rpm} y={curve.torque_nm} hover={hover} onHover={setHover} />
          <LineChart title="Power" unit="kW" x={curve.rpm} y={curve.power_kw} hover={hover} onHover={setHover} />
        </div>
      )}
    </>
  );
}

const W = 560;
const H = 200;
const PAD = { l: 48, r: 12, t: 12, b: 28 };

export function ticks(max: number, n = 4): number[] {
  if (max <= 0) return [0];
  const raw = max / n;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? raw;
  const out = [0];
  while (out[out.length - 1] < max - 1e-9) out.push(out.length * step);
  return out;
}

export function LineChart({
  title,
  unit,
  x,
  y,
  hover,
  onHover,
}: {
  title: string;
  unit: string;
  x: number[];
  y: number[];
  hover: number | null;
  onHover: (i: number | null) => void;
}) {
  const xMax = Math.max(...x, 1);
  const yTicks = ticks(Math.max(...y, 0) * 1.05);
  const yMax = yTicks[yTicks.length - 1] || 1;
  const sx = (v: number) => PAD.l + (v / xMax) * (W - PAD.l - PAD.r);
  const sy = (v: number) => H - PAD.b - (v / yMax) * (H - PAD.t - PAD.b);
  const path = useMemo(() => x.map((xv, i) => `${i ? "L" : "M"}${sx(xv).toFixed(1)},${sy(y[i]).toFixed(1)}`).join(""), [x, y, yMax]);
  const xTicks = ticks(xMax, 6);
  const peak = y.indexOf(Math.max(...y));

  const onMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - rect.left) / rect.width) * W;
    let best = 0;
    for (let i = 1; i < x.length; i++) if (Math.abs(sx(x[i]) - px) < Math.abs(sx(x[best]) - px)) best = i;
    onHover(best);
  };

  return (
    <figure className="chart">
      <figcaption>
        {title} <span className="muted">({unit}) · peak {num(y[peak])} at {num(x[peak])} rpm</span>
      </figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} onMouseMove={onMove} onMouseLeave={() => onHover(null)} role="img" aria-label={`${title} curve`}>
        {yTicks.map((t) => (
          <g key={t}>
            <line className="gridline" x1={PAD.l} x2={W - PAD.r} y1={sy(t)} y2={sy(t)} />
            <text className="axis" x={PAD.l - 6} y={sy(t) + 4} textAnchor="end">
              {num(t)}
            </text>
          </g>
        ))}
        {xTicks.map((t) => (
          <text key={t} className="axis" x={sx(t)} y={H - 8} textAnchor="middle">
            {num(t)}
          </text>
        ))}
        <path className="series" d={path} />
        {hover !== null && hover < x.length && (
          <g>
            <line className="crosshair" x1={sx(x[hover])} x2={sx(x[hover])} y1={PAD.t} y2={H - PAD.b} />
            <circle className="marker" cx={sx(x[hover])} cy={sy(y[hover])} r={4} />
            <text className="tip" x={Math.min(sx(x[hover]) + 8, W - 130)} y={PAD.t + 12}>
              {num(x[hover])} rpm: {value(y[hover])} {unit}
            </text>
          </g>
        )}
      </svg>
    </figure>
  );
}
