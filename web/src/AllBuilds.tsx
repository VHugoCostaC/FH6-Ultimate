import { useEffect, useMemo, useState, type CSSProperties, type ReactNode } from "react";
import { buildDbApi, type BuildDbFacets, type BuildDbPage, type BuildDbRow, type FacetValue } from "./api";
import { CarPicker } from "./Browse";
import { ClassBadge, classColor, classStyle, modelTitle, useClasses } from "./Cards";
import { MISSING, num } from "./format";
import { PageHeader, SearchIcon, Segmented } from "./Layout";
import { calcLink } from "./Optimizer";
import { go, href } from "./router";

// "All builds": the build database in the reference site's shape. One row per build, filters (search, class,
// drivetrain, car type, tyre compound, manufacturer, country, advanced), column groups (Basic / Limitations /
// Performance / Technical / Simulation), metric/imperial, table/cards, 100 per page, compare and favourites.
//
// The rows come from our own recommender and the user's saved builds. Values our engine does not model for a modified
// build (ratings, acceleration, braking, grip, balance, front weight) are shown as missing, never as the stock value.

export const BUILD_PAGE = 100;
type Units = "metric" | "imperial";
type Group = "basic" | "limits" | "performance" | "technical" | "simulation";
const GROUPS: { value: Group; label: string }[] = [
  { value: "basic", label: "Basic" },
  { value: "limits", label: "Limitations" },
  { value: "performance", label: "Performance" },
  { value: "technical", label: "Technical" },
  { value: "simulation", label: "Simulation" },
];
const DEFAULT_GROUPS: Group[] = ["basic", "technical"];
const NOT_MODELLED = "Not modelled for modified builds. The stock value is on the car page.";

const KW_TO_HP = 1000 / 745.699872;
const KG_TO_LB = 1 / 0.45359237;
const NM_TO_LBFT = 1 / 1.3558179483;

/** A figure that may be a range (torque-gain rule not verified). */
export function rangeText(v: number | null, lo: number | null, hi: number | null, k: number, unit: string, digits = 0): string {
  if (v !== null) return `${num(v * k, digits)} ${unit}`;
  if (lo !== null && hi !== null) {
    const a = num(lo * k, digits);
    const b = num(hi * k, digits);
    return a === b ? `${a} ${unit}` : `${a}–${b} ${unit}`;
  }
  return MISSING;
}

/** Power-to-weight: kW per tonne (metric) or lb per hp (imperial). Uses the lower end of a power range. */
export function pwText(b: Pick<BuildDbRow, "power_kw" | "power_kw_low" | "mass_kg">, u: Units): string {
  const p = b.power_kw ?? b.power_kw_low;
  if (p === null || b.mass_kg === null || p <= 0 || b.mass_kg <= 0) return MISSING;
  return u === "metric" ? `${num((p / b.mass_kg) * 1000, 0)} kW/t` : `${num((b.mass_kg * KG_TO_LB) / (p * KW_TO_HP), 2)} lb/hp`;
}

export function piLabel(b: Pick<BuildDbRow, "pi" | "pi_low" | "pi_high" | "pi_status">): string {
  if (b.pi === null) return "PI unknown";
  const range = b.pi_low !== null && b.pi_high !== null && b.pi_low !== b.pi_high ? ` (${b.pi_low}–${b.pi_high})` : "";
  if (b.pi_status === "ESTIMATED") return `≈ ${b.pi} estimated${range}`;
  if (b.pi_status === "MEASURED") return `${b.pi} measured in game`;
  if (b.pi_status === "STOCK") return `${b.pi} stock`;
  return String(b.pi);
}

interface Col {
  key: string;
  label: string;
  group: Group;
  sort?: string;
  num?: boolean;
  missing?: boolean; // never available for a modified build
  title?: string;
  render: (b: BuildDbRow, u: Units) => ReactNode;
}

const dash = () => <span className="nm">{MISSING}</span>;

const COLS: Col[] = [
  { key: "drive", label: "Drive", group: "basic", sort: "drive", render: (b) => b.drive ?? MISSING },
  { key: "make", label: "Make", group: "basic", sort: "make", render: (b) => b.make ?? MISSING },
  { key: "type", label: "Type", group: "basic", sort: "type", render: (b) => b.type ?? MISSING },
  { key: "tire", label: "Tire", group: "basic", sort: "tire", title: "Tyre compound chosen in the build", render: (b) => b.tire_compound ?? MISSING },
  { key: "cost", label: "Cost", group: "basic", sort: "cost", num: true, render: (b) => (b.cost_cr === null ? MISSING : `${num(b.cost_cr)} CR`) },
  { key: "upgrades", label: "Upgrades", group: "limits", sort: "upgrades", num: true, title: "Parts and conversions changed from stock", render: (b) => String(b.upgrade_count) },
  { key: "swap", label: "Swaps", group: "limits", render: (b) => [b.engine, b.aspiration].filter(Boolean).join(" · ") || "—" },
  { key: "dlc", label: "DLC", group: "limits", render: (b) => (b.dlc && b.dlc !== "no" ? (b.dlc === "yes" ? "Yes" : b.dlc) : b.dlc === "no" ? "No" : MISSING) },
  { key: "rare", label: "Rare", group: "limits", missing: true, title: "Rare-part flag: not in our data", render: dash },
  ...["SPD", "HND", "ACC", "LCH", "BRK", "OFF"].map((k): Col => ({ key: k, label: k, group: "performance", num: true, missing: true, title: NOT_MODELLED, render: dash })),
  { key: "power", label: "Power", group: "technical", sort: "power", num: true, render: (b, u) => rangeText(b.power_kw, b.power_kw_low, b.power_kw_high, u === "metric" ? 1 : KW_TO_HP, u === "metric" ? "kW" : "hp") },
  { key: "torque", label: "Torque", group: "technical", sort: "torque", num: true, render: (b, u) => rangeText(b.torque_nm, b.torque_nm_low, b.torque_nm_high, u === "metric" ? 1 : NM_TO_LBFT, u === "metric" ? "N·m" : "lb-ft") },
  {
    key: "mass",
    label: "Weight",
    group: "technical",
    sort: "mass",
    num: true,
    render: (b, u) => (
      <>
        {b.mass_kg === null ? MISSING : `${num(b.mass_kg * (u === "metric" ? 1 : KG_TO_LB))} ${u === "metric" ? "kg" : "lb"}`}
        {b.mass_status === "ESTIMATED" && <span className="est" title="Weight after weight-reduction parts is estimated">≈</span>}
      </>
    ),
  },
  { key: "pw", label: "P/W", group: "technical", sort: "pw", num: true, title: "Power-to-weight", render: (b, u) => pwText(b, u) },
  { key: "disp", label: "Displ.", group: "technical", sort: "displacement", num: true, title: "Engine displacement (unknown after an engine swap)", render: (b) => (b.displacement_l === null ? MISSING : `${num(b.displacement_l, 1)} L`) },
  ...[
    ["front", "Front %"],
    ["mech", "Mech bal."],
    ["aero", "Aero bal."],
    ["aeroeff", "Aero eff."],
  ].map(([k, l]): Col => ({ key: k, label: l, group: "technical", num: true, missing: true, title: NOT_MODELLED, render: dash })),
  ...[
    ["t60", "0-60"],
    ["t100", "0-100"],
    ["vmax", "Top speed"],
    ["b60", "60-0"],
    ["b100", "100-0"],
    ["g60", "G@60"],
    ["g120", "G@120"],
  ].map(([k, l]): Col => ({ key: k, label: l, group: "simulation", num: true, missing: true, title: NOT_MODELLED, render: dash })),
];

const API_KEYS = ["q", "cls", "drive", "type", "make", "country", "tire", "pi_status", "source", "pi_min", "pi_max", "max_cost", "sort", "order"];
const ADV_KEYS = ["pi_status", "source", "pi_min", "pi_max", "max_cost"];

export function buildQuery(query: URLSearchParams, limit: number, carId?: number): URLSearchParams {
  const out = new URLSearchParams();
  for (const k of API_KEYS) for (const v of query.getAll(k)) if (v !== "") out.append(k, v);
  if (!out.has("sort")) {
    out.set("sort", "pi");
    out.set("order", "desc");
  }
  if (carId !== undefined) out.set("car_id", String(carId));
  out.set("limit", String(Math.min(500, limit)));
  return out;
}

// Favourites are a per-browser convenience (localStorage); the page works without them.
const FAV_KEY = "fh6.buildFavourites";
function loadFavs(): string[] {
  try {
    const v = JSON.parse(localStorage.getItem(FAV_KEY) ?? "[]");
    return Array.isArray(v) ? v.filter((x) => typeof x === "string") : [];
  } catch {
    return [];
  }
}
function saveFavs(f: string[]) {
  try {
    localStorage.setItem(FAV_KEY, JSON.stringify(f));
  } catch {
    /* storage unavailable: favourites last for this page view only */
  }
}

export function AllBuilds({ query, path, carId, embedded }: { query: URLSearchParams; path: string; carId?: number; embedded?: boolean }) {
  const [facets, setFacets] = useState<BuildDbFacets | null>(null);
  const [page, setPage] = useState<BuildDbPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [shown, setShown] = useState(BUILD_PAGE);
  const [adv, setAdv] = useState(() => ADV_KEYS.some((k) => query.has(k)));
  const [favs, setFavs] = useState<string[]>(loadFavs);
  const [picked, setPicked] = useState<number[]>([]);
  const [busy, setBusy] = useState(false);
  const [reload, setReload] = useState(0);
  const classes = useClasses();
  const units: Units = query.get("units") === "imperial" ? "imperial" : "metric";
  const view = query.get("view") === "cards" ? "cards" : "table";
  const groups = (query.get("cols")?.split(",").filter((g) => GROUPS.some((x) => x.value === g)) as Group[] | undefined) ?? DEFAULT_GROUPS;
  const favOnly = query.get("fav") === "1";
  const filterKey = useMemo(() => buildQuery(query, 0, carId).toString(), [query, carId]);
  const apiQ = useMemo(() => buildQuery(query, shown, carId).toString(), [query, shown, carId]);

  useEffect(() => {
    buildDbApi.facets().then(setFacets).catch((e: unknown) => setError(String(e)));
  }, [reload]);
  useEffect(() => setShown(BUILD_PAGE), [filterKey]);
  useEffect(() => {
    let live = true;
    buildDbApi
      .list(new URLSearchParams(apiQ))
      .then((p) => live && setPage(p))
      .catch((e: unknown) => live && setError(String(e)));
    return () => {
      live = false;
    };
  }, [apiQ, reload]);

  const update = (mut: (q: URLSearchParams) => void) => {
    const q = new URLSearchParams(query);
    mut(q);
    go(path, q, true);
  };
  const setOne = (k: string, v: string) =>
    update((q) => {
      q.delete(k);
      if (v !== "") q.set(k, v);
    });
  const toggleFav = (fp: string) => {
    const next = favs.includes(fp) ? favs.filter((x) => x !== fp) : [...favs, fp];
    setFavs(next);
    saveFavs(next);
  };
  const togglePick = (id: number) => setPicked(picked.includes(id) ? picked.filter((x) => x !== id) : picked.length < 4 ? [...picked, id] : picked);
  const generate = (id: number) => {
    setBusy(true);
    buildDbApi
      .generateCar(id)
      .then(() => setReload((r) => r + 1))
      .catch((e: unknown) => setError(String(e)))
      .finally(() => setBusy(false));
  };

  const sort = query.get("sort") ?? "pi";
  const order = query.get("order") ?? "desc";
  const cols = COLS.filter((c) => groups.includes(c.group));
  const items = (page?.items ?? []).filter((b) => !favOnly || favs.includes(b.fingerprint));
  const pickedRows = (page?.items ?? []).filter((b) => picked.includes(b.id));
  const run = page?.run ?? facets?.run ?? null;

  const header = embedded ? null : (
    <PageHeader
      eyebrow="Forza Horizon 6 · Build & Upgrade Database"
      title="All Builds"
      sub={
        facets
          ? `Database of ${num(facets.total)} builds across ${num(facets.cars)} cars: the best part combinations our recommender found for every class, plus your saved builds.`
          : undefined
      }
      crumbs={[{ label: "Upgrades" }, { label: "All builds" }]}
    />
  );

  if (error)
    return (
      <>
        {header}
        <p className="panel error">{error}</p>
      </>
    );

  if (page && page.total_all === 0)
    return (
      <>
        {header}
        <section className="panel">
          <h2>The build database is empty</h2>
          <p>
            Fill it once for every car with <code>uv run fh6 builds generate</code> (it runs the recommender for each car and class cap and uses
            several processes). Or generate one car now:
          </p>
          {carId !== undefined ? (
            <button className="btn primary" disabled={busy} onClick={() => generate(carId)}>
              {busy ? "Generating…" : "Generate builds for this car"}
            </button>
          ) : (
            <div className="compare-pick">
              <CarPicker onPick={(id) => generate(id)} placeholder={busy ? "Generating…" : "Generate builds for a car: type a name…"} />
            </div>
          )}
        </section>
      </>
    );

  return (
    <>
      {header}
      {!embedded && <UpgradeTabs active="all" />}
      <section className="filterbar">
        <div className="filterbar-main">
          <label className="searchbox">
            <SearchIcon />
            <input
              key={query.get("q") ?? ""}
              defaultValue={query.get("q") ?? ""}
              placeholder={carId ? "Search parts in these builds" : "Search car or part"}
              onKeyDown={(e) => e.key === "Enter" && setOne("q", e.currentTarget.value.trim())}
              onBlur={(e) => e.currentTarget.value.trim() !== (query.get("q") ?? "") && setOne("q", e.currentTarget.value.trim())}
            />
          </label>
          {facets && (
            <>
              <Pick label="Drivetrain" any="All" options={facets.drives} value={query.get("drive")} onChange={(v) => setOne("drive", v)} />
              {!carId && <Pick label="Car type" any="All types" options={facets.types} value={query.get("type")} onChange={(v) => setOne("type", v)} />}
              <Pick label="Tire compound" any="All compounds" options={facets.tires} value={query.get("tire")} onChange={(v) => setOne("tire", v)} />
              {!carId && <Pick label="Manufacturer" any="All makes" options={facets.makes} value={query.get("make")} onChange={(v) => setOne("make", v)} />}
              {!carId && <Pick label="Country" any="All countries" options={facets.countries} value={query.get("country")} onChange={(v) => setOne("country", v)} />}
              <button className={`btn ghost ${adv ? "on" : ""}`} onClick={() => setAdv(!adv)} aria-expanded={adv}>
                Advanced filters{ADV_KEYS.filter((k) => query.has(k)).length ? ` (${ADV_KEYS.filter((k) => query.has(k)).length})` : ""}
              </button>
            </>
          )}
        </div>
        {facets && adv && (
          <div className="filterbar-more">
            <label className="field">
              <span>PI</span>
              <span className="range">
                {(["pi_min", "pi_max"] as const).map((k, i) => (
                  <input key={k + (query.get(k) ?? "")} type="number" placeholder={i ? "to" : "from"} defaultValue={query.get(k) ?? ""} onBlur={(e) => e.currentTarget.value !== (query.get(k) ?? "") && setOne(k, e.currentTarget.value)} onKeyDown={(e) => e.key === "Enter" && setOne(k, e.currentTarget.value)} />
                ))}
              </span>
            </label>
            <label className="field">
              <span>Max cost (CR)</span>
              <input key={query.get("max_cost") ?? ""} type="number" placeholder="no limit" defaultValue={query.get("max_cost") ?? ""} onBlur={(e) => e.currentTarget.value !== (query.get("max_cost") ?? "") && setOne("max_cost", e.currentTarget.value)} />
            </label>
            <Pick label="PI is" any="Any" options={facets.pi_statuses} value={query.get("pi_status")} onChange={(v) => setOne("pi_status", v)} />
            <Pick label="Source" any="All builds" options={facets.sources} value={query.get("source")} onChange={(v) => setOne("source", v)} />
            <label className="check">
              <input type="checkbox" checked={favOnly} onChange={(e) => setOne("fav", e.target.checked ? "1" : "")} /> Favourites only ({favs.length})
            </label>
          </div>
        )}
        {facets && (
          <div className="classstrip" role="group" aria-label="Class">
            {facets.classes.map((c) => {
              const on = query.getAll("cls").includes(c.code);
              const n = facets.class_counts.find((x) => x.value === c.code)?.n ?? 0;
              return (
                <button
                  key={c.code}
                  className={`classchip ${on ? "on" : ""}`}
                  style={{ borderColor: on ? (c.color ?? undefined) : undefined }}
                  title={`Builds whose PI puts them in class ${c.code}`}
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
                  {num(n)}
                </button>
              );
            })}
          </div>
        )}
      </section>

      <div className="resultbar">
        <div className="resultbar-left">
          <strong>{page ? `${num(Math.min(items.length, page.total))} of ${num(page.total)}` : "Loading…"}</strong>
          <div className="groupchips" role="group" aria-label="Column groups">
            {GROUPS.map((g) => {
              const on = groups.includes(g.value);
              return (
                <button
                  key={g.value}
                  className={`catchip ${on ? "on" : ""}`}
                  aria-pressed={on}
                  onClick={() => {
                    const next = on ? groups.filter((x) => x !== g.value) : [...groups, g.value];
                    setOne("cols", next.join(",") === DEFAULT_GROUPS.join(",") ? "" : next.join(",") || "basic");
                  }}
                >
                  {g.label}
                </button>
              );
            })}
          </div>
        </div>
        <div className="resultbar-right">
          {picked.length > 0 && (
            <button className="btn primary" onClick={() => document.getElementById("build-compare")?.scrollIntoView({ behavior: "smooth" })}>
              Compare ({picked.length})
            </button>
          )}
          {carId !== undefined && (
            <button className="btn ghost" disabled={busy} onClick={() => generate(carId)} title="Run the recommender again for this car">
              {busy ? "Generating…" : "Regenerate"}
            </button>
          )}
          <Segmented label="Units" value={units} options={[{ value: "imperial", label: "Imperial" }, { value: "metric", label: "Metric" }]} onChange={(v) => setOne("units", v === "metric" ? "" : v)} />
          <Segmented label="View" value={view} options={[{ value: "table", label: "☰ Table" }, { value: "cards", label: "▦ Cards" }]} onChange={(v) => setOne("view", v === "table" ? "" : v)} />
        </div>
      </div>

      {(groups.includes("performance") || groups.includes("simulation")) && (
        <p className="panel notice slim">
          Ratings and simulation figures (acceleration, braking, grip, top speed) are not modelled for modified builds, so those columns stay
          empty. The stock values are on each car page.
        </p>
      )}

      {page && items.length === 0 && <div className="empty">No builds match these filters.</div>}
      {page && items.length > 0 && view === "table" && (
        <div className="table-wrap tablecard buildtable">
          <table className="grid cars">
            <thead>
              <tr>
                <th className="sel" title="Compare (up to 4)">⇄</th>
                <th className="sel" title="Favourite">★</th>
                <Th label="Vehicle" k="name" sort={sort} order={order} onSort={(k, o) => update((q) => (q.set("sort", k), q.set("order", o)))} />
                <Th label="Class / PI" k="pi" sort={sort} order={order} onSort={(k, o) => update((q) => (q.set("sort", k), q.set("order", o)))} />
                {cols.map((c) =>
                  c.sort ? (
                    <Th key={c.key} label={c.label} k={c.sort} title={c.title} numeric={c.num} sort={sort} order={order} onSort={(k, o) => update((q) => (q.set("sort", k), q.set("order", o)))} />
                  ) : (
                    <th key={c.key} className={`${c.num ? "num" : ""} ${c.missing ? "nmh" : ""}`} title={c.title}>
                      {c.label}
                    </th>
                  ),
                )}
              </tr>
            </thead>
            <tbody>
              {items.map((b) => (
                <tr key={b.id} className={picked.includes(b.id) ? "active" : ""}>
                  <td className="sel">
                    <input type="checkbox" aria-label="Compare" checked={picked.includes(b.id)} onChange={() => togglePick(b.id)} />
                  </td>
                  <td className="sel">
                    <button className={`star ${favs.includes(b.fingerprint) ? "on" : ""}`} aria-label="Favourite" aria-pressed={favs.includes(b.fingerprint)} onClick={() => toggleFav(b.fingerprint)}>
                      ★
                    </button>
                  </td>
                  <td>
                    <VehicleCell b={b} color={classColor(b.class_code ?? b.stock_class, classes)} />
                  </td>
                  <td title={piLabel(b)}>
                    <PiCell b={b} />
                  </td>
                  {cols.map((c) => (
                    <td key={c.key} className={c.num ? "num" : ""}>
                      {c.render(b, units)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {page && items.length > 0 && view === "cards" && (
        <div className="buildgrid">
          {items.map((b) => (
            <BuildDbCard key={b.id} b={b} units={units} fav={favs.includes(b.fingerprint)} onFav={() => toggleFav(b.fingerprint)} picked={picked.includes(b.id)} onPick={() => togglePick(b.id)} color={classColor(b.class_code ?? b.stock_class, classes)} />
          ))}
        </div>
      )}
      {page && !favOnly && page.items.length < page.total && (
        <div className="loadmore">
          <button className="btn" onClick={() => setShown(shown + BUILD_PAGE)}>
            Load more
          </button>
        </div>
      )}

      {pickedRows.length > 0 && <BuildCompare rows={pickedRows} units={units} onRemove={(id) => setPicked(picked.filter((x) => x !== id))} />}

      {run && (
        <p className="provenance">
          Recommender run #{run.id} ({run.optimizer_version}), finished {run.finished_at}: objective {String(run.params.objective ?? "?")}, top{" "}
          {String(run.params.top_k ?? "?")} per class cap, {num(run.cars)} cars, {num(run.incomplete)} hit the search limit (their builds are the best found, not proven best),{" "}
          {num(run.not_run)} not run. PI of a modified build is estimated (≈) unless it was read in game. “≈” on weight: weight reduction is
          estimated.
        </p>
      )}
    </>
  );
}

export function UpgradeTabs({ active }: { active: "all" | "parts" | "engines" }) {
  return (
    <div className="tabbar pagetabs">
      <a className={active === "all" ? "on" : ""} href={href("upgrades")}>
        All builds
      </a>
      <a className={active === "parts" ? "on" : ""} href={href("upgrades/parts")}>
        Part search
      </a>
      <a className={active === "engines" ? "on" : ""} href={href("upgrades/engines")}>
        Engine swaps
      </a>
    </div>
  );
}

function Th({
  label,
  k,
  sort,
  order,
  onSort,
  numeric,
  title,
}: {
  label: string;
  k: string;
  sort: string;
  order: string;
  onSort: (k: string, o: string) => void;
  numeric?: boolean;
  title?: string;
}) {
  const on = sort === k || (k === "pi" && sort === "class");
  return (
    <th
      title={title}
      className={`sortable ${on ? `sorted ${order}` : ""} ${numeric ? "num" : ""}`}
      onClick={() => onSort(k, on ? (order === "asc" ? "desc" : "asc") : k === "name" || k === "make" || k === "type" || k === "drive" || k === "tire" ? "asc" : "desc")}
    >
      {label}
    </th>
  );
}

function VehicleCell({ b, color }: { b: BuildDbRow; color: string | null }) {
  return (
    <div className="vcell" style={{ "--cls": color ?? "#5b6470" } as CSSProperties}>
      <span className="vthumb" aria-hidden>
        {b.class_code ?? b.stock_class ?? "?"}
      </span>
      <span className="vtext">
        <a className="vname" href={href(`vehicles/${b.car_id}`)}>
          {b.year ?? ""} {b.make ?? ""} {modelTitle({ name: b.car_name, year: b.year, make: b.make, model: b.model })}
        </a>
        <span className="vlinks">
          {b.source === "saved" ? <span className="tag saved">Saved: {b.name}</span> : <span className="muted">#{b.rank} for {b.target_class}</span>}
          <a href={b.source === "saved" && b.build_id ? href("build", new URLSearchParams({ b: String(b.build_id) })) : calcLink(b.spec)}>View build</a>
          <a href={href(`vehicles/${b.car_id}`, new URLSearchParams({ tab: "builds" }))}>Upgrades</a>
        </span>
      </span>
    </div>
  );
}

function PiCell({ b }: { b: BuildDbRow }) {
  if (b.pi === null) return <span className="pi-unknown sm">PI ?</span>;
  return (
    <span className="picell">
      {b.pi_status === "ESTIMATED" && <span className="est">≈</span>}
      <ClassBadge code={b.class_code} pi={b.pi} />
      {b.pi_status === "MEASURED" && <span className="fig-status s-MEASURED">measured</span>}
    </span>
  );
}

function BuildDbCard({
  b,
  units,
  fav,
  onFav,
  picked,
  onPick,
  color,
}: {
  b: BuildDbRow;
  units: Units;
  fav: boolean;
  onFav: () => void;
  picked: boolean;
  onPick: () => void;
  color: string | null;
}) {
  return (
    <article className={`buildcard ${picked ? "top" : ""}`} style={{ "--cls": color ?? "#5b6470" } as CSSProperties}>
      <header>
        <PiCell b={b} />
        <span className="grow" />
        <label className="check">
          <input type="checkbox" checked={picked} onChange={onPick} /> Compare
        </label>
        <button className={`star ${fav ? "on" : ""}`} aria-label="Favourite" aria-pressed={fav} onClick={onFav}>
          ★
        </button>
      </header>
      <a className="vname" href={href(`vehicles/${b.car_id}`)}>
        {b.car_name}
      </a>
      <p className="small muted">
        {b.drive ?? MISSING} · {b.type ?? MISSING} · {piLabel(b)}
      </p>
      <dl className="build-figs">
        <div>
          <dt>Power</dt>
          <dd>{rangeText(b.power_kw, b.power_kw_low, b.power_kw_high, units === "metric" ? 1 : KW_TO_HP, units === "metric" ? "kW" : "hp")}</dd>
        </div>
        <div>
          <dt>Weight</dt>
          <dd>{b.mass_kg === null ? MISSING : `${num(b.mass_kg * (units === "metric" ? 1 : KG_TO_LB))} ${units === "metric" ? "kg" : "lb"}`}</dd>
        </div>
        <div>
          <dt>Cost</dt>
          <dd>{b.cost_cr === null ? MISSING : `${num(b.cost_cr)} CR`}</dd>
        </div>
      </dl>
      <h4>{b.upgrade_count === 0 ? "Stock car" : `${b.upgrade_count} upgrade${b.upgrade_count === 1 ? "" : "s"}`}</h4>
      <ul className="build-parts">
        {b.changes.map((c) => (
          <li key={c.what + c.name}>
            <span>{c.what}</span>
            <b>{c.name}</b>
          </li>
        ))}
      </ul>
      <a className="btn" href={b.source === "saved" && b.build_id ? href("build", new URLSearchParams({ b: String(b.build_id) })) : calcLink(b.spec)}>
        View build →
      </a>
    </article>
  );
}

function BuildCompare({ rows, units, onRemove }: { rows: BuildDbRow[]; units: Units; onRemove: (id: number) => void }) {
  const parts = [...new Set(rows.flatMap((r) => r.changes.map((c) => c.what)))].sort();
  return (
    <section id="build-compare" className="panel">
      <h2>Compare builds</h2>
      <div className="table-wrap">
        <table className="grid compare">
          <thead>
            <tr>
              <th />
              {rows.map((r) => (
                <th key={r.id} className="compare-head">
                  <PiCell b={r} />
                  <a href={href(`vehicles/${r.car_id}`)}>{r.car_name}</a>
                  <button className="btn link" onClick={() => onRemove(r.id)}>
                    Remove
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(
              [
                ["PI", (r: BuildDbRow) => piLabel(r)],
                ["Cost", (r: BuildDbRow) => (r.cost_cr === null ? MISSING : `${num(r.cost_cr)} CR`)],
                ["Power", (r: BuildDbRow) => rangeText(r.power_kw, r.power_kw_low, r.power_kw_high, units === "metric" ? 1 : KW_TO_HP, units === "metric" ? "kW" : "hp")],
                ["Torque", (r: BuildDbRow) => rangeText(r.torque_nm, r.torque_nm_low, r.torque_nm_high, units === "metric" ? 1 : NM_TO_LBFT, units === "metric" ? "N·m" : "lb-ft")],
                ["Weight", (r: BuildDbRow) => (r.mass_kg === null ? MISSING : `${num(r.mass_kg * (units === "metric" ? 1 : KG_TO_LB))} ${units === "metric" ? "kg" : "lb"}`)],
                ["P/W", (r: BuildDbRow) => pwText(r, units)],
                ["Drive", (r: BuildDbRow) => r.drive ?? MISSING],
              ] as const
            ).map(([label, f]) => (
              <tr key={label}>
                <th>{label}</th>
                {rows.map((r) => (
                  <td key={r.id} className="num">
                    {f(r)}
                  </td>
                ))}
              </tr>
            ))}
            {parts.map((p) => (
              <tr key={p}>
                <th>{p}</th>
                {rows.map((r) => (
                  <td key={r.id} className="num">
                    {r.changes.find((c) => c.what === p)?.name ?? <span className="nm">stock</span>}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function Pick({ label, any, options, value, onChange }: { label: string; any: string; options: FacetValue[]; value: string | null; onChange: (v: string) => void }) {
  return (
    <label className="field">
      <span>{label}</span>
      <select value={value ?? ""} onChange={(e) => onChange(e.target.value)}>
        <option value="">{any}</option>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.value} ({o.n})
          </option>
        ))}
      </select>
    </label>
  );
}
