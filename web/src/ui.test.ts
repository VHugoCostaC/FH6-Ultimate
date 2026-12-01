import type { LimitStatus } from "./api";
import { calcLink, parseSpec, piText, piUncertain } from "./Optimizer";
import { describe, expect, it } from "vitest";
import { MISSING, exact, num, value, withUnit } from "./format";
import { href, parseHash } from "./router";
import { ticks } from "./CarDetail";
import { activeFilters, apiQuery, classStyle } from "./Vehicles";
import { bestIndex } from "./Browse";
import { groupFor } from "./Layout";
import { areaChips } from "./Upgrades";
import { modelTitle } from "./Cards";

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
    expect(q.get("sort")).toBe("name");
    expect(q.get("limit")).toBe("30");
    expect(apiQuery(new URLSearchParams(), 5000).get("limit")).toBe("1000");
  });
  it("lists active filters as removable chips, without sort or page settings", () => {
    const f = activeFilters(new URLSearchParams("cls=A&cls=S1&ev=true&sort=pi&view=table&q="));
    expect(f.map((x) => x[2])).toEqual(["Class: A", "Class: S1", "Power: Electric"]);
  });
});

describe("layout", () => {
  it("maps routes to menu groups", () => {
    expect(groupFor(["vehicles", "12"])).toBe("cars");
    expect(groupFor(["optimize"])).toBe("builds");
    expect(groupFor(["top", "class"])).toBe("top");
    expect(groupFor([])).toBeNull();
  });
  it("strips year and make from card titles", () => {
    expect(modelTitle({ name: "1999 Make Model X", year: 1999, make: "Make", model: null })).toBe("Model X");
    expect(modelTitle({ name: "anything", year: 1999, make: "Make", model: "M" })).toBe("M");
  });
});

describe("comparison", () => {
  it("highlights the best value; missing values never win, ties have no winner", () => {
    expect(bestIndex([300, 500, null], "high")).toBe(1);
    expect(bestIndex([3.1, 2.9], "low")).toBe(1);
    expect(bestIndex([5, null], "high")).toBeNull();
    expect(bestIndex([5, 5], "high")).toBeNull();
    expect(bestIndex([1, 2], null)).toBeNull();
  });
});

describe("upgrade categories", () => {
  it("sum distinct names per area in catalogue order", () => {
    const chips = areaChips([
      { slot_type: "Intake", area: "Engine", cars: 3, names: 4, options: 9 },
      { slot_type: "Tyres", area: "Tires", cars: 3, names: 2, options: 5 },
      { slot_type: "Exhaust", area: "Engine", cars: 2, names: 3, options: 6 },
    ]);
    expect(chips).toEqual([
      { area: "Engine", names: 7, slots: 2 },
      { area: "Tires", names: 2, slots: 1 },
    ]);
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

import { buildQuery, piLabel, pwText, rangeText } from "./AllBuilds";

describe("all builds", () => {
  it("prints a power range when the torque-gain rule is unverified, never a midpoint", () => {
    expect(rangeText(null, 100, 102, 1, "kW")).toBe("100–102 kW");
    expect(rangeText(null, 100.2, 100.4, 1, "kW")).toBe("100 kW");
    expect(rangeText(200, null, null, 1, "kW")).toBe("200 kW");
    expect(rangeText(null, null, null, 1, "kW")).toBe(MISSING);
  });
  it("computes power-to-weight only from known values", () => {
    expect(pwText({ power_kw: 300, power_kw_low: null, mass_kg: 1500 }, "metric")).toBe("200 kW/t");
    expect(pwText({ power_kw: null, power_kw_low: null, mass_kg: 1500 }, "metric")).toBe(MISSING);
    expect(pwText({ power_kw: null, power_kw_low: 300, mass_kg: 0 }, "imperial")).toBe(MISSING);
  });
  it("labels PI by how it is known", () => {
    expect(piLabel({ pi: 640, pi_low: 610, pi_high: 670, pi_status: "ESTIMATED" })).toBe("≈ 640 estimated (610–670)");
    expect(piLabel({ pi: 700, pi_low: null, pi_high: null, pi_status: "MEASURED" })).toBe("700 measured in game");
    expect(piLabel({ pi: null, pi_low: null, pi_high: null, pi_status: "UNKNOWN" })).toBe("PI unknown");
  });
  it("builds the API query with a default sort, the car filter and a capped limit", () => {
    const q = buildQuery(new URLSearchParams("cls=A&units=imperial&view=cards&cols=basic&fav=1"), 900, 7);
    expect(q.getAll("cls")).toEqual(["A"]);
    expect(q.get("units")).toBeNull();
    expect(q.get("fav")).toBeNull();
    expect(q.get("sort")).toBe("pi");
    expect(q.get("order")).toBe("desc");
    expect(q.get("car_id")).toBe("7");
    expect(q.get("limit")).toBe("500");
  });
});
