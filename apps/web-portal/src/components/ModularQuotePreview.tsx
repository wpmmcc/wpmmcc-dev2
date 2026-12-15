import { useEffect, useState } from "react";
import { apiRequest, formatMoney } from "../api";
import {
  MODULES, projectQuoteInput, trafficQuoteInput, trialQuoteAmount,
  type ProjectModule, type QuoteCurrency, type TrialQuoteInput,
} from "../modularQuotePreview";

const LABELS: Record<ProjectModule, string> = {
  dev: "开发",
  test: "测试",
  preview: "预览",
  deploy: "部署",
  project_template: "项目模板",
};

function useTrialQuote(apiBase: string, input: TrialQuoteInput | null, invalidMessage: string) {
  const body = input ? JSON.stringify(input) : "";
  const currency = input?.currency;
  const [result, setResult] = useState<{ apiBase: string; body: string; amount: number | null } | null>(null);

  useEffect(() => {
    if (!body || !currency) return;
    const controller = new AbortController();
    const { signal } = controller;
    const timer = window.setTimeout(() => {
      void apiRequest<unknown>(apiBase, "/v1/billing/trial-quote", null, {
        method: "POST", body, credentials: "omit", signal,
      }).then((response) => {
        if (!signal.aborted) setResult({ apiBase, body, amount: trialQuoteAmount(response, currency) });
      }).catch(() => {
        if (!signal.aborted) setResult({ apiBase, body, amount: null });
      });
    }, 120);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [apiBase, body, currency]);

  if (!currency) return invalidMessage;
  if (result?.apiBase !== apiBase || result.body !== body) return "正在向沙箱服务查询…";
  return result.amount === null
    ? "无法取得试算，请确认本地沙箱服务已启用试算。"
    : formatMoney(result.amount, currency);
}

export default function ModularQuotePreview({ apiBase }: { apiBase: string }) {
  const [currency, setCurrency] = useState<QuoteCurrency>("USD");
  const [seats, setSeats] = useState("1");
  const [modules, setModules] = useState<ProjectModule[]>(["dev"]);
  const [gigabytes, setGigabytes] = useState("1");
  const project = useTrialQuote(apiBase, projectQuoteInput(currency, Number(seats), modules), "请选择 1–1000 个席位及至少一项权限。");
  const traffic = useTrialQuote(apiBase, trafficQuoteInput(currency, Number(gigabytes)), "最低 1 GB，最多 100,000 GB，仅接受整数。");

  return (
    <section className="space-y-4 rounded-2xl border border-amber-200 bg-amber-50 p-5" aria-label="本地计费试算">
      <div>
        <h2 className="font-semibold">本地计费试算</h2>
        <p className="text-sm text-slate-700">仅用于开发联调，不创建订单、不扣款，不影响已购权益。</p>
      </div>
      <label className="flex items-center gap-2 text-sm">
        币种
        <select value={currency} onChange={(event) => setCurrency(event.target.value === "CNY" ? "CNY" : "USD")}>
          <option value="USD">USD</option>
          <option value="CNY">CNY</option>
        </select>
      </label>
      <div className="grid gap-4 md:grid-cols-2">
        <fieldset className="space-y-3 rounded-lg border border-amber-200 p-3">
          <legend className="text-sm font-medium">项目席位与权限</legend>
          <label className="flex items-center gap-2 text-sm">
            席位数
            <input type="number" min="1" max="1000" step="1" value={seats} onChange={(event) => setSeats(event.target.value)} className="w-24 rounded border px-2 py-1" />
          </label>
          <div className="flex flex-wrap gap-3 text-sm">
            {MODULES.map((module) => (
              <label key={module} className="flex items-center gap-1">
                <input type="checkbox" checked={modules.includes(module)} onChange={(event) => {
                  const checked = event.target.checked;
                  setModules((current) => checked ? [...current, module] : current.filter((item) => item !== module));
                }} />
                {LABELS[module]}
              </label>
            ))}
          </div>
          <p role="status" className="text-sm">项目试算：{project}</p>
        </fieldset>
        <fieldset className="space-y-3 rounded-lg border border-amber-200 p-3">
          <legend className="text-sm font-medium">跨设备流量（独立充值）</legend>
          <label className="flex items-center gap-2 text-sm">
            充值 GB
            <input type="number" min="1" max="100000" step="1" value={gigabytes} onChange={(event) => setGigabytes(event.target.value)} className="w-24 rounded border px-2 py-1" />
          </label>
          <p role="status" className="text-sm">流量试算：{traffic}</p>
        </fieldset>
      </div>
    </section>
  );
}
