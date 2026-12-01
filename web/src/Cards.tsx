import { useEffect, useState, type CSSProperties } from "react";
import { api, type CarClass, type CarListItem } from "./api";
import { MISSING, num } from "./format";
import { href } from "./router";

// Shared car presentation: class/PI badge, car card, rating bars. We have no car photos (none in the imported data and
// we do not copy images from other sites), so a card's visual band is drawn from the car's own class colour and type.

export type Units = "metric" | "imperial";

let classCache: Promise<CarClass[]> | null = null;

/** The class table (with colours), fetched once per page load. */
export function useClasses(): CarClass[] {
  const [classes, setClasses] = useState<CarClass[]>([]);
  useEffect(() => {
    classCache ??= api.facets().then((f) => f.classes);
    classCache.then(setClasses).catch(() => (classCache = null));
  }, []);
  return classes;
}

/** Class colours come from the source; the label colour is picked for contrast against them. */
export function classStyle(color: string | null): CSSProperties | undefined {
  if (!color || !/^#[0-9a-f]{6}$/i.test(color)) return undefined;
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16) / 255);
  const lin = (c: number) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  const lum = 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
  return { background: color, color: lum > 0.179 ? "#000" : "#fff" };
}

export function classColor(code: string | null, classes: CarClass[]): string | null {
  return classes.find((c) => c.code === code)?.color ?? null;
}

export function ClassBadge({
  code,
  pi,
  classes,
  size,
  title,
}: {
  code: string | null;
  pi: number | null;
  classes?: CarClass[];
  size?: "sm" | "lg" | "xl";
  title?: string;
}) {
  const all = useClasses();
  const color = classColor(code, classes?.length ? classes : all);
  return (
    <span className={`pi-badge ${size ?? ""}`} style={{ borderColor: color ?? undefined }} title={title}>
      <span className="pi-class" style={classStyle(color)}>
        {code ?? "?"}
      </span>
      <span className="pi-value">{pi ?? MISSING}</span>
    </span>
  );
}

export function power(c: { power_hp: number | null; power_kw: number | null }, u: Units): string {
  const v = u === "metric" ? c.power_kw : c.power_hp;
  return v === null ? MISSING : `${num(v)} ${u === "metric" ? "kW" : "hp"}`;
}
export function weight(c: { mass_kg: number | null; mass_lb: number | null }, u: Units): string {
  const v = u === "metric" ? c.mass_kg : c.mass_lb;
  return v === null ? MISSING : `${num(v)} ${u === "metric" ? "kg" : "lb"}`;
}
export function speed(c: { top_kph: number | null; top_mph: number | null }, u: Units): string {
  const v = u === "metric" ? c.top_kph : c.top_mph;
  return v === null ? MISSING : `${num(v)} ${u === "metric" ? "km/h" : "mph"}`;
}
export function credits(v: number | null): string {
  return v === null ? MISSING : `${num(v)} CR`;
}

/** Name without the leading year, which the card prints separately. */
export function modelTitle(c: { name: string; year: number | null; make: string | null; model: string | null }): string {
  if (c.model) return c.model;
  let n = c.name;
  if (c.year !== null && n.startsWith(`${c.year} `)) n = n.slice(String(c.year).length + 1);
  if (c.make && n.startsWith(`${c.make} `)) n = n.slice(c.make.length + 1);
  return n;
}

export function CarCard({ car, units, classes, rank }: { car: CarListItem; units: Units; classes: CarClass[]; rank?: number }) {
  const color = classColor(car.class_code, classes) ?? "#5b6470";
  return (
    <a className="carcard" href={href(`vehicles/${car.id}`)} style={{ "--cls": color } as CSSProperties}>
      <div className="carcard-visual">
        <span className="carcard-cls">{car.class_code ?? "?"}</span>
        {rank !== undefined && <span className="carcard-rank">#{rank}</span>}
        <span className="carcard-tags">
          {car.drive && <span className="tag">{car.drive}</span>}
          {car.ev && <span className="tag ev">EV</span>}
          {car.rarity && <span className="tag">{car.rarity}</span>}
        </span>
        <ClassBadge code={car.class_code} pi={car.pi} classes={classes} />
      </div>
      <div className="carcard-body">
        <div className="carcard-make">
          {car.year ?? MISSING} · {car.make ?? MISSING}
        </div>
        <div className="carcard-name">{modelTitle(car)}</div>
        <div className="carcard-type">{car.type ?? MISSING}</div>
        <dl className="carcard-specs">
          <div>
            <dt>Power</dt>
            <dd>{power(car, units)}</dd>
          </div>
          <div>
            <dt>Weight</dt>
            <dd>{weight(car, units)}</dd>
          </div>
          <div>
            <dt>Top speed</dt>
            <dd>{speed(car, units)}</dd>
          </div>
          <div>
            <dt>Price</dt>
            <dd>{credits(car.price_cr)}</dd>
          </div>
        </dl>
        <MiniRatings car={car} />
      </div>
    </a>
  );
}

export const RATING_KEYS: { key: keyof CarListItem; label: string; short: string }[] = [
  { key: "r_speed", label: "Speed", short: "SPD" },
  { key: "r_handling", label: "Handling", short: "HND" },
  { key: "r_accel", label: "Acceleration", short: "ACC" },
  { key: "r_launch", label: "Launch", short: "LCH" },
  { key: "r_braking", label: "Braking", short: "BRK" },
  { key: "r_offroad", label: "Offroad", short: "OFF" },
];

function MiniRatings({ car }: { car: CarListItem }) {
  return (
    <div className="miniratings" aria-label="Stock ratings out of 10">
      {RATING_KEYS.map((r) => {
        const v = car[r.key] as number | null;
        return (
          <div key={r.key} title={`${r.label}: ${v ?? "unknown"} / 10`}>
            <span className="mr-bar">
              {v !== null && <span style={{ height: `${Math.max(0, Math.min(10, v)) * 10}%` }} />}
            </span>
            <span className="mr-label">{r.short}</span>
          </div>
        );
      })}
    </div>
  );
}

export function RatingBar({ label, v, compare }: { label: string; v: number | null; compare?: number | null }) {
  return (
    <div className="rating">
      <span className="rating-label">{label}</span>
      <span className="bar" role="img" aria-label={`${label} ${v ?? "unknown"} of 10`}>
        {v !== null && <span style={{ width: `${Math.max(0, Math.min(10, v)) * 10}%` }} />}
        {compare !== undefined && compare !== null && <i style={{ left: `${Math.max(0, Math.min(10, compare)) * 10}%` }} />}
      </span>
      <span className="num">{num(v, 1)}</span>
    </div>
  );
}
