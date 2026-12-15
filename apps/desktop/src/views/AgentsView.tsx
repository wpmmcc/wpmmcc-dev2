import { Bot, ExternalLink } from "lucide-react";
import type { HardwareReport_Serialize } from "../bindings";
import IssuesAgentsTab from "../components/IssuesAgentsTab";
import { useI18n } from "../i18n";
import TipBanner from "../shell/TipBanner";
import { Badge, Button, Panel, PanelHeader } from "../shell/primitives";

interface Props {
  projectDir: string;
  refreshToken: number;
  tools: readonly HardwareReport_Serialize["tools"][number][];
  probingTools: boolean;
  onProbeTools: () => void;
}

/** T04 global Agents rail — Detect → Install (explicit confirm) → MCP. */
export default function AgentsView({ projectDir, refreshToken, tools, probingTools, onProbeTools }: Props) {
  const { t } = useI18n();

  return (
    <div className="mx-auto max-w-6xl space-y-4" data-testid="agents-workbench">
      <TipBanner id="agents-workbench">{t("tipAgentsWorkbench")}</TipBanner>

      <Panel>
        <PanelHeader
          title={
            <span className="inline-flex items-center gap-1.5">
              <Bot className="h-3.5 w-3.5" />
              {t("shellGlobalAgents")}
            </span>
          }
          desc={t("shellGlobalAgentsDesc")}
        />
        <div className="space-y-3 px-4 py-3 text-xs text-ink-600">
          <p>{t("agentsWorkbenchIntro")}</p>
          <ol className="list-decimal space-y-2 pl-4" data-testid="agents-ia-layers">
            <li>
              <div className="font-medium text-ink-800">{t("agentsLayerDetect")}</div>
              <p className="text-[11px] text-ink-500">{t("agentsNoAutoConfig")}</p>
            </li>
            <li>
              <div className="font-medium text-ink-800">{t("agentsLayerInstall")}</div>
              <p className="text-[11px] text-ink-500">{t("agentsInstallConfirmNote")}</p>
            </li>
            <li>
              <div className="font-medium text-ink-800">{t("agentsLayerMcp")}</div>
            </li>
          </ol>
          <div className="flex flex-wrap gap-2">
            <a
              href="https://docs.wpmmcc.dev/agents"
              target="_blank"
              rel="noreferrer"
              data-testid="agents-docs-jump"
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-[11px] font-medium text-slate-800 hover:bg-slate-50"
            >
              <ExternalLink className="h-3.5 w-3.5" />
              {t("agentsDocsJump")}
            </a>
          </div>
        </div>
      </Panel>

      <Panel>
        <PanelHeader
          title={t("agentsToolsTitle")}
          desc={t("agentsToolsDesc")}
          action={
            <Button size="sm" variant="secondary" disabled={probingTools} onClick={onProbeTools}>
              {t("agentsToolsRefresh")}
            </Button>
          }
        />
        <div className="p-4 text-xs" aria-live="polite" aria-busy={probingTools}>
          {probingTools ? (
            <p>{t("agentsToolsProbing")}</p>
          ) : tools.length === 0 ? (
            <p>{t("agentsToolsUnavailable")}</p>
          ) : (
            <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {tools.map(({ name, installed }) => (
                <li key={name} className="flex items-center justify-between rounded border border-ink-100 px-2 py-1">
                  <code>{name}</code>
                  <Badge tone={installed ? "good" : "neutral"}>
                    {t(installed ? "agentsToolsPresent" : "agentsToolsMissing")}
                  </Badge>
                </li>
              ))}
            </ul>
          )}
        </div>
      </Panel>

      <IssuesAgentsTab
        projectDir={projectDir}
        refreshToken={refreshToken}
        sections={["agents", "runs"]}
      />
    </div>
  );
}
