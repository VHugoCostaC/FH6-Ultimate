import { useEffect, useMemo, useState, type CSSProperties } from "react";
import { api, type CarDetail, type CarListItem, type Facets, type FacetValue } from "./api";
import { ClassBadge, classColor, credits, modelTitle, useClasses, type Units } from "./Cards";
import { MISSING, num, value } from "./format";
import { PageHeader, Segmented } from "./Layout";
import { go, href } from "./router";

// Browse pages (by manufacturer, by type), top-car rankings and the side-by-side car comparison. All of them are views
// over the local car table; rankings use only stored values (PI, price) and never a derived score.

function useFacets(): [Facets | null, string | null] {
  const [facets, setFacets] = useState<Facets | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.facets().then(setFacets).catch((e: unknown) => setError(String(e)));
  }, []);
  return [facets, error];
}

export function GroupIndex({ kind }: { kind: "make" | "type" }) {
  const [facets, error] = useFacets();
  const [filter, setFilter] = useState("");
  const items: FacetValue[] = facets ? (kind === "make" ? facets.makes : facets.types) : [];
  const shown = items.filter((i) => i.value.toLowerCase().includes(filter.toLowerCase()));
  const letters = kind === "make" ? [...new Set(shown.map((i) => i.value[0].toUpperCase()))] : [];
  const title = kind === "make" ? "Cars by Manufacturer" : "Cars by Type";
  return (
    <>
      <PageHeader
        eyebrow="Browse Cars"
        title={title}
        sub={facets ? `${items.length} ${kind === "make" ? "manufacturers" : "car types"} · ${num(facets.cars)} cars` : undefined}
        crumbs={[{ label: "Cars", href: href("vehicles") }, { label: kind === "make" ? "Manufacturers" : "Types" }]}
      />
      {error && <p className="panel error">{error}</p>}
      <div className="filterbar slim">
        <input className="grow" placeholder={kind === "make" ? "Filter manufacturers" : "Filter types"} value={filter} onChange={(e) => setFilter(e.target.value)} />
        {letters.length > 0 && (
          <div className="letters">
            {letters.map((l) => (
              <a key={l} href={`#letter-${l}`} onClick={(e) => (e.preventDefault(), document.getElementById(`letter-${l}`)?.scrollIntoView({ behavior: "smooth" }))}>
                {l}
              </a>
            ))}
          </div>
        )}
      </div>
      <div className="tilegrid">
        {shown.map((i, idx) => {
          const first = kind === "make" && (idx === 0 || shown[idx - 1].value[0].toUpperCase() !== i.value[0].toUpperCase());
          return (
            <a
              key={i.value}
              id={first ? `letter-${i.value[0].toUpperCase()}` : undefined}
              className="tile"
              href={href("vehicles", new URLSearchParams({ [kind]: i.value, sort: "pi", order: "desc" }))}
            >
              <span className="monogram" aria-hidden>
                {i.value
                  .split(/\s+/)
                  .slice(0, 2)
                  .map((w) => w[0])
                  .join("")
                  .toUpperCase()}
              </span>
              <span className="tile-name">{i.value}</span>
              <small>{i.n} cars</small>
            </a>
          );
        })}
      </div>
    </>
  );
}

const TOPS: Record<string, { title: string; sub: string; sort: string; order: "asc" | "desc"; metric: (c: CarListItem) => string; group?: "cls" | "drive" }> = {
  class: { title: "Top Cars by Class", sub: "Highest stock PI in each class.", sort: "pi", order: "desc", metric: (c) => `PI ${c.pi ?? MISSING}`, group: "cls" },
  drive: { title: "Top Cars by Drivetrain", sub: "Highest stock PI for each drivetrain.", sort: "pi", order: "desc", metric: (c) => `PI ${c.pi ?? MISSING}`, group: "drive" },
  overall: { title: "Top Cars in Forza Horizon 6", sub: "Ranked by stock PI.", sort: "pi", order: "desc", metric: (c) => `PI ${c.pi ?? MISSING}` },
  expensive: { title: "Most Expensive Cars", sub: "Ranked by the price the source lists.", sort: "price_cr", order: "desc", metric: (c) => credits(c.price_cr) },
  worst: { title: "Lowest Rated Cars", sub: "Lowest stock PI. Cars with no PI in the source are left out.", sort: "pi", order: "asc", metric: (c) => `PI ${c.pi ?? MISSING}` },
};

export function TopLists({ which }: { which: string | undefined }) {
  const key = which && which in TOPS ? which : "class";
  const t = TOPS[key];
  const [facets, error] = useFacets();
  const [sections, setSections] = useState<{ label: string; code?: string; cars: CarListItem[] }[] | null>(null);
  const classes = useClasses();

  useEffect(() => {
    if (!facets) return;
    setSections(null);
    const base = (extra: Record<string, string>, limit: number) => {
      const q = new URLSearchParams({ sort: t.sort, order: t.order, limit: String(limit), ...extra });
      // Ascending PI would otherwise rank cars with no PI; pi_min excludes them.
      if (key === "worst") q.set("pi_min", "0");
      return api.cars(q);
    };
    const run = async () => {
      if (t.group === "cls") {
        const out = await Promise.all(facets.classes.map((c) => base({ cls: c.code }, 5).then((p) => ({ label: `Class ${c.code}`, code: c.code, cars: p.items }))));
        return out.filter((s) => s.cars.length > 0);
      }
      if (t.group === "drive") {
        return Promise.all(facets.drives.map((d) => base({ drive: d.value }, 10).then((p) => ({ label: d.value, cars: p.items }))));
      }
      const p = await base({}, 50);
      return [{ label: "", cars: p.items }];
    };
    run().then(setSections).catch(() => setSections([]));
  }, [facets, key]);

  return (
    <>
      <PageHeader eyebrow="Top Cars" title={t.title} sub={t.sub} crumbs={[{ label: "Top Cars" }, { label: t.title }]} />
      <div className="tabbar pagetabs">
        {Object.entries(TOPS).map(([k, v]) => (
          <a key={k} className={k === key ? "on" : ""} href={href(`top/${k}`)}>
            {v.title.replace(" in Forza Horizon 6", " overall")}
          </a>
        ))}
      </div>
      {error && <p className="panel error">{error}</p>}
      {!sections ? (
        <p className="muted pad">Loading…</p>
      ) : (
        <div className={t.group ? "rankgrid" : ""}>
          {sections.map((s) => (
            <section key={s.label} className="panel rank" style={s.code ? ({ "--cls": classColor(s.code, classes) ?? "#5b6470" } as CSSProperties) : undefined}>
              {s.label && <h2>{s.label}</h2>}
              <ol className="ranklist">
                {s.cars.map((c, i) => (
                  <li key={c.id}>
                    <span className="rank-n">{i + 1}</span>
                    <ClassBadge code={c.class_code} pi={c.pi} classes={classes} />
                    <a href={href(`vehicles/${c.id}`)} className="rank-name">
                      <b>{modelTitle(c)}</b>
                      <small>
                        {c.year ?? MISSING} · {c.make ?? MISSING} · {c.drive ?? MISSING}
                      </small>
                    </a>
                    {t.sort !== "pi" && <span className="rank-metric">{t.metric(c)}</span>}
                  </li>
                ))}
              </ol>
            </section>
          ))}
        </div>
      )}
    </>
  );
}

// ---- Car comparison -------------------------------------------------------------------------------------------------

type Better = "high" | "low" | null;
const ROWS: { label: string; col: [string, string]; unit: [string, string]; better: Better; digits?: number }[] = [
  { label: "PI", col: ["pi", "pi"], unit: ["", ""], better: "high" },
  { label: "Price", col: ["price_cr", "price_cr"], unit: ["CR", "CR"], better: "low" },
  { label: "Power", col: ["power_kw", "power_hp"], unit: ["kW", "hp"], better: "high" },
  { label: "Torque", col: ["torque_nm", "torque_lbft"], unit: ["N·m", "lb-ft"], better: "high" },
  { label: "Weight", col: ["mass_kg", "mass_lb"], unit: ["kg", "lb"], better: "low" },
  { label: "Front weight", col: ["front_pct", "front_pct"], unit: ["%", "%"], better: null },
  { label: "Top speed", col: ["top_kph", "top_mph"], unit: ["km/h", "mph"], better: "high" },
  { label: "0-60 mph ≈", col: ["t0_60_s", "t0_60_s"], unit: ["s", "s"], better: "low", digits: 2 },
  { label: "0-100 mph ≈", col: ["t0_100_s", "t0_100_s"], unit: ["s", "s"], better: "low", digits: 2 },
  { label: "Braking 60-0 ≈", col: ["brake_60_m", "brake_60_ft"], unit: ["m", "ft"], better: "low", digits: 1 },
  { label: "Braking 100-0 ≈", col: ["brake_100_m", "brake_100_ft"], unit: ["m", "ft"], better: "low", digits: 1 },
  { label: "Lateral g @ 60", col: ["lat_g_60", "lat_g_60"], unit: ["g", "g"], better: "high", digits: 2 },
  { label: "Lateral g @ 120", col: ["lat_g_120", "lat_g_120"], unit: ["g", "g"], better: "high", digits: 2 },
  { label: "Speed", col: ["r_speed", "r_speed"], unit: ["", ""], better: "high", digits: 1 },
  { label: "Handling", col: ["r_handling", "r_handling"], unit: ["", ""], better: "high", digits: 1 },
  { label: "Acceleration", col: ["r_accel", "r_accel"], unit: ["", ""], better: "high", digits: 1 },
  { label: "Launch", col: ["r_launch", "r_launch"], unit: ["", ""], better: "high", digits: 1 },
  { label: "Braking", col: ["r_braking", "r_braking"], unit: ["", ""], better: "high", digits: 1 },
  { label: "Offroad", col: ["r_offroad", "r_offroad"], unit: ["", ""], better: "high", digits: 1 },
];

/** Index of the best value in a row, or null when it cannot be decided (missing values never win, ties have no winner). */
export function bestIndex(values: (number | null)[], better: Better): number | null {
  if (!better) return null;
  let best: number | null = null;
  let tie = false;
  values.forEach((v, i) => {
    if (v === null) return;
    if (best === null) {
      best = i;
      return;
    }
    const b = values[best] as number;
    if (v === b) tie = true;
    else if (better === "high" ? v > b : v < b) {
      best = i;
      tie = false;
    }
  });
  const known = values.filter((v) => v !== null).length;
  return known < 2 || tie ? null : best;
}

export function Compare({ query }: { query: URLSearchParams }) {
  const ids = useMemo(
    () =>
      (query.get("ids") ?? "")
        .split(",")
        .map(Number)
        .filter((n) => Number.isInteger(n) && n > 0)
        .slice(0, 4),
    [query],
  );
  const units: Units = query.get("units") === "imperial" ? "imperial" : "metric";
  const [cars, setCars] = useState<Record<number, CarDetail>>({});
  const classes = useClasses();

  useEffect(() => {
    for (const id of ids) if (!cars[id]) void api.car(id).then((d) => setCars((c) => ({ ...c, [id]: d })));
  }, [ids.join(",")]);

  const setIds = (next: number[]) => {
    const q = new URLSearchParams(query);
    if (next.length) q.set("ids", next.join(","));
    else q.delete("ids");
    go("compare", q, true);
  };
  const list = ids.map((id) => cars[id]).filter(Boolean);
  const ui = units === "metric" ? 0 : 1;

  return (
    <>
      <PageHeader
        eyebrow="Builds"
        title="Car Comparison"
        sub="Up to four cars side by side. The best value in each row is highlighted; missing values never win."
        crumbs={[{ label: "Builds" }, { label: "Car comparison" }]}
        actions={
          <Segmented label="Units" value={units} options={[{ value: "metric", label: "Metric" }, { value: "imperial", label: "Imperial" }]} onChange={(v) => {
            const q = new URLSearchParams(query);
            if (v === "metric") q.delete("units");
            else q.set("units", v);
            go("compare", q, true);
          }} />
        }
      />
      <div className="compare-pick">
        {ids.length < 4 && <CarPicker onPick={(id) => !ids.includes(id) && setIds([...ids, id])} />}
      </div>
      {ids.length === 0 ? (
        <div className="empty">Add a car to start comparing. You can also press “Compare” on any car page.</div>
      ) : (
        <div className="table-wrap tablecard">
          <table className="grid compare">
            <thead>
              <tr>
                <th />
                {ids.map((id) => {
                  const d = cars[id];
                  return (
                    <th key={id} className="compare-head">
                      {d ? (
                        <>
                          <ClassBadge code={d.class?.code ?? (d.car.class_code as string | null)} pi={d.car.pi as number | null} classes={classes} />
                          <a href={href(`vehicles/${id}`)}>{d.car.name}</a>
                          <small>
                            {value(d.car.drive)} · {value(d.car.type)}
                          </small>
                        </>
                      ) : (
                        "Loading…"
                      )}
                      <button className="btn link" onClick={() => setIds(ids.filter((x) => x !== id))}>
                        Remove
                      </button>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody>
              {list.length === ids.length &&
                ROWS.map((r) => {
                  const vals = ids.map((id) => {
                    const v = cars[id].car[r.col[ui]];
                    return typeof v === "number" ? v : null;
                  });
                  const best = bestIndex(vals, r.better);
                  return (
                    <tr key={r.label}>
                      <th>{r.label}</th>
                      {vals.map((v, i) => (
                        <td key={i} className={`num ${best === i ? "best" : ""}`}>
                          {v === null ? MISSING : `${num(v, r.digits ?? 0)}${r.unit[ui] ? ` ${r.unit[ui]}` : ""}`}
                        </td>
                      ))}
                    </tr>
                  );
                })}
            </tbody>
          </table>
        </div>
      )}
      <p className="provenance">“≈” rows are figures the source itself calls estimates. Ratings are out of 10.</p>
    </>
  );
}

export function CarPicker({ onPick, placeholder = "Add a car: type a name…" }: { onPick: (id: number, car: CarListItem) => void; placeholder?: string }) {
  const [q, setQ] = useState("");
  const [items, setItems] = useState<CarListItem[]>([]);
  const classes = useClasses();
  useEffect(() => {
    if (q.trim().length < 2) {
      setItems([]);
      return;
    }
    let live = true;
    const t = window.setTimeout(() => {
      void api.cars(new URLSearchParams({ q: q.trim(), sort: "name", limit: "8" })).then((p) => live && setItems(p.items));
    }, 150);
    return () => {
      live = false;
      window.clearTimeout(t);
    };
  }, [q]);
  return (
    <div className="picker">
      <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={placeholder} aria-label="Find a car" />
      {items.length > 0 && (
        <ul className="picker-list" role="listbox">
          {items.map((c) => (
            <li key={c.id}>
              <button
                onClick={() => {
                  onPick(c.id, c);
                  setQ("");
                }}
              >
                <ClassBadge code={c.class_code} pi={c.pi} classes={classes} />
                <span>{c.name}</span>
                <small>{c.drive ?? MISSING}</small>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
