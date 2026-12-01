import { useEffect, useRef, useState, type ReactNode } from "react";
import { go, href } from "./router";

// Site chrome: grouped top menu, breadcrumbs, page headers and footer. The page structure follows the reference site's
// observable layout (grouped menu, breadcrumb, eyebrow + title, footer columns); visuals, names and code are our own.

export interface NavLink {
  label: string;
  path: string;
  query?: string;
  note?: string;
}

export interface NavGroup {
  key: string;
  label: string;
  links: NavLink[];
}

export const NAV: NavGroup[] = [
  {
    key: "cars",
    label: "Browse Cars",
    links: [
      { label: "All cars", path: "vehicles", note: "Filter, sort, cards or table" },
      { label: "Cars by manufacturer", path: "manufacturers" },
      { label: "Cars by type", path: "types" },
      { label: "Electric cars", path: "vehicles", query: "ev=true" },
      { label: "Unobtainable cars", path: "vehicles", query: "obtainable=false" },
    ],
  },
  {
    key: "top",
    label: "Top Cars",
    links: [
      { label: "Top cars by class", path: "top/class" },
      { label: "Top cars by drivetrain", path: "top/drive" },
      { label: "Top cars overall", path: "top/overall" },
      { label: "Most expensive cars", path: "top/expensive" },
      { label: "Lowest rated cars", path: "top/worst" },
    ],
  },
  {
    key: "upgrades",
    label: "Upgrades",
    links: [
      { label: "Build & upgrade database", path: "upgrades", note: "All builds, filter and compare" },
      { label: "Part search", path: "upgrades/parts", note: "Which cars can fit a part" },
      { label: "Engine swaps", path: "upgrades/engines" },
    ],
  },
  {
    key: "builds",
    label: "Builds",
    links: [
      { label: "Build recommender", path: "optimize", note: "Best builds for a car and class" },
      { label: "Build calculator", path: "build", note: "Pick parts, see cost, weight, PI" },
      { label: "Saved builds", path: "build" },
      { label: "Car comparison", path: "compare" },
    ],
  },
  {
    key: "tools",
    label: "Tools",
    links: [
      { label: "Data sources & validation", path: "data" },
    ],
  },
];

/** Which top-level group a route belongs to, for the active state of the menu. */
export function groupFor(path: string[]): string | null {
  const s = path[0] ?? "";
  if (s === "vehicles" || s === "manufacturers" || s === "types") return "cars";
  if (s === "top") return "top";
  if (s === "upgrades") return "upgrades";
  if (s === "build" || s === "optimize" || s === "compare") return "builds";
  if (s === "data") return "tools";
  return null;
}

export function linkHref(l: NavLink): string {
  return href(l.path, l.query ? new URLSearchParams(l.query) : undefined);
}

export function Shell({ path, children }: { path: string[]; children: ReactNode }) {
  const [open, setOpen] = useState<string | null>(null);
  const [mobile, setMobile] = useState(false);
  const navRef = useRef<HTMLElement>(null);
  const active = groupFor(path);

  // Close menus on navigation and on a click outside the menu.
  useEffect(() => {
    setOpen(null);
    setMobile(false);
  }, [path.join("/")]);
  useEffect(() => {
    const on = (e: MouseEvent) => {
      if (navRef.current && !navRef.current.contains(e.target as Node)) setOpen(null);
    };
    const key = (e: KeyboardEvent) => e.key === "Escape" && setOpen(null);
    document.addEventListener("mousedown", on);
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("mousedown", on);
      document.removeEventListener("keydown", key);
    };
  }, []);

  return (
    <div className="site">
      <header className="masthead">
        <div className="masthead-inner">
          <a className="brand" href={href("")} aria-label="FH6 Ultimate home">
            <BrandMark />
            <span className="brand-word">
              FH6 <b>ULTIMATE</b>
            </span>
          </a>
          <nav ref={navRef} className={`mainnav ${mobile ? "open" : ""}`} aria-label="Main">
            {NAV.map((g) => (
              <div
                key={g.key}
                className={`navgroup ${open === g.key ? "open" : ""} ${active === g.key ? "active" : ""}`}
                onMouseEnter={() => window.matchMedia("(hover: hover)").matches && setOpen(g.key)}
                onMouseLeave={() => window.matchMedia("(hover: hover)").matches && setOpen(null)}
              >
                <button
                  className="navbtn"
                  aria-expanded={open === g.key}
                  onClick={() => setOpen(open === g.key ? null : g.key)}
                >
                  {g.label}
                  <span className="caret" aria-hidden>
                    ▾
                  </span>
                </button>
                <div className="megamenu" role="menu">
                  {g.links.map((l) => (
                    <a key={l.label} role="menuitem" href={linkHref(l)} onClick={() => setOpen(null)}>
                      <span>{l.label}</span>
                      {l.note && <small>{l.note}</small>}
                    </a>
                  ))}
                </div>
              </div>
            ))}
          </nav>
          <QuickSearch />
          <button className="burger" aria-label="Open main menu" onClick={() => setMobile(!mobile)}>
            <span />
            <span />
            <span />
          </button>
        </div>
      </header>
      <main className="page">{children}</main>
      <Footer />
    </div>
  );
}

function QuickSearch() {
  const [v, setV] = useState("");
  return (
    <form
      className="quicksearch"
      role="search"
      onSubmit={(e) => {
        e.preventDefault();
        go("vehicles", new URLSearchParams(v.trim() ? { q: v.trim() } : {}));
        setV("");
      }}
    >
      <SearchIcon />
      <input value={v} onChange={(e) => setV(e.target.value)} placeholder="Search cars…" aria-label="Search cars" />
    </form>
  );
}

function Footer() {
  return (
    <footer className="sitefoot">
      <div className="foot-inner">
        <div className="foot-brand">
          <a className="brand" href={href("")}>
            <BrandMark />
            <span className="brand-word">
              FH6 <b>ULTIMATE</b>
            </span>
          </a>
          <p>
            A local, offline Forza Horizon 6 car database, upgrade catalogue and build tool. Every value comes from an
            imported source and keeps its provenance; estimates are always labelled.
          </p>
        </div>
        {NAV.slice(0, 4).map((g) => (
          <div key={g.key} className="foot-col">
            <h4>{g.label}</h4>
            {g.links.map((l) => (
              <a key={l.label} href={linkHref(l)}>
                {l.label}
              </a>
            ))}
          </div>
        ))}
      </div>
      <div className="foot-base">
        <span>Unofficial fan tool. Not affiliated with Microsoft, Xbox Game Studios or Playground Games.</span>
        <a href={href("data")}>Data sources</a>
      </div>
    </footer>
  );
}

export interface Crumb {
  label: string;
  href?: string;
}

export function Breadcrumbs({ items }: { items: Crumb[] }) {
  return (
    <nav className="crumbs" aria-label="Breadcrumb">
      <a href={href("")}>Home</a>
      {items.map((c, i) => (
        <span key={i}>
          <span className="sep" aria-hidden>
            /
          </span>
          {c.href ? <a href={c.href}>{c.label}</a> : <span aria-current="page">{c.label}</span>}
        </span>
      ))}
    </nav>
  );
}

export function PageHeader({
  eyebrow,
  title,
  sub,
  crumbs,
  actions,
}: {
  eyebrow?: string;
  title: ReactNode;
  sub?: ReactNode;
  crumbs?: Crumb[];
  actions?: ReactNode;
}) {
  return (
    <header className="pagehead">
      {crumbs && <Breadcrumbs items={crumbs} />}
      <div className="pagehead-row">
        <div>
          {eyebrow && <div className="eyebrow">{eyebrow}</div>}
          <h1>{title}</h1>
          {sub && <p className="lede">{sub}</p>}
        </div>
        {actions && <div className="pagehead-actions">{actions}</div>}
      </div>
    </header>
  );
}

/** Segmented control (cards/table, metric/imperial, tabs). */
export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T;
  options: { value: T; label: ReactNode }[];
  onChange: (v: T) => void;
  label?: string;
}) {
  return (
    <div className="seg" role="group" aria-label={label}>
      {options.map((o) => (
        <button key={o.value} className={o.value === value ? "on" : ""} aria-pressed={o.value === value} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function BrandMark() {
  // Own mark: a stylised rev dial with a needle. Not derived from any other site's logo.
  return (
    <svg className="brandmark" viewBox="0 0 32 32" aria-hidden>
      <path d="M5 23a12 12 0 1 1 22 0" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
      <path d="M16 19 24 9" stroke="var(--accent)" strokeWidth="3" strokeLinecap="round" />
      <circle cx="16" cy="19" r="2.6" fill="var(--accent)" />
    </svg>
  );
}

export function SearchIcon() {
  return (
    <svg className="icon" viewBox="0 0 20 20" aria-hidden>
      <circle cx="8.5" cy="8.5" r="5.5" fill="none" stroke="currentColor" strokeWidth="2" />
      <path d="m13 13 4.5 4.5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}
