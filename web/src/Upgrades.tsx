import { useEffect, useState } from "react";
import {
  upgradesApi,
  type CarUpgrades as CarUpgradesData,
  type EngineSwapRow,
  type EngineSwapCar,
  type PartCar,
  type PartName,
  type PartSlot,
  type UpgradeArea,
  type UpgradeAttr,
  type UpgradeOption,
} from "./api";
import { MISSING, num, value } from "./format";
import { ClassBadge } from "./Cards";
import { PageHeader, SearchIcon } from "./Layout";
import { go, href } from "./router";

// Upgrade catalogue screens. Everything shown is the source's list as stored; nothing is computed here. Effects of a
// build (power, weight, PI) belong to the Phase 4 engine.

const KIND_LABEL: Record<string, string> = {
  engine: "Engine swap",
  motor: "Motor and battery swap",
  drivetrain: "Drivetrain swap",
  aspiration: "Aspiration",
  body: "Body kit",
};

export function price(v: number | null): string {
  return v === null ? MISSING : v === 0 ? "0 CR" : `${num(v)} CR`;
}

export function massDelta(v: number | null): string {
  if (v === null) return MISSING;
  return `${v > 0 ? "+" : ""}${value(v)} kg`;
}

export function attrText(a: UpgradeAttr): string {
  const v = typeof a.value === "string" ? a.value : JSON.stringify(a.value);
  return `${a.key}: ${v}`;
}

// ------------------------------------------------------------------------------------------- one car's catalogue

export function CarUpgrades({ carId }: { carId: number }) {
  const [data, setData] = useState<CarUpgradesData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [openConv, setOpenConv] = useState<number | null>(null);

  useEffect(() => {
    setData(null);
    upgradesApi
      .car(carId)
      .then(setData)
      .catch((e: unknown) => setError(String(e)));
  }, [carId]);

  if (error) return <p className="error">{error}</p>;
  if (!data) return <p className="muted">Loading upgrades…</p>;
  const c = data.counts;
  if (c.base_options === 0 && c.conversion_entries === 0)
    return <p className="muted">The source lists no upgrades for this car.</p>;

  return (
    <>
      <p className="muted">
        {c.base_slots} slots and {c.base_options} options on the stock car; {c.conversion_entries} conversion entries,
        which bring {c.conversion_subtree_options} more options with them. Prices and weight changes are the source's
        shop figures.
      </p>
      {data.conversions.length > 0 && (
        <>
          <h3>Conversions</h3>
          {data.conversions.map((k) => (
            <div key={k.kind} className="conv-kind">
              <h4>
                {KIND_LABEL[k.kind] ?? k.kind} ({k.entries.length})
              </h4>
              <table className="grid">
                <thead>
                  <tr>
                    <th>Option</th>
                    <th className="num">Price</th>
                    <th className="num">Weight</th>
                    <th>Details</th>
                    <th>Changes the slots</th>
                  </tr>
                </thead>
                <tbody>
                  {k.entries.map((e) => (
                    <ConversionRow key={e.id} e={e} open={openConv === e.id} onToggle={() => setOpenConv(openConv === e.id ? null : e.id)} />
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </>
      )}
      <h3>Upgrades on the stock car</h3>
      <Tree areas={data.base} />
    </>
  );
}

function ConversionRow({
  e,
  open,
  onToggle,
}: {
  e: CarUpgradesData["conversions"][number]["entries"][number];
  open: boolean;
  onToggle: () => void;
}) {
  const n = e.sub_tree.reduce((s, a) => s + a.slots.length, 0);
  return (
    <>
      <tr>
        <td>
          {e.name}
          {e.is_stock && <span className="badge info">stock</span>}
          {e.manufacturer && <span className="muted"> · {e.manufacturer}</span>}
        </td>
        <td className="num">{price(e.price_cr)}</td>
        <td className="num">{massDelta(e.mass_kg)}</td>
        <td className="small">{e.attrs.map(attrText).join(" · ") || MISSING}</td>
        <td>
          {n > 0 ? (
            <button className="link" onClick={onToggle}>
              {open ? "hide" : "show"} {n} {n === 1 ? "slot" : "slots"}
            </button>
          ) : (
            <span className="muted">no sub-tree</span>
          )}
        </td>
      </tr>
      {open && (
        <tr>
          <td colSpan={5} className="subtree">
            <p className="muted">Slots and options available once “{e.name}” is installed:</p>
            <Tree areas={e.sub_tree} />
          </td>
        </tr>
      )}
    </>
  );
}

function Tree({ areas }: { areas: UpgradeArea[] }) {
  return (
    <>
      {areas.map((a) => (
        <details key={a.area} className="area" open>
          <summary>
            {a.area} <span className="muted">({a.slots.length} {a.slots.length === 1 ? "slot" : "slots"})</span>
          </summary>
          {a.slots.map((s, i) => (
            <div key={`${s.slot_type}-${i}`} className="slot">
              <div className="slot-name">
                {s.slot_type} <span className="muted small">{s.category}</span>
              </div>
              <OptionTable options={s.options} />
            </div>
          ))}
        </details>
      ))}
    </>
  );
}

function OptionTable({ options }: { options: UpgradeOption[] }) {
  return (
    <table className="grid options">
      <colgroup>
        <col className="c-name" />
        <col className="c-price" />
        <col className="c-mass" />
        <col />
      </colgroup>
      <tbody>
        {options.map((o) => (
          <tr key={o.id} className={o.is_stock ? "stock" : ""}>
            <td>
              {o.name}
              {o.is_stock && <span className="badge info">stock</span>}
              {o.manufacturer && <span className="muted"> · {o.manufacturer}</span>}
            </td>
            <td className="num">{price(o.price_cr)}</td>
            <td className="num">{massDelta(o.mass_kg)}</td>
            <td className="small">{o.attrs.map(attrText).join(" · ")}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// --------------------------------------------------------------------------------------------- upgrades page

export function UpgradesPage({ tab, query }: { tab: string | undefined; query: URLSearchParams }) {
  const engines = tab === "engines";
  return (
    <>
      <PageHeader
        eyebrow="Forza Horizon 6 · Upgrades"
        title={engines ? "Engine Swap Search" : "Upgrade & Customization Search"}
        sub={
          engines
            ? "Every engine offered as a swap, its output range, and the cars that can take it."
            : "Find a part, a body kit or a conversion and see which cars can fit it, where in the tree it sits and what it costs."
        }
        crumbs={[{ label: "Upgrades" }, { label: engines ? "Engine swaps" : "Upgrade search" }]}
      />
      <div className="tabbar pagetabs">
        <a className={!engines ? "on" : ""} href={href("upgrades")}>
          Parts & conversions
        </a>
        <a className={engines ? "on" : ""} href={href("upgrades/engines")}>
          Engine swaps
        </a>
      </div>
      {engines ? <EngineSwaps query={query} /> : <PartSearch query={query} />}
    </>
  );
}

function setQuery(path: string, query: URLSearchParams, changes: Record<string, string | null>) {
  const q = new URLSearchParams(query);
  for (const [k, v] of Object.entries(changes)) {
    q.delete(k);
    if (v) q.set(k, v);
  }
  go(path, q, true);
}

/** Areas (category chips) with the number of distinct part names in each, in catalogue order. */
export function areaChips(slots: PartSlot[]): { area: string; names: number; slots: number }[] {
  const out = new Map<string, { area: string; names: number; slots: number }>();
  for (const s of slots) {
    const a = out.get(s.area) ?? { area: s.area, names: 0, slots: 0 };
    a.names += s.names;
    a.slots += 1;
    out.set(s.area, a);
  }
  return [...out.values()];
}

function PartSearch({ query }: { query: URLSearchParams }) {
  const slot = query.get("slot");
  const area = query.get("area");
  const q = query.get("q");
  const name = query.get("name");
  const [slots, setSlots] = useState<PartSlot[] | null>(null);
  const [totals, setTotals] = useState<string>("");
  const [names, setNames] = useState<{ total: number; items: PartName[] } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    upgradesApi
      .slots()
      .then((r) => {
        setSlots(r.slots);
        setTotals(
          `${num(r.totals.options)} options across ${num(r.totals.cars)} cars (${num(r.totals.base_options)} on stock cars, ` +
            `${num(r.totals.subtree_options)} inside ${num(r.totals.conversion_entries)} conversions).`,
        );
      })
      .catch((e: unknown) => setError(String(e)));
  }, []);
  useEffect(() => {
    setNames(null);
    upgradesApi
      .names(slot, q, area)
      .then(setNames)
      .catch((e: unknown) => setError(String(e)));
  }, [slot, q, area]);

  if (error) return <p className="panel error">{error}</p>;
  const chips = slots ? areaChips(slots) : [];
  const areaSlots = slots?.filter((s) => !area || s.area === area) ?? [];
  return (
    <>
      <section className="filterbar">
        <div className="filterbar-main">
          <label className="searchbox grow">
            <SearchIcon />
            <input
              key={q ?? ""}
              defaultValue={q ?? ""}
              placeholder="Search parts: e.g. Race Intake, Twin Turbo, a brand…"
              onKeyDown={(e) => e.key === "Enter" && setQuery("upgrades", query, { q: e.currentTarget.value.trim(), name: null })}
              onBlur={(e) => e.currentTarget.value.trim() !== (q ?? "") && setQuery("upgrades", query, { q: e.currentTarget.value.trim(), name: null })}
            />
          </label>
          <label className="field">
            <span>Slot</span>
            <select value={slot ?? ""} onChange={(e) => setQuery("upgrades", query, { slot: e.target.value, name: null })}>
              <option value="">{area ? `All ${area} slots` : "All slots"}</option>
              {areaSlots.map((s) => (
                <option key={s.slot_type} value={s.slot_type}>
                  {area ? "" : `${s.area} · `}
                  {s.slot_type} ({s.cars} cars)
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="catchips" role="group" aria-label="Categories">
          <button className={`catchip ${!area ? "on" : ""}`} onClick={() => setQuery("upgrades", query, { area: null, slot: null, name: null })}>
            All categories
          </button>
          {chips.map((c) => (
            <button
              key={c.area}
              className={`catchip ${area === c.area ? "on" : ""}`}
              onClick={() => setQuery("upgrades", query, { area: area === c.area ? null : c.area, slot: null, name: null })}
              title={`${c.slots} slots`}
            >
              {c.area} <small>{num(c.names)}</small>
            </button>
          ))}
        </div>
        <p className="muted">{totals}</p>
      </section>
      <div className="split">
        <section className="panel">
          <h2>Parts {names && <span className="muted">({names.total})</span>}</h2>
          {!names ? (
            <p className="muted">Loading…</p>
          ) : (
            <>
              <div className="table-wrap scroll">
                <table className="grid">
                  <thead>
                    <tr>
                      <th>Part</th>
                      <th>Slot</th>
                      <th className="num">Cars</th>
                      <th className="num">Price</th>
                    </tr>
                  </thead>
                  <tbody>
                    {names.items.map((n) => (
                      <tr
                        key={n.slot_type + n.name}
                        className={`clickable ${n.slot_type === slot && n.name === name ? "active" : ""}`}
                        onClick={() => setQuery("upgrades", query, { slot: n.slot_type, name: n.name })}
                      >
                        <td>{n.name}</td>
                        <td className="muted">{n.slot_type}</td>
                        <td className="num" title={`${n.in_base} on stock cars, ${n.in_conversions} after a conversion`}>
                          {n.cars}
                        </td>
                        <td className="num">
                          {n.price_min === n.price_max ? price(n.price_min) : `${price(n.price_min)} – ${price(n.price_max)}`}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {names.total > names.items.length && (
                <p className="muted">Showing the {names.items.length} offered on most cars. Narrow by category, slot or name.</p>
              )}
            </>
          )}
        </section>
        <section className="panel">
          {slot && name ? <PartCars slot={slot} name={name} /> : <div className="empty inpanel">Pick a part to see which cars can fit it.</div>}
        </section>
      </div>
    </>
  );
}

function PartCars({ slot, name }: { slot: string; name: string }) {
  const [data, setData] = useState<{ total: number; cars: PartCar[] } | null>(null);
  useEffect(() => {
    setData(null);
    void upgradesApi.partCars(slot, name).then(setData);
  }, [slot, name]);
  return (
    <>
      <h2>
        {name} <span className="muted">· {slot}</span>
      </h2>
      {!data ? (
        <p className="muted">Loading…</p>
      ) : (
        <>
          <p className="muted">{data.total} cars. “After …” means the part only appears once that conversion is installed.</p>
          <div className="table-wrap scroll">
            <table className="grid">
              <thead>
                <tr>
                  <th>Class / PI</th>
                  <th>Car</th>
                  <th>Where</th>
                  <th className="num">Price</th>
                  <th className="num">Weight</th>
                </tr>
              </thead>
              <tbody>
                {data.cars.flatMap((c) =>
                  c.offers.map((o, i) => (
                    <tr key={`${c.id}-${i}`}>
                      <td>{i === 0 && <ClassBadge code={c.class_code} pi={c.pi} />}</td>
                      <td>{i === 0 && <a href={href(`vehicles/${c.id}`)}>{c.name}</a>}</td>
                      <td className="small">
                        {o.via ? `After ${KIND_LABEL[o.via.kind]?.toLowerCase() ?? o.via.kind}: ${o.via.name}` : "Stock car"}
                        {o.is_stock ? " (stock part)" : ""}
                      </td>
                      <td className="num">{price(o.price_cr)}</td>
                      <td className="num">{massDelta(o.mass_kg)}</td>
                    </tr>
                  )),
                )}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}

function EngineSwaps({ query }: { query: URLSearchParams }) {
  const q = query.get("q");
  const sel = query.get("engine");
  const selGame = query.get("game");
  const [data, setData] = useState<{ total: number; items: EngineSwapRow[] } | null>(null);
  const [cars, setCars] = useState<EngineSwapCar[] | null>(null);

  useEffect(() => {
    setData(null);
    void upgradesApi.engines(q).then(setData);
  }, [q]);
  useEffect(() => {
    setCars(null);
    if (sel) void upgradesApi.engineCars(sel, selGame).then((r) => setCars(r.cars));
  }, [sel, selGame]);

  const range = (a: number | null, b: number | null, unit: string) =>
    a === null ? MISSING : a === b ? `${num(a)} ${unit}` : `${num(a)}–${num(b)} ${unit}`;

  return (
    <>
      <section className="filterbar">
        <label className="searchbox grow">
          <SearchIcon />
          <input
            key={q ?? ""}
            defaultValue={q ?? ""}
            placeholder="Search engine, family or donor car"
            onKeyDown={(e) => e.key === "Enter" && setQuery("upgrades/engines", query, { q: e.currentTarget.value.trim(), engine: null, game: null })}
          />
        </label>
      </section>
      <div className="split">
        <section className="panel">
          <h2>Engines offered as swaps {data && <span className="muted">({data.total})</span>}</h2>
          {!data ? (
            <p className="muted">Loading…</p>
          ) : (
            <div className="table-wrap scroll">
              <table className="grid">
                <thead>
                  <tr>
                    <th>Engine</th>
                    <th>Layout</th>
                    <th className="num">Power</th>
                    <th className="num">Torque</th>
                    <th className="num">Cars</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((e) => (
                    <tr
                      key={e.name + (e.game_name ?? "")}
                      className={`clickable ${e.name === sel && (e.game_name ?? null) === selGame ? "active" : ""}`}
                      onClick={() => setQuery("upgrades/engines", query, { engine: e.name, game: e.game_name })}
                    >
                      <td>
                        {e.name}
                        {e.from_car && <div className="small">from {e.from_car}</div>}
                      </td>
                      <td>
                        {[e.layout, e.cylinders].map(value).filter((x) => x !== MISSING).join("") || MISSING} {value(e.aspiration)}
                        {e.displacement_l !== null && ` ${value(e.displacement_l)} L`}
                      </td>
                      <td className="num">{range(e.hp_min, e.hp_max, "hp")}</td>
                      <td className="num">{range(e.nm_min, e.nm_max, "N·m")}</td>
                      <td className="num">{e.cars}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
        <section className="panel">
          {!sel ? (
            <div className="empty inpanel">Pick an engine to see which cars can take it.</div>
          ) : (
            <>
              <h2>{sel}</h2>
              {!cars ? (
                <p className="muted">Loading…</p>
              ) : (
                <div className="table-wrap scroll">
                  <table className="grid">
                    <thead>
                      <tr>
                        <th>Class / PI</th>
                        <th>Car</th>
                        <th>Stock engine</th>
                        <th className="num">Swap output</th>
                        <th className="num">Price</th>
                      </tr>
                    </thead>
                    <tbody>
                      {cars.map((c) => (
                        <tr key={c.id}>
                          <td>
                            <ClassBadge code={c.class_code} pi={c.pi} />
                          </td>
                          <td>
                            <a href={href(`vehicles/${c.id}`)}>{c.name}</a>
                          </td>
                          <td className="small">{value(c.stock_engine)}</td>
                          <td className="num">
                            {c.power_hp === null ? MISSING : `${num(c.power_hp)} hp`} / {c.torque_nm === null ? MISSING : `${num(c.torque_nm)} N·m`}
                          </td>
                          <td className="num">{price(c.price_cr)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </>
  );
}
