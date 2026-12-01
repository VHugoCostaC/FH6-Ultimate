import { useEffect, useState, type CSSProperties } from "react";
import { api, upgradesApi, type CarListItem, type Facets } from "./api";
import { CarCard, classStyle } from "./Cards";
import { num } from "./format";
import { SearchIcon } from "./Layout";
import { go, href } from "./router";

// Landing page: search hero, tool cards, browse-by-class and type, and a strip of the top cars in the local database.

const TOOLS: { title: string; text: string; path: string; tag?: string; icon: string }[] = [
  { title: "Car database", text: "Every car with class, PI, ratings and specs. Filter, sort, cards or table.", path: "vehicles", icon: "▦" },
  { title: "Build recommender", text: "Pick a car and a class: get the best part combinations, searched exhaustively where feasible.", path: "optimize", tag: "Builds", icon: "★" },
  { title: "Build calculator", text: "Choose parts slot by slot and see cost, weight, power and PI as you go.", path: "build", tag: "Builds", icon: "⚙" },
  { title: "Build & upgrade database", text: "Every build our recommender found, per car and class: filter, sort, compare.", path: "upgrades", tag: "Builds", icon: "☰" },
  { title: "Part search", text: "Which cars can fit a part, a body kit or a swap, and at what price.", path: "upgrades/parts", icon: "⌕" },
  { title: "Engine swaps", text: "Every engine offered as a swap and the cars that take it.", path: "upgrades/engines", icon: "⛭" },
  { title: "Car comparison", text: "Up to four cars side by side, best value in each row highlighted.", path: "compare", icon: "⇄" },
  { title: "Top cars", text: "Rankings by class, by drivetrain, most expensive and lowest rated.", path: "top/class", icon: "▲" },
  { title: "Data sources", text: "Where every value comes from, file hashes and validation reports.", path: "data", icon: "ⓘ" },
];

export function Home() {
  const [facets, setFacets] = useState<Facets | null>(null);
  const [options, setOptions] = useState<number | null>(null);
  const [top, setTop] = useState<CarListItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState("");

  useEffect(() => {
    api.facets().then(setFacets).catch((e: unknown) => setError(String(e)));
    upgradesApi.slots().then((r) => setOptions(r.totals.options)).catch(() => setOptions(null));
    api
      .cars(new URLSearchParams({ sort: "pi", order: "desc", limit: "8" }))
      .then((p) => setTop(p.items))
      .catch(() => setTop([]));
  }, []);

  return (
    <>
      <section className="hero">
        <div className="hero-inner">
          <div className="eyebrow">Forza Horizon 6 · Local & offline</div>
          <h1 className="hero-title">
            The complete FH6 <span>car & build</span> database
          </h1>
          <p className="lede">Search cars, browse upgrades, and let the recommender find the strongest build for any class. Runs on your PC, no account needed.</p>
          <form
            className="hero-search"
            onSubmit={(e) => {
              e.preventDefault();
              go("vehicles", new URLSearchParams(q.trim() ? { q: q.trim() } : {}));
            }}
          >
            <SearchIcon />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search a car, make or engine…" aria-label="Search cars" />
            <button className="btn primary">Search</button>
          </form>
          <div className="hero-stats">
            <Stat n={facets?.cars} label="Cars" />
            <Stat n={facets?.makes.length} label="Manufacturers" />
            <Stat n={options} label="Upgrade options" />
            <Stat n={facets?.classes.length} label="Classes" />
          </div>
          {error && (
            <p className="error">
              Cannot reach the local API ({error}). Start it with <code>uv run fh6 serve</code>.
            </p>
          )}
        </div>
      </section>

      <section className="block">
        <div className="sectionbar">
          <h2 className="section-title">Tools</h2>
        </div>
        <div className="toolgrid">
          {TOOLS.map((t) => (
            <a key={t.title} className="toolcard" href={href(t.path)}>
              <span className="toolicon" aria-hidden>
                {t.icon}
              </span>
              <span className="toolcard-title">
                {t.title}
                {t.tag && <span className="tag">{t.tag}</span>}
              </span>
              <span className="toolcard-text">{t.text}</span>
              <span className="toolcard-go">Open →</span>
            </a>
          ))}
        </div>
      </section>

      {facets && (
        <section className="block">
          <div className="sectionbar">
            <h2 className="section-title">Browse by class</h2>
          </div>
          <div className="classtiles">
            {facets.classes.map((c) => {
              const n = facets.class_counts.find((x) => x.value === c.code)?.n ?? 0;
              return (
                <a key={c.code} className="classtile" href={href("vehicles", new URLSearchParams({ cls: c.code, sort: "pi", order: "desc" }))} style={{ "--cls": c.color ?? "#5b6470" } as CSSProperties}>
                  <span className="chip-code" style={classStyle(c.color)}>
                    {c.code}
                  </span>
                  <b>{num(n)} cars</b>
                  <small>PI up to {c.max_pi}</small>
                </a>
              );
            })}
          </div>
        </section>
      )}

      {top && top.length > 0 && (
        <section className="block">
          <div className="sectionbar">
            <h2 className="section-title">Highest PI cars</h2>
            <a href={href("top/overall")}>Full ranking →</a>
          </div>
          <div className="cardgrid">
            {top.map((c, i) => (
              <CarCard key={c.id} car={c} units="metric" classes={facets?.classes ?? []} rank={i + 1} />
            ))}
          </div>
        </section>
      )}

      {facets && facets.types.length > 0 && (
        <section className="block">
          <div className="sectionbar">
            <h2 className="section-title">Browse by type</h2>
            <a href={href("types")}>All types →</a>
          </div>
          <div className="taglinks">
            {facets.types.map((t) => (
              <a key={t.value} href={href("vehicles", new URLSearchParams({ type: t.value }))}>
                {t.value} <small>{t.n}</small>
              </a>
            ))}
          </div>
        </section>
      )}
    </>
  );
}

function Stat({ n, label }: { n: number | null | undefined; label: string }) {
  return (
    <div className="stat">
      <b>{n === null || n === undefined ? "—" : num(n)}</b>
      <small>{label}</small>
    </div>
  );
}
