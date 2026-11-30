import { useEffect, useMemo, useState } from "react";
import { api, type CarDetail as Detail, type FieldInfo, type FieldsPayload } from "./api";
import { MISSING, num, value, withUnit } from "./format";
import { href } from "./router";
import { CarUpgrades } from "./Upgrades";
import { ClassBadge } from "./Vehicles";

// Car detail: every stored field, grouped, each with its unit and how far it can be trusted (from /api/cars/fields).

const GROUPS: { key: string; title: string }[] = [
  { key: "performance index", title: "Performance index" },
  { key: "output", title: "Output" },
  { key: "mass", title: "Weight" },
  { key: "performance", title: "Performance" },
  { key: "engine", title: "Engine" },
  { key: "drivetrain", title: "Drivetrain" },
  { key: "tyres", title: "Tyres" },
  { key: "identity", title: "Identity" },
  { key: "availability", title: "Availability" },
];
// Counts and years print without thousands separators.
const PLAIN = new Set(["year", "added_update", "gears", "cylinders"]);
const plain = (v: unknown) => (v === null || v === undefined ? MISSING : String(v));
const RATINGS = ["r_speed", "r_handling", "r_accel", "r_launch", "r_braking", "r_offroad"];

export function CarDetail({ id, back }: { id: number; back: string }) {
  const [detail, setDetail] = useState<Detail | null>(null);
  const [fields, setFields] = useState<FieldsPayload | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setDetail(null);
    Promise.all([api.car(id), api.fields()])
      .then(([d, f]) => {
        setDetail(d);
        setFields(f);
      })
      .catch((e: unknown) => setError(String(e)));
  }, [id]);

  if (error)
    return (
      <div className="panel">
        <a href={back}>← Vehicles</a>
        <p className="error">{error}</p>
      </div>
    );
  if (!detail || !fields) return <p className="muted">Loading…</p>;

  const car = detail.car;
  const byGroup = (g: string) => fields.fields.filter((f) => f.group === g);
  const ratingFields = fields.fields.filter((f) => RATINGS.includes(f.column));

  return (
    <>
      <a className="back" href={back}>
        ← Vehicles
      </a>
      <section className="panel car-head">
        <ClassBadge code={detail.class?.code ?? (car.class_code as string | null)} pi={car.pi as number | null} classes={detail.class ? [detail.class] : []} />
        <div>
          <h1>{car.name}</h1>
          <a className="button" href={href("build", new URLSearchParams({ car: String(car.id) }))}>
            Build calculator →
          </a>
          <p className="muted">
            {[car.type, car.country, car.drive, car.engine].map(value).filter((s) => s !== MISSING).join(" · ")}
          </p>
        </div>
      </section>

      <div className="detail-grid">
        <section className="panel">
          <h2>Ratings</h2>
          {ratingFields.map((f) => (
            <Rating key={f.column} label={f.label.replace(" rating", "")} v={car[f.column] as number | null} />
          ))}
          <p className="muted">Stock car, default tune. Game data as stated by the source.</p>
        </section>
        {GROUPS.slice(0, 4).map((g) => (
          <FieldTable key={g.key} title={g.title} fields={byGroup(g.key)} car={car} statuses={fields.statuses} />
        ))}
      </div>

      <section className="panel">
        <h2>Torque and power curve</h2>
        {detail.curve ? <Curves curve={detail.curve} /> : <p className="muted">The source has no curve for this car.</p>}
      </section>

      <section className="panel">
        <h2>Engine swaps ({detail.engine_swaps.length})</h2>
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
                    <td className="num">{s.price_cr === null ? MISSING : `${num(s.price_cr)} CR`}</td>
                    <td>
                      {s.from_car_id !== null ? <a href={href(`vehicles/${s.from_car_id}`)}>{value(s.from_car)}</a> : value(s.from_car)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="muted">
          Drivetrain swaps: {detail.drive_swaps.length ? detail.drive_swaps.join(", ") : "none listed by the source"}.
        </p>
      </section>

      <section className="panel">
        <h2>Upgrade catalogue</h2>
        <CarUpgrades carId={id} />
      </section>

      <div className="detail-grid">
        {GROUPS.slice(4).map((g) => (
          <FieldTable key={g.key} title={g.title} fields={byGroup(g.key)} car={car} statuses={fields.statuses} />
        ))}
      </div>

      {detail.import && (
        <p className="muted">
          Car id {car.id}. Source: {detail.import.source_name}, file generated {detail.import.source_generated ?? "(date not stated)"}
          , SHA-256 {detail.import.file_sha256.slice(0, 12)}, import run #{detail.import.id}.
        </p>
      )}
    </>
  );
}

function FieldTable({
  title,
  fields,
  car,
  statuses,
}: {
  title: string;
  fields: FieldInfo[];
  car: Detail["car"];
  statuses: FieldsPayload["statuses"];
}) {
  return (
    <section className="panel">
      <h2>{title}</h2>
      <table className="kv">
        <tbody>
          {fields.map((f) => (
            <tr key={f.column}>
              <th>{f.label}</th>
              <td>
                {PLAIN.has(f.column) ? plain(car[f.column]) : withUnit(car[f.column], f.unit)}
                {f.status !== "game" && (
                  <span className={`status ${f.status}`} title={statuses[f.status]}>
                    {f.status === "source_derived" ? "derived" : "≈ est."}
                  </span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function Rating({ label, v }: { label: string; v: number | null }) {
  return (
    <div className="rating">
      <span>{label}</span>
      <span className="bar" role="img" aria-label={`${label} ${v ?? "unknown"} of 10`}>
        {v !== null && <span style={{ width: `${Math.max(0, Math.min(10, v)) * 10}%` }} />}
      </span>
      <span className="num">{num(v, 1)}</span>
    </div>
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
