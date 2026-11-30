// Types mirror the local API (src/fh6/api/app.py). Responses are checked minimally at runtime.

export type Severity = "error" | "warning" | "info";

export interface Run {
  id: number;
  source: string;
  source_name: string;
  url: string;
  kind: "fetch" | "validate" | "import";
  started_at: string;
  finished_at: string | null;
  raw_path: string;
  file_sha256: string;
  file_bytes: number;
  source_generated: string | null;
  record_count: number | null;
  parser_version: string;
  status: "ok" | "ok_with_warnings" | "failed";
  summary: {
    counts?: Record<Severity, number>;
    stats?: Record<string, unknown>;
  };
}

export interface Meta {
  version: string;
  schema_version: number;
  data_dir: string;
  database_present: boolean;
  catalog: { cars: number; import_run_id: number | null };
  runs: Run[];
}

export interface IssueRow {
  id: number;
  severity: Severity;
  code: string;
  record_id: string | null;
  path: string;
  message: string;
  value: unknown;
}

export interface IssuesPage {
  run_id: number;
  total: number;
  by_code: { code: string; severity: Severity; n: number }[];
  items: IssueRow[];
}

export interface CatalogImport {
  id: number;
  finished_at: string | null;
  source_generated: string | null;
  file_sha256: string;
  raw_path: string;
  source_name: string;
  url: string;
}

/** One row of the vehicle list. Every value may be null: null means the source has no value. */
export interface CarListItem {
  id: number;
  name: string;
  year: number | null;
  make: string | null;
  model: string | null;
  country: string | null;
  type: string | null;
  rarity: string | null;
  unlock_source: string | null;
  class_code: string | null;
  pi: number | null;
  max_pi: number | null;
  max_class: string | null;
  drive: string | null;
  placement: string | null;
  engine: string | null;
  aspiration: string | null;
  ev: boolean | null;
  power_hp: number | null;
  power_kw: number | null;
  torque_nm: number | null;
  torque_lbft: number | null;
  mass_kg: number | null;
  mass_lb: number | null;
  front_pct: number | null;
  top_kph: number | null;
  top_mph: number | null;
  t0_60_s: number | null;
  price_cr: number | null;
  r_speed: number | null;
  r_handling: number | null;
  r_accel: number | null;
  r_launch: number | null;
  r_braking: number | null;
  r_offroad: number | null;
  unobtainable: boolean | null;
  autoshow: boolean | null;
}

export interface CarsPage {
  total: number;
  items: CarListItem[];
  import: CatalogImport | null;
}

export interface FacetValue {
  value: string;
  n: number;
}

export interface CarClass {
  code: string;
  max_pi: number;
  color: string | null;
}

export interface Facets {
  cars: number;
  pi: [number | null, number | null];
  year: [number | null, number | null];
  classes: CarClass[];
  class_counts: FacetValue[];
  makes: FacetValue[];
  types: FacetValue[];
  drives: FacetValue[];
  drive_swaps: FacetValue[];
  rarities: FacetValue[];
  unlock_sources: FacetValue[];
  placements: FacetValue[];
  countries: FacetValue[];
  import: CatalogImport | null;
}

export type FieldStatus = "game" | "source_estimate" | "game_or_source_sim" | "source_derived";

export interface FieldInfo {
  column: string;
  label: string;
  unit: string | null;
  group: string;
  status: FieldStatus;
  source_field: string;
}

export interface FieldsPayload {
  fields: FieldInfo[];
  statuses: Record<FieldStatus, string>;
}

export interface EngineSwap {
  seq: number;
  name: string | null;
  game_name: string | null;
  family: string | null;
  layout: string | null;
  cylinders: number | null;
  aspiration: string | null;
  displacement_l: number | null;
  diesel: boolean | null;
  from_car: string | null;
  from_car_id: number | null;
  power_hp: number | null;
  power_kw: number | null;
  torque_nm: number | null;
  torque_lbft: number | null;
  price_cr: number | null;
}

export interface CarDetail {
  car: Record<string, string | number | boolean | null> & { id: number; name: string };
  class: CarClass | null;
  drive_swaps: string[];
  engine_swaps: EngineSwap[];
  curve: { rpm: number[]; torque_nm: number[]; power_kw: number[] } | null;
  import: CatalogImport | null;
}

async function getJson<T>(url: string): Promise<T> {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return (await r.json()) as T;
}

export const api = {
  meta: () => getJson<Meta>("/api/meta"),
  issues: (runId: number, severity?: Severity) =>
    getJson<IssuesPage>(
      `/api/runs/${runId}/issues?limit=200${severity ? `&severity=${severity}` : ""}`,
    ),
  cars: (query: URLSearchParams) => getJson<CarsPage>(`/api/cars?${query.toString()}`),
  facets: () => getJson<Facets>("/api/cars/facets"),
  fields: () => getJson<FieldsPayload>("/api/cars/fields"),
  car: (id: number) => getJson<CarDetail>(`/api/cars/${id}`),
};

/** Formats a byte count; never invents a value for a missing one. */
export function formatBytes(n: number | null | undefined): string {
  if (n === null || n === undefined) return "unknown";
  if (n < 1024) return `${n} B`;
  if (n < 1024 ** 2) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 ** 2).toFixed(1)} MB`;
}
