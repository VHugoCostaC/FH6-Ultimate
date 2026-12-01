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

export interface UpgradeAttr {
  key: string;
  value: unknown;
  num_value: number | null;
  unit: string | null;
}

export interface UpgradeOption {
  id: number;
  source_option_id: number | null;
  name: string;
  level: number | null;
  is_stock: boolean;
  price_cr: number | null;
  mass_kg: number | null;
  manufacturer: string | null;
  attrs: UpgradeAttr[];
}

export interface UpgradeSlot {
  slot_type: string;
  part_key: string;
  category: string;
  options: UpgradeOption[];
}

export interface UpgradeArea {
  area: string;
  slots: UpgradeSlot[];
}

export interface Conversion extends UpgradeOption {
  sub_tree: UpgradeArea[];
}

export interface CarUpgrades {
  car_id: number;
  base: UpgradeArea[];
  conversions: { kind: string; entries: Conversion[] }[];
  counts: { base_slots: number; base_options: number; conversion_entries: number; conversion_subtree_options: number };
}

export interface PartSlot {
  slot_type: string;
  area: string;
  cars: number;
  names: number;
  options: number;
}

export interface PartName {
  slot_type: string;
  name: string;
  cars: number;
  in_base: number;
  in_conversions: number;
  price_min: number | null;
  price_max: number | null;
}

export interface PartCar {
  id: number;
  name: string;
  class_code: string | null;
  pi: number | null;
  offers: {
    via: { kind: string; name: string } | null;
    price_cr: number | null;
    mass_kg: number | null;
    is_stock: boolean;
    level: number | null;
    manufacturer: string | null;
  }[];
}

export interface EngineSwapRow {
  name: string;
  game_name: string | null;
  family: string | null;
  layout: string | null;
  cylinders: number | null;
  aspiration: string | null;
  displacement_l: number | null;
  diesel: boolean | null;
  from_car: string | null;
  from_car_id: number | null;
  cars: number;
  hp_min: number | null;
  hp_max: number | null;
  nm_min: number | null;
  nm_max: number | null;
  price_min: number | null;
  price_max: number | null;
}

export interface EngineSwapCar {
  id: number;
  name: string;
  class_code: string | null;
  pi: number | null;
  stock_engine: string | null;
  power_hp: number | null;
  power_kw: number | null;
  torque_nm: number | null;
  torque_lbft: number | null;
  price_cr: number | null;
}

const qs = (o: Record<string, string | null | undefined>) =>
  new URLSearchParams(Object.entries(o).filter((e): e is [string, string] => !!e[1])).toString();

export const upgradesApi = {
  car: (id: number) => getJson<CarUpgrades>(`/api/cars/${id}/upgrades`),
  slots: () =>
    getJson<{ slots: PartSlot[]; totals: { options: number; base_options: number; subtree_options: number; conversion_entries: number; cars: number } }>(
      "/api/parts/slots",
    ),
  names: (slot: string | null, q: string | null, area: string | null = null) =>
    getJson<{ total: number; items: PartName[] }>(`/api/parts/names?${qs({ slot, q, area })}`),
  partCars: (slot: string, name: string) =>
    getJson<{ total: number; cars: PartCar[] }>(`/api/parts/cars?${qs({ slot, name })}`),
  engines: (q: string | null) => getJson<{ total: number; items: EngineSwapRow[] }>(`/api/engine-swaps?${qs({ q })}`),
  engineCars: (name: string, game_name: string | null) =>
    getJson<{ total: number; cars: EngineSwapCar[] }>(`/api/engine-swaps/cars?${qs({ name, game_name })}`),
};

export type FigureStatus = "EXACT" | "ESTIMATED" | "UNVERIFIED" | "NOT_COMPUTED";

export interface Figure {
  status: FigureStatus;
  value: number | null;
  low: number | null;
  high: number | null;
  unit: string | null;
  note: string;
  detail: Record<string, unknown>;
}

export interface Problem {
  level: "error" | "warning";
  code: string;
  message: string;
  slot_type: string | null;
}

export interface Observation {
  id: number;
  build_id: number;
  parts_sha1?: string;
  metric: string;
  value: number;
  unit: string | null;
  method: string;
  observed_at: string;
  note: string;
  current?: boolean;
}

export interface CalcOption {
  id: number;
  name: string;
  level: number | null;
  is_stock: boolean;
  price_cr: number | null;
  mass_kg: number | null;
  manufacturer?: string | null;
  attrs: Record<string, unknown>;
}

export interface CalcResult {
  car: {
    id: number;
    name: string;
    pi: number | null;
    class_code: string | null;
    mass_kg: number | null;
    front_pct: number | null;
    power_kw: number | null;
    power_hp: number | null;
    torque_nm: number | null;
    torque_lbft: number | null;
  };
  valid: boolean;
  problems: Problem[];
  conversions: { kind: string; chosen_id: number | null; entries: CalcOption[] }[];
  slots: { area: string; slot_type: string; origin: string | null; chosen_id: number | null; options: CalcOption[] }[];
  figures: { cost: Figure; mass: Figure; torque_nm: Figure; power_kw: Figure };
  pi: PIInfo | null;
  fingerprint: string;
  measured: Record<string, Observation>;
  saved_builds: { id: number; name: string }[];
}

export interface PIInfo {
  status: "MEASURED" | "STOCK" | "ESTIMATED" | "UNKNOWN";
  pi: number | null;
  class_code: string | null;
  note: string;
  low?: number | null;
  high?: number | null;
  typical_error?: number | null;
  ignored?: string[];
}

export interface Spec {
  car_id: number;
  conversions: Record<string, number>;
  parts: Record<string, number>;
}

export interface SavedBuild {
  build: { id: number; car_id: number; name: string; notes: string; parts_sha1: string; created_at: string; updated_at: string };
  spec: Spec;
  missing: string[];
  observations: Observation[];
}

export interface BuildListItem {
  id: number;
  car_id: number;
  car_name: string | null;
  name: string;
  updated_at: string;
  measured_pi: number | null;
}

async function send<T>(method: string, url: string, body?: unknown): Promise<T> {
  const r = await fetch(url, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!r.ok) {
    let detail = "";
    try {
      const j = (await r.json()) as { detail?: unknown };
      detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {
      /* no JSON body */
    }
    throw new Error(`${url}: HTTP ${r.status}${detail ? ` — ${detail}` : ""}`);
  }
  return (await r.json()) as T;
}

export const buildsApi = {
  calc: (spec: Spec) => send<CalcResult>("POST", "/api/calc", spec),
  list: (carId?: number) => getJson<{ items: BuildListItem[] }>(`/api/builds${carId ? `?car_id=${carId}` : ""}`),
  get: (id: number) => getJson<SavedBuild>(`/api/builds/${id}`),
  create: (spec: Spec, name: string, notes: string) => send<SavedBuild>("POST", "/api/builds", { ...spec, name, notes }),
  update: (id: number, spec: Spec, name: string, notes: string) =>
    send<SavedBuild>("PUT", `/api/builds/${id}`, { ...spec, name, notes }),
  remove: (id: number) => send<{ deleted: number }>("DELETE", `/api/builds/${id}`),
  observe: (id: number, metric: string, value: number, unit: string | null, note: string) =>
    send<SavedBuild>("POST", `/api/builds/${id}/observations`, { metric, value, unit, note }),
  removeObservation: (id: number) => send<{ deleted: number }>("DELETE", `/api/observations/${id}`),
};

export interface CaptureCheck {
  check: string;
  level: "block" | "confirm";
  ok: boolean | null;
  detail: string;
}

export interface CaptureStatus {
  active: boolean;
  build_id?: number;
  port?: number;
  packets?: number;
  driving_packets?: number;
  bad_packets?: number;
  sizes?: Record<string, number>;
  car?: {
    car_ordinal: number;
    class_code: string | null;
    pi: number;
    drivetrain: string | null;
    num_cylinders: number;
    packets: number;
  } | null;
  peaks?: {
    power_kw: number | null;
    power_rpm: number | null;
    torque_nm: number | null;
    torque_rpm: number | null;
    engine_max_rpm: number | null;
    full_throttle_seen: boolean;
  };
  checks?: CaptureCheck[];
  layout?: { check: string; ok: boolean; detail: string }[];
  can_save?: boolean;
  needs_confirmation?: string[];
}

export const captureApi = {
  start: (buildId: number, port: number) => send<CaptureStatus>("POST", "/api/captures", { build_id: buildId, port }),
  current: () => getJson<CaptureStatus>("/api/captures/current"),
  stop: (save: boolean, confirm: string[], recordPeaks: boolean) =>
    send<{ saved: boolean }>("POST", "/api/captures/current/stop", { save, confirm, record_peaks: recordPeaks }),
};

export interface SlotInfo {
  slot_type: string;
  area: string;
  origins: (string | null)[];
  has_gain: boolean;
  has_mass: boolean;
}

export interface OptimizeSlots {
  car_id: number;
  objectives: string[];
  slots: SlotInfo[];
  defaults: Record<string, string[]>;
  conversion_kinds: { kind: string; entries: number }[];
  stock: { power_kw: number | null; mass_kg: number | null; pi: number | null };
}

export interface OptimizeIn {
  objective: string;
  start: Spec;
  free_slots: string[] | null;
  vary_conversions: string[];
  budget_cr: number | null;
  max_mass_kg: number | null;
  min_power_kw: number | null;
  pi_limit: number | null;
  top_k: number;
}

export type LimitStatus = "confirmed_in" | "confirmed_over" | "estimated_in" | "near_limit" | "estimated_over" | "unknown";

export interface OptimizePI extends PIInfo {
  within_limit: boolean | null;
  limit_status?: LimitStatus | null;
}

export interface OptimizeResult {
  rank: number;
  spec: Spec;
  fingerprint: string;
  is_stock: boolean;
  changes: { what: string; name: string }[];
  figures: { cost: Figure; mass: Figure; torque_nm: Figure; power_kw: Figure };
  pi: OptimizePI;
  equivalent_options: Record<string, string[]>;
}

export interface OptimizeRun {
  rule: "additive" | "multiplicative" | null;
  status: "EXHAUSTIVE" | "INCOMPLETE";
  stats: { nodes: number; leaves: number; pruned_bound: number; pruned_limits: number; rejected: number; seconds: number };
  results: OptimizeResult[];
}

export interface OptimizeOut {
  version: string;
  car: { id: number; name: string; pi: number | null; class_code: string | null };
  objective: string;
  limits: { budget_cr: number | null; max_mass_kg: number | null; min_power_kw: number | null; pi_limit: number | null };
  scope: {
    free_slots: string[];
    vary_conversions: string[];
    conversion_sets: number;
    not_evaluated: { conversions: Record<string, string>; reason: string }[];
    unpriced_options: string[];
  };
  runs: OptimizeRun[];
  pi_model: { version: string; cars: number; typical_error: number; p90_error: number } | null;
  rules_agree_on_best: boolean | null;
  seconds: number;
  measured_builds: { build_id: number; name: string; spec: Spec; pi: OptimizePI; figures: OptimizeResult["figures"] }[];
}

export const optimizeApi = {
  slots: (carId: number) => getJson<OptimizeSlots>(`/api/optimize/${carId}/slots`),
  run: (body: OptimizeIn) => send<OptimizeOut>("POST", "/api/optimize", body),
};

/** One row of the build database. Missing = not modelled or not known; never filled with a guess. */
export interface BuildDbRow {
  id: number;
  source: "recommender" | "saved";
  build_id: number | null;
  name: string | null;
  car_id: number;
  objective: string | null;
  rule: string | null;
  target_class: string | null;
  rank: number | null;
  search_status: string | null;
  fingerprint: string;
  spec: Spec;
  changes: { what: string; name: string }[];
  upgrade_count: number;
  pi: number | null;
  pi_low: number | null;
  pi_high: number | null;
  pi_status: string;
  class_code: string | null;
  cost_cr: number | null;
  cost_status: string | null;
  mass_kg: number | null;
  mass_status: string | null;
  power_kw: number | null;
  power_kw_low: number | null;
  power_kw_high: number | null;
  power_status: string | null;
  torque_nm: number | null;
  torque_nm_low: number | null;
  torque_nm_high: number | null;
  torque_status: string | null;
  drive: string | null;
  engine: string | null;
  aspiration: string | null;
  tire_compound: string | null;
  displacement_l: number | null;
  car_name: string;
  year: number | null;
  make: string | null;
  model: string | null;
  type: string | null;
  country: string | null;
  dlc: string | null;
  rarity: string | null;
  stock_pi: number | null;
  stock_class: string | null;
  unobtainable: number | null;
}

export interface BuildDbRun {
  id: number;
  started_at: string;
  finished_at: string | null;
  optimizer_version: string;
  params: Record<string, unknown>;
  cars: number;
  rows: number;
  incomplete: number;
  not_run: number;
}

export interface BuildDbPage {
  total: number;
  total_all: number;
  items: BuildDbRow[];
  run: BuildDbRun | null;
}

export interface BuildDbFacets {
  total: number;
  cars: number;
  classes: CarClass[];
  class_counts: FacetValue[];
  drives: FacetValue[];
  types: FacetValue[];
  makes: FacetValue[];
  countries: FacetValue[];
  tires: FacetValue[];
  pi_statuses: FacetValue[];
  sources: FacetValue[];
  run: BuildDbRun | null;
}

export const buildDbApi = {
  list: (q: URLSearchParams) => getJson<BuildDbPage>(`/api/build-db?${q.toString()}`),
  facets: () => getJson<BuildDbFacets>("/api/build-db/facets"),
  generateCar: async (carId: number) => {
    const r = await fetch(`/api/build-db/generate/${carId}`, { method: "POST" });
    if (!r.ok) throw new Error(`generate: HTTP ${r.status}`);
    return (await r.json()) as { run_id: number; rows: number; incomplete: number; not_run: number; seconds: number };
  },
};
