import { useEffect, useMemo, useState } from "react";
import { api, type CarListItem, type CarsPage, type Facets, type FacetValue } from "./api";
import { CarCard, ClassBadge, RATING_KEYS, classStyle, credits, power, speed, weight, type Units } from "./Cards";
import { MISSING, num, value } from "./format";
import { PageHeader, Segmented, SearchIcon } from "./Layout";
import { go, href } from "./router";

export { ClassBadge, classStyle, useClasses } from "./Cards";

// Car list in the reference site's shape: title + count, a compact filter bar (search, manufacturer, class, year,
// drivetrain, sort), "more filters" for the rest, cards or table, and "Show more" paging. All filtering and sorting run
// in the local API; filters live in the URL so the back button and a copied link restore them.

export const PAGE = 30;

export const SORTS: { label: string; sort: string; order: "asc" | "desc" }[] = [
  { label: "Name (A–Z)", sort: "name", order: "asc" },
  { label: "Name (Z–A)", sort: "name", order: "desc" },
  { label: "PI (high → low)", sort: "pi", order: "desc" },
  { label: "PI (low → high)", sort: "pi", order: "asc" },
  { label: "Year (newest)", sort: "year", order: "desc" },
  { label: "Year (oldest)", sort: "year", order: "asc" },
  { label: "Power (high → low)", sort: "power_kw", order: "desc" },
  { label: "Top speed (high → low)", sort: "top_kph", order: "desc" },
  { label: "0-60 (quickest)", sort: "t0_60_s", order: "asc" },
  { label: "Weight (lightest)", sort: "mass_kg", order: "asc" },
  { label: "Price (high → low)", sort: "price_cr", order: "desc" },
  { label: "Price (low → high)", sort: "price_cr", order: "asc" },
];

interface Column {
  key: keyof CarListItem;
  label: string;
  group: "basic" | "performance" | "technical" | "ratings";
  title?: string;
  render: (c: CarListItem, units: Units) => string;
  sortKey?: (units: Units) => keyof CarListItem;
  numeric?: boolean;
}

const COLUMNS: Column[] = [
  { key: "year", label: "Year", group: "basic", render: (c) => (c.year === null ? MISSING : String(c.year)), numeric: true },
  { key: "make", label: "Make", group: "basic", render: (c) => value(c.make) },
  { key: "type", label: "Type", group: "basic", render: (c) => value(c.type) },
  { key: "drive", label: "Drive", group: "basic", render: (c) => value(c.drive) },
  { key: "price_cr", label: "Price", group: "basic", render: (c) => credits(c.price_cr), numeric: true },
  { key: "unlock_source", label: "Obtained from", group: "basic", render: (c) => value(c.unlock_source) },
  { key: "max_pi", label: "Max PI", group: "basic", title: "Highest PI the source lists for this car fully upgraded", render: (c) => (c.max_pi === null ? MISSING : `${c.max_class ?? ""} ${c.max_pi}`.trim()), numeric: true },
  { key: "top_kph", label: "Top speed", group: "performance", render: (c, u) => speed(c, u), sortKey: (u) => (u === "metric" ? "top_kph" : "top_mph"), numeric: true },
  {
    key: "t0_60_s",
    label: "0-60 ≈",
    group: "performance",
    title: "0-60 mph. The source converts this from game data to the stats screen and calls it an estimate.",
    render: (c) => (c.t0_60_s === null ? MISSING : `${num(c.t0_60_s, 1)} s`),
    numeric: true,
  },
  { key: "power_hp", label: "Power", group: "technical", render: (c, u) => power(c, u), sortKey: (u) => (u === "metric" ? "power_kw" : "power_hp"), numeric: true },
  {
    key: "torque_nm",
    label: "Torque",
    group: "technical",
    render: (c, u) => {
      const v = u === "metric" ? c.torque_nm : c.torque_lbft;
      return v === null ? MISSING : `${num(v)} ${u === "metric" ? "N·m" : "lb-ft"}`;
    },
    sortKey: (u) => (u === "metric" ? "torque_nm" : "torque_lbft"),
    numeric: true,
  },
  { key: "mass_kg", label: "Weight", group: "technical", render: (c, u) => weight(c, u), sortKey: (u) => (u === "metric" ? "mass_kg" : "mass_lb"), numeric: true },
  { key: "front_pct", label: "Front %", group: "technical", render: (c) => (c.front_pct === null ? MISSING : `${num(c.front_pct)} %`), numeric: true },
  { key: "engine", label: "Engine", group: "technical", render: (c) => value(c.engine) },
  ...RATING_KEYS.map(
    (r): Column => ({ key: r.key, label: r.short, title: `${r.label} rating`, group: "ratings", render: (c) => num(c[r.key], 1), numeric: true }),
  ),
];

const GROUPS = [
  { value: "basic", label: "Basic" },
  { value: "performance", label: "Performance" },
  { value: "technical", label: "Technical" },
  { value: "ratings", label: "Ratings" },
] as const;

// Filter keys passed straight to the API. "units", "view", "cols" and "swaps" are page settings.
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

// Filters that live behind "More filters" (counted on the button).
const MORE_KEYS = ["type", "rarity", "unlock", "placement", "country", "ev", "obtainable", "pi_min", "pi_max"];

const LABELS: Record<string, string> = {
  q: "Search",
  cls: "Class",
  make: "Make",
  type: "Type",
  drive: "Drive",
  drive_any: "Drive (incl. swaps)",
  rarity: "Rarity",
  unlock: "Obtained from",
  placement: "Engine",
  country: "Country",
  ev: "Power",
  obtainable: "Availability",
  pi_min: "PI ≥",
  pi_max: "PI ≤",
  year_min: "Year ≥",
  year_max: "Year ≤",
};

export function apiQuery(query: URLSearchParams, limit = PAGE): URLSearchParams {
  const out = new URLSearchParams();
  for (const k of API_KEYS) for (const v of query.getAll(k)) if (v !== "") out.append(k, v);
  if (!out.has("sort")) out.set("sort", "name");
  out.set("limit", String(Math.min(1000, limit)));
  return out;
}

/** Active filters as removable chips: [key, value, label]. */
export function activeFilters(query: URLSearchParams): [string, string, string][] {
  const out: [string, string, string][] = [];
  for (const k of API_KEYS) {
    if (k === "sort" || k === "order") continue;
    for (const v of query.getAll(k)) {
      if (v === "") continue;
      const shown = k === "ev" ? (v === "true" ? "Electric" : "Combustion") : k === "obtainable" ? (v === "true" ? "Obtainable" : "Unobtainable") : v;
      out.push([k, v, `${LABELS[k] ?? k}: ${shown}`]);
    }
  }
  return out;
}

export function Vehicles({ query }: { query: URLSearchParams }) {
  const [facets, setFacets] = useState<Facets | null>(null);
  const [page, setPage] = useState<CarsPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [shown, setShown] = useState(PAGE);
  const [more, setMore] = useState(() => MORE_KEYS.some((k) => query.has(k)));
  const units: Units = query.get("units") === "imperial" ? "imperial" : "metric";
  const view = query.get("view") === "table" ? "table" : "cards";
  const cols = (query.get("cols") ?? "basic") as Column["group"];
  const filterKey = useMemo(() => apiQuery(query, 0).toString(), [query]);
  const apiQ = useMemo(() => apiQuery(query, shown).toString(), [query, shown]);

  useEffect(() => {
    api
      .facets()
      .then(setFacets)
      .catch((e: unknown) => setError(String(e)));
  }, []);
  // A new filter starts again from the first page.
  useEffect(() => setShown(PAGE), [filterKey]);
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

  const header = (
    <PageHeader
      eyebrow="Browse Cars"
      title="Forza Horizon 6 Car List"
      sub={facets ? `${num(facets.cars)} vehicles in your local database` : undefined}
      crumbs={[{ label: "Cars" }]}
    />
  );

  if (error) {
    return (
      <>
        {header}
        <div className="panel">
          <p className="error">{error}</p>
          <p>
            If no cars are imported yet, run <code>uv run fh6 data fetch</code> (or <code>uv run fh6 data import</code> for a file
            already downloaded).
          </p>
        </div>
      </>
    );
  }
  if (facets && facets.cars === 0) {
    return (
      <>
        {header}
        <div className="panel">
          No cars imported yet. Run <code>uv run fh6 data import</code>.
        </div>
      </>
    );
  }

  const sort = query.get("sort") ?? "name";
  const order = query.get("order") ?? "asc";
  const sortIdx = SORTS.findIndex((s) => s.sort === sort && s.order === order);
  const driveKey = query.get("swaps") === "1" ? "drive_any" : "drive";
  const chips = activeFilters(query);
  const moreCount = MORE_KEYS.filter((k) => query.has(k)).length;
  const classes = facets?.classes ?? [];

  return (
    <>
      {header}
      <section className="filterbar">
        <div className="filterbar-main">
          <label className="searchbox">
            <SearchIcon />
            <input
              key={query.get("q") ?? ""}
              placeholder="Search name, make, model, engine"
              defaultValue={query.get("q") ?? ""}
              onKeyDown={(e) => e.key === "Enter" && setOne("q", e.currentTarget.value.trim())}
              onBlur={(e) => e.currentTarget.value.trim() !== (query.get("q") ?? "") && setOne("q", e.currentTarget.value.trim())}
            />
          </label>
          {facets && (
            <>
              <Select label="Manufacturer" any="All makes" options={facets.makes} value={query.get("make")} onChange={(v) => setOne("make", v)} />
              <label className="field">
                <span>Class</span>
                <select value={query.getAll("cls").length === 1 ? query.get("cls")! : ""} onChange={(e) => setOne("cls", e.target.value)}>
                  <option value="">{query.getAll("cls").length > 1 ? `${query.getAll("cls").length} classes` : "All classes"}</option>
                  {facets.classes.map((c) => (
                    <option key={c.code} value={c.code}>
                      {c.code} (≤ {c.max_pi}) · {facets.class_counts.find((x) => x.value === c.code)?.n ?? 0}
                    </option>
                  ))}
                </select>
              </label>
              <Range label="Year" keys={["year_min", "year_max"]} bounds={facets.year} query={query} onChange={setOne} />
              <Select
                label="Drivetrain"
                any="All drivetrains"
                options={driveKey === "drive_any" ? mergeCounts(facets.drives, facets.drive_swaps) : facets.drives}
                value={query.get(driveKey)}
                onChange={(v) => setOne(driveKey, v)}
                showCounts={driveKey === "drive"}
              />
              <label className="field">
                <span>Sort</span>
                <select
                  value={sortIdx < 0 ? "" : String(sortIdx)}
                  onChange={(e) =>
                    update((q) => {
                      const s = SORTS[Number(e.target.value)];
                      q.set("sort", s.sort);
                      q.set("order", s.order);
                    })
                  }
                >
                  {sortIdx < 0 && <option value="">Column: {sort} ({order})</option>}
                  {SORTS.map((s, i) => (
                    <option key={s.label} value={i}>
                      {s.label}
                    </option>
                  ))}
                </select>
              </label>
              <button className={`btn ghost ${more ? "on" : ""}`} onClick={() => setMore(!more)} aria-expanded={more}>
                More filters{moreCount ? ` (${moreCount})` : ""}
              </button>
            </>
          )}
        </div>
        {facets && more && (
          <div className="filterbar-more">
            <Select label="Car type" any="All types" options={facets.types} value={query.get("type")} onChange={(v) => setOne("type", v)} />
            <Select label="Country" any="All countries" options={facets.countries} value={query.get("country")} onChange={(v) => setOne("country", v)} />
            <Select label="Rarity" any="Any rarity" options={facets.rarities} value={query.get("rarity")} onChange={(v) => setOne("rarity", v)} />
            <Select label="Obtained from" any="Any source" options={facets.unlock_sources} value={query.get("unlock")} onChange={(v) => setOne("unlock", v)} />
            <Select label="Engine placement" any="Any" options={facets.placements} value={query.get("placement")} onChange={(v) => setOne("placement", v)} />
            <label className="field">
              <span>Power</span>
              <select value={query.get("ev") ?? ""} onChange={(e) => setOne("ev", e.target.value)}>
                <option value="">Any</option>
                <option value="false">Combustion</option>
                <option value="true">Electric</option>
              </select>
            </label>
            <label className="field">
              <span>Availability</span>
              <select value={query.get("obtainable") ?? ""} onChange={(e) => setOne("obtainable", e.target.value)}>
                <option value="">Any</option>
                <option value="true">Obtainable</option>
                <option value="false">Unobtainable</option>
              </select>
            </label>
            <Range label="PI" keys={["pi_min", "pi_max"]} bounds={facets.pi} query={query} onChange={setOne} />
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
              Drivetrain filter includes swaps
            </label>
          </div>
        )}
        {facets && (
          <div className="classstrip" role="group" aria-label="Classes">
            {facets.classes.map((c) => {
              const on = query.getAll("cls").includes(c.code);
              return (
                <button
                  key={c.code}
                  className={`classchip ${on ? "on" : ""}`}
                  style={{ borderColor: on ? (c.color ?? undefined) : undefined }}
                  title={`Class ${c.code}: PI up to ${c.max_pi}. Click to add or remove.`}
                  onClick={() =>
                    update((q) => {
                      const cur = q.getAll("cls");
                      q.delete("cls");
                      for (const x of on ? cur.filter((x) => x !== c.code) : [...cur, c.code]) q.append("cls", x);
                    })
                  }
                >
                  <span className="chip-code" style={classStyle(c.color)}>
                    {c.code}
                  </span>
                  {facets.class_counts.find((x) => x.value === c.code)?.n ?? 0}
                </button>
              );
            })}
          </div>
        )}
      </section>

      <div className="resultbar">
        <div className="resultbar-left">
          <strong>{page ? `Showing ${num(Math.min(page.items.length, page.total))} of ${num(page.total)}` : "Loading…"}</strong>
          {chips.map(([k, v, label]) => (
            <button
              key={k + v}
              className="fchip"
              onClick={() =>
                update((q) => {
                  const rest = q.getAll(k).filter((x) => x !== v);
                  q.delete(k);
                  for (const x of rest) q.append(k, x);
                })
              }
              title="Remove filter"
            >
              {label} <span aria-hidden>×</span>
            </button>
          ))}
          {chips.length > 0 && (
            <button className="btn link" onClick={() => go("vehicles", keepSettings(query), true)}>
              Clear all
            </button>
          )}
        </div>
        <div className="resultbar-right">
          {view === "table" && (
            <Segmented label="Column group" value={cols} options={GROUPS.map((g) => ({ ...g }))} onChange={(v) => setOne("cols", v === "basic" ? "" : v)} />
          )}
          <Segmented label="Units" value={units} options={[{ value: "metric", label: "Metric" }, { value: "imperial", label: "Imperial" }]} onChange={(v) => setOne("units", v === "metric" ? "" : v)} />
          <Segmented label="View" value={view} options={[{ value: "cards", label: "▦ Cards" }, { value: "table", label: "☰ Table" }]} onChange={(v) => setOne("view", v === "cards" ? "" : v)} />
        </div>
      </div>

      {page && page.items.length === 0 && <div className="empty">No cars match these filters.</div>}
      {page &&
        (view === "cards" ? (
          <div className="cardgrid">
            {page.items.map((c) => (
              <CarCard key={c.id} car={c} units={units} classes={classes} />
            ))}
          </div>
        ) : (
          <CarTable items={page.items} units={units} group={cols} sort={sort} order={order} onSort={(k) => sortBy(update, k, sort, order)} />
        ))}
      {page && page.items.length < page.total && (
        <div className="loadmore">
          <button className="btn" onClick={() => setShown(shown + PAGE)}>
            Show more
          </button>
          <button className="btn ghost" onClick={() => setShown(1000)}>
            Show all {num(page.total)}
          </button>
        </div>
      )}
      {page?.import && (
        <p className="provenance">
          Source: {page.import.source_name}, file generated {page.import.source_generated ?? "(date not stated)"}, imported{" "}
          {page.import.finished_at} (import run #{page.import.id}). “≈” marks a figure the source itself calls an estimate.
        </p>
      )}
    </>
  );
}

function keepSettings(query: URLSearchParams): URLSearchParams {
  const q = new URLSearchParams();
  for (const k of ["units", "view", "cols", "sort", "order"]) {
    const v = query.get(k);
    if (v) q.set(k, v);
  }
  return q;
}

function CarTable({
  items,
  units,
  group,
  sort,
  order,
  onSort,
}: {
  items: CarListItem[];
  units: Units;
  group: Column["group"];
  sort: string;
  order: string;
  onSort: (k: string) => void;
}) {
  const cols = COLUMNS.filter((c) => c.group === group);
  return (
    <div className="table-wrap tablecard">
      <table className="grid cars">
        <thead>
          <tr>
            <th className={sortClass("name", sort, order)} onClick={() => onSort("name")}>
              Vehicle
            </th>
            <th className={sortClass("pi", sort, order)} onClick={() => onSort("pi")}>
              Class / PI
            </th>
            {cols.map((col) => {
              const k = col.sortKey ? col.sortKey(units) : col.key;
              return (
                <th key={col.key} title={col.title} className={`${sortClass(k, sort, order)} ${col.numeric ? "num" : ""}`} onClick={() => onSort(k)}>
                  {col.label}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {items.map((c) => (
            <tr key={c.id} className="clickable" onClick={() => (window.location.hash = href(`vehicles/${c.id}`))}>
              <td>
                <a href={href(`vehicles/${c.id}`)}>{c.name}</a>
              </td>
              <td>
                <ClassBadge code={c.class_code} pi={c.pi} />
              </td>
              {cols.map((col) => (
                <td key={col.key} className={col.numeric ? "num" : ""}>
                  {col.render(c, units)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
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
  any,
  options,
  value: v,
  onChange,
  showCounts = true,
}: {
  label: string;
  any: string;
  options: FacetValue[];
  value: string | null;
  onChange: (v: string) => void;
  showCounts?: boolean;
}) {
  return (
    <label className="field">
      <span>{label}</span>
      <select value={v ?? ""} onChange={(e) => onChange(e.target.value)}>
        <option value="">{any}</option>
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
    <label className="field">
      <span>{label}</span>
      <span className="range">
        {keys.map((k, i) => (
          <input
            key={k + (query.get(k) ?? "")}
            type="number"
            aria-label={`${label} ${i === 0 ? "from" : "to"}`}
            placeholder={bounds[i] === null ? (i === 0 ? "from" : "to") : String(bounds[i])}
            defaultValue={query.get(k) ?? ""}
            onBlur={(e) => e.currentTarget.value !== (query.get(k) ?? "") && onChange(k, e.currentTarget.value)}
            onKeyDown={(e) => e.key === "Enter" && onChange(k, e.currentTarget.value)}
          />
        ))}
      </span>
    </label>
  );
}
