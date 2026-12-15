import assert from "node:assert/strict";
import test from "node:test";
import { projectQuoteInput, trafficQuoteInput, trialQuoteAmount } from "../src/modularQuotePreview.ts";

test("project requests contain selections, not prices; repeated modules are canonicalized", () => {
  assert.deepEqual(projectQuoteInput("USD", 2, ["project_template", "dev", "dev"]), {
    kind: "project", currency: "USD", seats: 2, modules: ["dev", "project_template"],
  });
  assert.equal(projectQuoteInput("USD", 1000, ["dev"])?.seats, 1000);
  for (const seats of [0, 1.5, 1001, Infinity]) assert.equal(projectQuoteInput("USD", seats, ["dev"]), null);
  assert.equal(projectQuoteInput("USD", 1, []), null);
  assert.equal(projectQuoteInput("USD", 1, ["unknown"]), null);
});

test("traffic starts at 1 GB and has an independent request", () => {
  assert.deepEqual(trafficQuoteInput("CNY", 1), { kind: "traffic", currency: "CNY", gigabytes: 1 });
  assert.equal(trafficQuoteInput("USD", 100_000)?.gigabytes, 100_000);
  for (const gb of [0, 0.5, 100_001, NaN]) assert.equal(trafficQuoteInput("USD", gb), null);
});

test("only a valid amount in the selected currency is displayed", () => {
  assert.equal(trialQuoteAmount({ currency: "CNY", amount_minor: 450 }, "CNY"), 450);
  assert.equal(trialQuoteAmount({ currency: "USD", amount_minor: 200 }, "CNY"), null);
  for (const amount of ["200", 0, -1, 0.3, NaN, Infinity, Number.MAX_SAFE_INTEGER + 1]) {
    assert.equal(trialQuoteAmount({ currency: "USD", amount_minor: amount }, "USD"), null);
  }
  assert.equal(trialQuoteAmount(null, "USD"), null);
});
