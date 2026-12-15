import { Container, Square } from "lucide-react";
import type { HardwareReport_Serialize } from "../bindings";
import { useI18n } from "../i18n";
import type { IndexedProjectDto, RunningServiceSummaryDto } from "../services/bridge";
import TipBanner from "../shell/TipBanner";
import { Badge, Button, EmptyHint, Panel, PanelHeader } from "../shell/primitives";
import { ComposeAddresses, ComposeStatus } from "./ComposeRuntime";

interface Props {
  projects: readonly IndexedProjectDto[];
  dockerStatus: HardwareReport_Serialize["docker_status"];
  onCreateProject: () => void;
  onOpenEngineSettings: () => void;
  onOpenServers: () => void;
  runningServices: readonly RunningServiceSummaryDto[];
  stoppingServices: boolean;
  servicesNotice: string | null;
  servicesError: string | null;
  onStopAllServices: () => void;
  onSelectProjectDir: (dir: string) => void;
}

/** T04 global Containers rail — running services / compose list with ownership badges. */
export default function ContainersView({
  projects,
  dockerStatus,
  onCreateProject,
  onOpenEngineSettings,
  onOpenServers,
  runningServices,
  stoppingServices,
  servicesNotice,
  servicesError,
  onStopAllServices,
  onSelectProjectDir,
}: Props) {
  const { t } = useI18n();
  const availableProjects = projects.filter((project) => project.exists_on_disk);
  const engineStatus = !dockerStatus
    ? "runtimeUnknown"
    : dockerStatus.daemon_reachable
      ? "dockerStatusReadyBadge"
      : dockerStatus.cli_available
        ? "dockerStatusStoppedBadge"
        : "dockerStatusMissingBadge";

  const handleStopAll = () => {
    if (!window.confirm(t("containersStopAllConfirm"))) return;
    onStopAllServices();
  };

  return (
    <div className="mx-auto max-w-6xl space-y-4" data-testid="containers-workbench">
      <TipBanner id="containers">{t("tipContainers")}</TipBanner>
      <Panel>
        <PanelHeader
          title={t("containersManageEnvsTitle")}
          desc={t("containersManageEnvsDesc")}
          action={
            <Badge tone={dockerStatus?.daemon_reachable ? "good" : "neutral"}>
              {t(engineStatus)}
            </Badge>
          }
        />
        <div className="flex flex-wrap items-center gap-2 p-4">
          {availableProjects.length > 0 ? (
            <label className="flex items-center gap-2 text-xs">
              {t("containersOpenProjectEnv")}
              <select
                value=""
                onChange={(event) => {
                  if (event.target.value) onSelectProjectDir(event.target.value);
                }}
                className="max-w-64 rounded-md border border-ink-200 px-2 py-1"
              >
                <option value="" disabled>{t("containersChooseProject")}</option>
                {availableProjects.map((project) => (
                  <option key={project.project_id} value={project.root_path}>
                    {project.name}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <p className="text-xs text-ink-600">{t("containersNoIndexedProject")}</p>
          )}
          <Button size="sm" onClick={onCreateProject}>
            {t("containersCreateProject")}
          </Button>
          <Button size="sm" variant="secondary" onClick={onOpenEngineSettings}>
            {t("machineTabDocker")}
          </Button>
          <Button size="sm" variant="secondary" onClick={onOpenServers}>
            {t("containersOpenRemoteTargets")}
          </Button>
        </div>
      </Panel>
      <p className="px-1 text-[11px] text-slate-600" data-testid="containers-demo-hint">
        {t("containersStopDemoHint")}
      </p>

      <Panel>
        <PanelHeader
          title={
            <span className="inline-flex items-center gap-1.5">
              <Container className="h-3.5 w-3.5" />
              {t("shellRunningServicesTitle")}
            </span>
          }
          desc={t("shellGlobalContainersDesc")}
          action={
            <Button
              data-testid="containers-stop-all-btn"
              size="sm"
              variant="danger"
              disabled={runningServices.length === 0 || stoppingServices}
              onClick={handleStopAll}
            >
              <Square className="h-3.5 w-3.5" />
              <span>
                {stoppingServices
                  ? t("runningServicesStopping")
                  : t("runningServicesStopAllBtn")}
              </span>
            </Button>
          }
        />
        <div data-testid="containers-running-services" className="space-y-2 p-4">
          {servicesError && (
            <div
              role="alert"
              className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900"
            >
              {servicesError}
            </div>
          )}
          {servicesNotice && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-900">
              {servicesNotice}
            </div>
          )}
          {runningServices.length === 0 ? (
            <EmptyHint>
              {t(servicesError ? "runtimeUnknown" : "shellRunningServicesEmpty")}
            </EmptyHint>
          ) : (
            <div className="divide-y divide-ink-100 rounded-xl border border-ink-100">
              {runningServices.map((svc) => {
                const ownership = (svc.ownership_kind ?? "project").toLowerCase();
                const isDemo = ownership === "demo";
                return (
                  <div
                    key={`${svc.project_id}:${svc.worktree_id ?? ""}:${svc.service_id}`}
                    className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 text-xs"
                    data-testid={`containers-svc-${svc.service_id}`}
                    data-ownership={isDemo ? "demo" : "project"}
                  >
                    <div className="flex flex-wrap items-center gap-2 font-medium text-ink-900">
                      <span
                        className={`rounded-full px-1.5 py-0.5 text-[10px] font-semibold ${
                          isDemo
                            ? "bg-amber-100 text-amber-900"
                            : "bg-sky-100 text-sky-900"
                        }`}
                        data-testid={
                          isDemo ? "containers-badge-demo" : "containers-badge-project"
                        }
                      >
                        {isDemo
                          ? t("containersOwnershipDemo")
                          : t("containersOwnershipProject")}
                      </span>
                      <button
                        type="button"
                        className="truncate text-left hover:underline"
                        onClick={() => {
                          const dir = (svc as { project_dir?: string }).project_dir;
                          if (dir?.trim()) onSelectProjectDir(dir.trim());
                        }}
                      >
                        {svc.project_name}
                      </button>
                      <span className="text-[10px] font-normal text-ink-500">
                        {t("containersEnvLabel")}:{" "}
                        {svc.environment_label ??
                          svc.worktree_id ??
                          (isDemo ? "demo" : "default")}
                      </span>
                      {svc.worktree_id && <code>{svc.worktree_id}</code>}
                      <span className="text-ink-400">·</span>
                      <code className="text-ink-700">{svc.service_id}</code>
                      {svc.compose && <ComposeStatus runtime={svc.compose} />}
                    </div>
                    <div className="flex flex-wrap items-center gap-3 font-mono text-[11px] text-ink-500">
                      {svc.compose ? (
                        <ComposeAddresses runtime={svc.compose} />
                      ) : (
                        svc.port !== null && <span>:{svc.port}</span>
                      )}
                      {svc.pid !== null && <span>PID {svc.pid}</span>}
                      {svc.preview_proxy_url && <span>{svc.preview_proxy_url}</span>}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </Panel>
    </div>
  );
}
