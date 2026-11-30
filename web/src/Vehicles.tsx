import { useEffect, useMemo, useState } from "react";
import { api, type CarClass, type CarListItem, type CarsPage, type Facets, type FacetValue } from "./api";
import { MISSING, num, value } from "./format";
import { go, href } from "./router";

// Vehicle list. All filtering and sorting happens in the local API; the page only builds the query. Filters live in the
// URL, so the back button and a copied link restore them.

type Units = "metric" | "imperial";

interface Column {
  key: keyof CarListItem;
  label: string;
  title?: string;
  render: (c: CarListItem, units: Units) => string;
  sortKey?: (units: Units) => keyof CarListItem;
  numeric?: boolean;
}

const COLUMNS: Column[] = [
  { key: "name", label: "Car", render: (c) => c.name },
  { key: "year", label: "Year", render: (c) => (c.year === null ? MISSING : String(c.year)), numeric: true },
  { key: "drive", label: "Drive", render: (c) => value(c.drive) },
  {
    key: "power_hp",
    label: "Power",
    render: (c, u) => unitText(u === "metric" ? c.power_kw : c.power_hp, u === "metric" ? "kW" : "hp"),
    sortKey: (u) => (u === "metric" ? "power_kw" : "power_hp"),
    numeric: true,
  },
  {
    key: "torque_nm",
    label: "Torque",
    render: (c, u) => unitText(u === "metric" ? c.torque_nm : c.torque_lbft, u === "metric" ? "N·m" : "lb-ft"),
    sortKey: (u) => (u === "metric" ? "torque_nm" : "torque_lbft"),
    numeric: true,
  },
  {
    key: "mass_kg",
    label: "Weight",
    render: (c, u) => unitText(u === "metric" ? c.mass_kg : c.mass_lb, u === "metric" ? "kg" : "lb"),
    sortKey: (u) => (u === "metric" ? "mass_kg" : "mass_lb"),
    numeric: true,
  },
  { key: "front_pct", label: "Front", render: (c) => unitText(c.front_pct, "%"), numeric: true },
  {
    key: "top_kph",
    label: "Top speed",
    render: (c, u) => unitText(u === "metric" ? c.top_kph : c.top_mph, u === "metric" ? "km/h" : "mph"),
    sortKey: (u) => (u === "metric" ? "top_kph" : "top_mph"),
    numeric: true,
  },
  {
    key: "t0_60_s",
    label: "0-60 ≈",
    title: "0-60 mph. The source converts this from game data to the stats screen and calls it an estimate.",
    render: (c) => (c.t0_60_s === null ? MISSING : `${num(c.t0_60_s, 1)} s`),
    numeric: true,
  },
  { key: "r_speed", label: "SPD", title: "Speed rating", render: (c) => num(c.r_speed, 1), numeric: true },
  { key: "r_handling", label: "HND", title: "Handling rating", render: (c) => num(c.r_handling, 1), numeric: true },
  { key: "r_accel", label: "ACC", title: "Acceleration rating", render: (c) => num(c.r_accel, 1), numeric: true },
  { key: "r_launch", label: "LCH", title: "Launch rating", render: (c) => num(c.r_launch, 1), numeric: true },
  { key: "r_braking", label: "BRK", title: "Braking rating", render: (c) => num(c.r_braking, 1), numeric: true },
  { key: "r_offroad", label: "OFF", title: "Offroad rating", render: (c) => num(c.r_offroad, 1), numeric: true },
  { key: "price_cr", label: "Price", render: (c) => (c.price_cr === null ? MISSING : `${num(c.price_cr)} CR`), numeric: true },
  { key: "unlock_source", label: "Obtained from", render: (c) => value(c.unlock_source) },
];

function unitText(v: number | null, unit: string): string {
  return v === null ? MISSING : `${num(v)} ${unit}`;
}

// Filter keys passed straight to the API. "units" and "swaps" are page settings.
const API_KEYS = [
  "q",
  "cls",
  "make",
  "type",
  "drive",
  "drive_any",
  "rarity",
  "unlock",
  "placement",
  "country",
  "ev",
  "obtainable",
  "pi_min",
  "pi_max",
  "year_min",
  "year_max",
  "sort",
  "order",
];

export function apiQuery(query: URLSearchParams): URLSearchParams {
  const out = new URLSearchParams();
  for (const k of API_KEYS) for (const v of query.getAll(k)) if (v !== "") out.append(k, v);
  if (!out.has("sort")) out.set("sort", "pi");
  out.set("limit", "1000");
  return out;
}

export function Vehicles({ query }: { query: URLSearchParams }) {
  const [facets, setFacets] = useState<Facets | null>(null);
  const [page, setPage] = useState<CarsPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const units: Units = query.get("units") === "imperial" ? "imperial" : "metric";
  const apiQ = useMemo(() => apiQuery(query).toString(), [query]);

  useEffect(() => {
    api
      .facets()
      .then(setFacets)
      .catch((e: unknown) => setError(String(e)));
  }, []);

  useEffect(() => {
    let live = true;
    api
      .cars(new URLSearchParams(apiQ))
      .then((p) => live && setPage(p))
      .catch((e: unknown) => live && setError(String(e)));
    return () => {
      live = false;
    };
  }, [apiQ]);

  const update = (mut: (q: URLSearchParams) => void) => {
    const q = new URLSearchParams(query);
    mut(q);
    go("vehicles", q, true);
  };
  const setOne = (k: string, v: string) =>
    update((q) => {
      q.delete(k);
      if (v !== "") q.set(k, v);
    });

  if (error) {
    return (
      <div className="panel">
        <h2>Vehicles</h2>
        <p className="error">{error}</p>
        <p>
          If no cars are imported yet, run <code>uv run fh6 data fetch</code> (or <code>uv run fh6 data import</code> for
          a file already downloaded).
        </p>
      </div>
    );
  }
  if (facets && facets.cars === 0) {
    return (
      <div className="panel">
        <h2>Vehicles</h2>
        <p>
          No cars imported yet. Run <code>uv run fh6 data import</code>.
        </p>
      </div>
    );
  }

  const sort = query.get("sort") ?? "pi";
  const order = query.get("order") ?? "asc";
  const driveKey = query.get("swaps") === "1" ? "drive_any" : "drive";

  return (
    <>
      <section className="panel filters">
        <input
          className="search"
          placeholder="Search name, make, model, engine"
          defaultValue={query.get("q") ?? ""}
          onKeyDown={(e) => e.key === "Enter" && setOne("q", e.currentTarget.value.trim())}
          onBlur={(e) => setOne("q", e.currentTarget.value.trim())}
        />
        {facets && (
          <>
            <ClassChips
              classes={facets.classes}
              counts={facets.class_counts}
              selected={query.getAll("cls")}
              onToggle={(code) =>
                update((q) => {
                  const cur = q.getAll("cls");
                  q.delete("cls");
                  for (const c of cur.includes(code) ? cur.filter((x) => x !== code) : [...cur, code]) q.append("cls", c);
                })
              }
            />
            <div className="filter-row">
              <Select label="Make" options={facets.makes} value={query.get("make")} onChange={(v) => setOne("make", v)} />
              <Select label="Type" options={facets.types} value={query.get("type")} onChange={(v) => setOne("type", v)} />
              <Select
                label="Drivetrain"
                options={driveKey === "drive_any" ? mergeCounts(facets.drives, facets.drive_swaps) : facets.drives}
                value={query.get(driveKey)}
                onChange={(v) => setOne(driveKey, v)}
                showCounts={driveKey === "drive"}
              />
              <label className="check">
                <input
                  type="checkbox"
                  checked={driveKey === "drive_any"}
                  onChange={(e) =>
                    update((q) => {
                      const v = q.get(driveKey);
                      q.delete("drive");
                      q.delete("drive_any");
                      if (e.target.checked) q.set("swaps", "1");
                      else q.delete("swaps");
                      if (v) q.set(e.target.checked ? "drive_any" : "drive", v);
                    })
                  }
                />
                incl. drivetrain swaps
              </label>
              <Select label="Engine" options={facets.placements} value={query.get("placement")} onChange={(v) => setOne("placement", v)} />
              <Select label="Rarity" options={facets.rarities} value={query.get("rarity")} onChange={(v) => setOne("rarity", v)} />
              <Select label="Obtained from" options={facets.unlock_sources} value={query.get("unlock")} onChange={(v) => setOne("unlock", v)} />
              <Select label="Country" options={facets.countries} value={query.get("country")} onChange={(v) => setOne("country", v)} />
              <label>
                Power
                <select value={query.get("ev") ?? ""} onChange={(e) => setOne("ev", e.target.value)}>
                  <option value="">Any</option>
                  <option value="false">Combustion</option>
                  <option value="true">Electric</option>
                </select>
              </label>
              <label>
                Availability
                <select value={query.get("obtainable") ?? ""} onChange={(e) => setOne("obtainable", e.target.value)}>
                  <option value="">Any</option>
                  <option value="true">Obtainable</option>
                  <option value="false">Unobtainable</option>
                </select>
              </label>
            </div>
            <div className="filter-row">
              <Range label="PI" keys={["pi_min", "pi_max"]} bounds={facets.pi} query={query} onChange={setOne} />
              <Range label="Year" keys={["year_min", "year_max"]} bounds={facets.year} query={query} onChange={setOne} />
              <div className="tabs units">
                {(["metric", "imperial"] as const).map((u) => (
                  <button key={u} className={u === units ? "on" : ""} onClick={() => setOne("units", u === "metric" ? "" : u)}>
                    {u}
                  </button>
                ))}
              </div>
              <button className="link" onClick={() => go("vehicles", new URLSearchParams(units === "imperial" ? "units=imperial" : ""), true)}>
                Clear filters
              </button>
            </div>
          </>
        )}
      </section>
      <section className="panel">
        {page ? (
          <>
            <p className="muted">
              {page.total} of {facets?.cars ?? "?"} cars. Click a column to sort; unknown values always sort last. “≈” marks a
              figure the source itself calls an estimate.
            </p>
            <div className="table-wrap">
              <table className="grid cars">
                <thead>
                  <tr>
                    <th className={sortClass("pi", sort, order)} onClick={() => sortBy(update, "pi", sort, order)}>
                      Class / PI
                    </th>
                    {COLUMNS.map((col) => {
                      const k = col.sortKey ? col.sortKey(units) : col.key;
                      return (
                        <th
                          key={col.key}
                          title={col.title}
                          className={`${sortClass(k, sort, order)} ${col.numeric ? "num" : ""}`}
                          onClick={() => sortBy(update, k, sort, order)}
                        >
                          {col.label}
                        </th>
                      );
                    })}
                  </tr>
                </thead>
                <tbody>
                  {page.items.map((c) => (
                    <tr key={c.id} className="clickable" onClick={() => (window.location.hash = href(`vehicles/${c.id}`))}>
                      <td>
                        <ClassBadge code={c.class_code} pi={c.pi} classes={facets?.classes ?? []} />
                      </td>
                      {COLUMNS.map((col) => (
                        <td key={col.key} className={col.numeric ? "num" : ""}>
                          {col.key === "name" ? <a href={href(`vehicles/${c.id}`)}>{c.name}</a> : col.render(c, units)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {page.import && (
              <p className="muted">
                Source: {page.import.source_name}, file generated {page.import.source_generated ?? "(date not stated)"},
                imported {page.import.finished_at} (import run #{page.import.id}).
              </p>
            )}
          </>
        ) : (
          <p className="muted">Loading…</p>
        )}
      </section>
    </>
  );
}

function sortClass(key: string, sort: string, order: string): string {
  return `sortable ${key === sort ? `sorted ${order}` : ""}`;
}

function sortBy(update: (m: (q: URLSearchParams) => void) => void, key: string, sort: string, order: string) {
  update((q) => {
    q.set("sort", key);
    q.set("order", key === sort && order === "asc" ? "desc" : "asc");
  });
}

function mergeCounts(a: FacetValue[], b: FacetValue[]): FacetValue[] {
  return [...new Set([...a, ...b].map((x) => x.value))].sort().map((v) => ({ value: v, n: 0 }));
}

function Select({
  label,
  options,
  value: v,
  onChange,
  showCounts = true,
}: {
  label: string;
  options: FacetValue[];
  value: string | null;
  onChange: (v: string) => void;
  showCounts?: boolean;
}) {
  return (
    <label>
      {label}
      <select value={v ?? ""} onChange={(e) => onChange(e.target.value)}>
        <option value="">Any</option>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.value}
            {showCounts ? ` (${o.n})` : ""}
          </option>
        ))}
      </select>
    </label>
  );
}

function Range({
  label,
  keys,
  bounds,
  query,
  onChange,
}: {
  label: string;
  keys: [string, string];
  bounds: [number | null, number | null];
  query: URLSearchParams;
  onChange: (k: string, v: string) => void;
}) {
  return (
    <label>
      {label}
      <span className="range">
        {keys.map((k, i) => (
          <input
            key={k + (query.get(k) ?? "")}
            type="number"
            placeholder={bounds[i] === null ? "" : String(bounds[i])}
            defaultValue={query.get(k) ?? ""}
            onBlur={(e) => onChange(k, e.currentTarget.value)}
            onKeyDown={(e) => e.key === "Enter" && onChange(k, e.currentTarget.value)}
          />
        ))}
      </span>
    </label>
  );
}

function ClassChips({
  classes,
  counts,
  selected,
  onToggle,
}: {
  classes: CarClass[];
  counts: FacetValue[];
  selected: string[];
  onToggle: (code: string) => void;
}) {
  const n = Object.fromEntries(counts.map((c) => [c.value, c.n]));
  return (
    <div className="chips">
      {classes.map((c) => (
        <button
          key={c.code}
          className={`chip ${selected.includes(c.code) ? "on" : ""}`}
          style={{ borderColor: c.color ?? undefined }}
          onClick={() => onToggle(c.code)}
          title={`Class ${c.code}: PI up to ${c.max_pi}`}
        >
          <span className="chip-code" style={classStyle(c.color)}>
            {c.code}
          </span>
          {n[c.code] ?? 0}
        </button>
      ))}
    </div>
  );
}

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

export function ClassBadge({ code, pi, classes }: { code: string | null; pi: number | null; classes?: CarClass[] }) {
  const all = useClasses();
  const color = (classes?.length ? classes : all).find((c) => c.code === code)?.color ?? undefined;
  return (
    <span className="pi-badge" style={{ borderColor: color }}>
      <span className="pi-class" style={classStyle(color ?? null)}>
        {code ?? "?"}
      </span>
      <span className="pi-value">{pi ?? MISSING}</span>
    </span>
  );
}

/** Class colours come from the source; the label colour is picked for contrast against them. */
export function classStyle(color: string | null): React.CSSProperties | undefined {
  if (!color || !/^#[0-9a-f]{6}$/i.test(color)) return undefined;
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16) / 255);
  const lin = (c: number) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  const lum = 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
  return { background: color, color: lum > 0.179 ? "#000" : "#fff" };
}
