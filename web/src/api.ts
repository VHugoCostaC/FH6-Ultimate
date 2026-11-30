// Types mirror the local API (src/fh6/api/app.py). Responses are checked minimally at runtime.

export type Severity = "error" | "warning" | "info";

export interface Run {
  id: number;
  source: string;
  source_name: string;
  url: string;
  kind: "fetch" | "validate";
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
};

/** Formats a byte count; never invents a value for a missing one. */
export function formatBytes(n: number | null | undefined): string {
  if (n === null || n === undefined) return "unknown";
  if (n < 1024) return `${n} B`;
  if (n < 1024 ** 2) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 ** 2).toFixed(1)} MB`;
}
