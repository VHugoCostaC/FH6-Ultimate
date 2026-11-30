import { useEffect, useState } from "react";

// Hash routes keep the app a single static page served by the local API: #/, #/vehicles?…, #/vehicles/123.

export interface Route {
  path: string[];
  query: URLSearchParams;
}

export function parseHash(hash: string): Route {
  const raw = hash.replace(/^#\/?/, "");
  const [p, q = ""] = raw.split("?", 2);
  return { path: p.split("/").filter(Boolean), query: new URLSearchParams(q) };
}

export function href(path: string, query?: URLSearchParams): string {
  const q = query?.toString();
  return `#/${path}${q ? `?${q}` : ""}`;
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parseHash(window.location.hash));
  useEffect(() => {
    const on = () => setRoute(parseHash(window.location.hash));
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}

export function go(path: string, query?: URLSearchParams, replace = false): void {
  const h = href(path, query);
  if (replace) window.history.replaceState(null, "", h);
  else window.location.hash = h;
  if (replace) window.dispatchEvent(new HashChangeEvent("hashchange"));
}
