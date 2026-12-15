export const MODULES = ["dev", "test", "preview", "deploy", "project_template"] as const;
export type ProjectModule = (typeof MODULES)[number];
export type QuoteCurrency = "USD" | "CNY";

export type TrialQuoteInput =
  | { kind: "project"; currency: QuoteCurrency; seats: number; modules: readonly ProjectModule[] }
  | { kind: "traffic"; currency: QuoteCurrency; gigabytes: number };

function inRange(value: number, max: number): boolean {
  return Number.isInteger(value) && value >= 1 && value <= max;
}

export function projectQuoteInput(currency: QuoteCurrency, seats: number, modules: readonly ProjectModule[]): TrialQuoteInput | null {
  if (!inRange(seats, 1000) || !modules.length || modules.some((module) => !MODULES.includes(module))) return null;
  return { kind: "project", currency, seats, modules: MODULES.filter((module) => modules.includes(module)) };
}

export function trafficQuoteInput(currency: QuoteCurrency, gigabytes: number): TrialQuoteInput | null {
  return inRange(gigabytes, 100_000) ? { kind: "traffic", currency, gigabytes } : null;
}

export function trialQuoteAmount(value: unknown, currency: QuoteCurrency): number | null {
  if (!value || typeof value !== "object" || !("currency" in value) || value.currency !== currency
    || !("amount_minor" in value) || typeof value.amount_minor !== "number"
    || !Number.isSafeInteger(value.amount_minor) || value.amount_minor < 1) return null;
  return value.amount_minor;
}
