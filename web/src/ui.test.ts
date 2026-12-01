import type { LimitStatus } from "./api";
import { calcLink, parseSpec, piText, piUncertain } from "./Optimizer";
import { describe, expect, it } from "vitest";
import { MISSING, exact, num, value, withUnit } from "./format";
import { href, parseHash } from "./router";
import { ticks } from "./CarDetail";
import { apiQuery, classStyle } from "./Vehicles";

describe("format", () => {
  it("shows missing values as a dash, never as zero", () => {
    expect(num(null)).toBe(MISSING);
    expect(value(undefined)).toBe(MISSING);
    expect(withUnit(null, "kg")).toBe(MISSING);
    expect(num(0)).toBe("0");
  });
  it("keeps the source's decimals", () => {
    expect(exact(1.234)).toBe("1.234");
    expect(withUnit(1569, "kg")).toBe("1,569 kg");
    expect(value(true)).toBe("Yes");
  });
});

describe("router", () => {
  it("parses paths and queries", () => {
    const r = parseHash("#/vehicles?cls=A&cls=S1&sort=pi");
    expect(r.path).toEqual(["vehicles"]);
    expect(r.query.getAll("cls")).toEqual(["A", "S1"]);
    expect(parseHash("#/vehicles/123").path).toEqual(["vehicles", "123"]);
    expect(parseHash("").path).toEqual([]);
    expect(href("vehicles", new URLSearchParams("q=gt"))).toBe("#/vehicles?q=gt");
  });
});

describe("apiQuery", () => {
  it("passes only API filters, defaults the sort, drops empty values", () => {
    const q = apiQuery(new URLSearchParams("units=imperial&swaps=1&drive_any=AWD&make=&cls=A"));
    expect(q.get("units")).toBeNull();
    expect(q.get("swaps")).toBeNull();
    expect(q.has("make")).toBe(false);
    expect(q.get("drive_any")).toBe("AWD");
    expect(q.get("sort")).toBe("pi");
  });
});

describe("chart ticks", () => {
  it("always reach the data maximum", () => {
    const t = ticks(299);
    expect(t[t.length - 1]).toBeGreaterThanOrEqual(299);
    expect(t[0]).toBe(0);
  });
});

describe("class colours", () => {
  it("picks a readable label colour", () => {
    expect(classStyle("#000001")?.color).toBe("#fff");
    expect(classStyle("#ffd700")?.color).toBe("#000");
    expect(classStyle(null)).toBeUndefined();
  });
});

describe("upgrade formatting", () => {
  it("shows price, weight change and attributes as found", async () => {
    const { price, massDelta, attrText } = await import("./Upgrades");
    expect(price(null)).toBe("—");
    expect(price(1500)).toBe("1,500 CR");
    expect(massDelta(-2)).toBe("-2 kg");
    expect(massDelta(5)).toBe("+5 kg");
    expect(massDelta(null)).toBe("—");
    expect(attrText({ key: "Torque gain", value: "+3.9%", num_value: 3.9, unit: "%" })).toBe("Torque gain: +3.9%");
    expect(attrText({ key: "Max boost (bar)", value: 1.5, num_value: 1.5, unit: "bar" })).toBe("Max boost (bar): 1.5");
  });
});

describe("build calculator labels", () => {
  it("never collapses an unverified range into one number", async () => {
    const { figureText, optionLabel } = await import("./BuildCalculator");
    const base = { value: null, low: null, high: null, unit: "N·m", note: "", detail: {} };
    expect(figureText({ ...base, status: "UNVERIFIED", low: 300, high: 309.2 })).toBe("300.0 – 309.2 N·m");
    expect(figureText({ ...base, status: "UNVERIFIED", low: 300, high: 300.01 })).toBe("300.0 N·m");
    expect(figureText({ ...base, status: "NOT_COMPUTED" })).toBe("—");
    expect(figureText({ ...base, status: "EXACT", value: 2500, unit: "CR" })).toBe("2,500 CR");
    expect(
      optionLabel({ id: 1, name: "Race Intake", level: 3, is_stock: false, price_cr: 1500, mass_kg: -2, attrs: { "Torque gain": "+4.0%" } }),
    ).toBe("Race Intake · 1,500 CR · -2 kg · torque +4.0%");
  });
});

describe("optimizer labels", () => {
  const pi = (status: "MEASURED" | "STOCK" | "ESTIMATED" | "UNKNOWN", limit: LimitStatus | null) => ({
    status,
    pi: status === "UNKNOWN" ? null : 700,
    class_code: status === "UNKNOWN" ? null : "A",
    note: "",
    within_limit: status === "MEASURED" || status === "STOCK" ? limit === "confirmed_in" : null,
    limit_status: limit,
    typical_error: status === "ESTIMATED" ? 37.8 : null,
  });
  it("never shows an estimated or unknown PI as confirmed", () => {
    expect(piText(pi("UNKNOWN", "unknown"))).toBe("PI unknown (cannot be estimated)");
    expect(piText(pi("MEASURED", "confirmed_in"))).toBe("measured, within the limit");
    expect(piText(pi("STOCK", "confirmed_over"))).toBe("stock, over the limit");
    expect(piText(pi("ESTIMATED", "near_limit"))).toBe("estimated, typical error ±38, near the limit: uncertain");
    expect(piUncertain(pi("ESTIMATED", "estimated_in"))).toBe(true);
    expect(piUncertain(pi("MEASURED", null))).toBe(false);
  });
  it("round-trips a build through the calculator link", () => {
    const spec = { car_id: 7, conversions: { aspiration: 3 }, parts: { Intake: 9 } };
    const q = new URLSearchParams(calcLink(spec).split("?")[1]);
    expect(parseSpec(q.get("spec"), 7)).toEqual(spec);
    expect(parseSpec("{bad", 7)).toEqual({ car_id: 7, conversions: {}, parts: {} });
    expect(parseSpec(JSON.stringify(spec), 8)).toEqual({ car_id: 8, conversions: {}, parts: {} });
  });
});
