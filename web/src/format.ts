// Display helpers. A missing value is always shown as an em dash, never as 0 or a guess.

export const MISSING = "—";

export function num(v: unknown, digits = 0): string {
  if (typeof v !== "number" || !Number.isFinite(v)) return MISSING;
  return v.toLocaleString("en-GB", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

/** Shows as many decimals as the source value has (up to `max`), so values are not rounded away. */
export function exact(v: unknown, max = 3): string {
  if (typeof v !== "number" || !Number.isFinite(v)) return MISSING;
  return v.toLocaleString("en-GB", { maximumFractionDigits: max });
}

export function value(v: unknown): string {
  if (v === null || v === undefined || v === "") return MISSING;
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (typeof v === "number") return exact(v);
  return String(v);
}

export function withUnit(v: unknown, unit: string | null): string {
  const s = value(v);
  return s === MISSING || !unit ? s : `${s} ${unit}`;
}
