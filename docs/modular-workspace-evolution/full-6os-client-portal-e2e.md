# Full 6-OS Client + Portal Deep E2E（GitHub 原生 Runner）

| 属性 | 值 |
|---|---|
| Workflow | `.github/workflows/full-6os-client-portal-e2e.yml` |
| Orchestrator | `scripts/run-6os-client-portal-deep.py` |
| 触发 | `workflow_dispatch`；默认分支每日 04:30 UTC |
| 边界 | **不含**生产签名/真实支付/公网 NAT |

## 六个 Runner（与发包矩阵对齐）

| name | runs-on | 客户端打包 | 同机官网 | 客户端深入 |
|---|---|---|---|---|
| win-x64 | `windows-latest` | NSIS verify bundle | Chrome CDP | WebView2 |
| win-arm64 | `windows-11-arm` | NSIS | Edge CDP | WebView2 |
| darwin-x64 | `macos-15-intel` | `.app` + `.dmg` | Chrome CDP | WKWebView |
| darwin-arm64 | `macos-latest` | `.app` + `.dmg` | Chrome CDP | WKWebView |
| linux-x64 | `ubuntu-22.04` | `.deb` | Chrome CDP | WebKitGTK + Xvfb |
| linux-arm64 | `ubuntu-24.04-arm` | `.deb` | Chromium CDP | WebKitGTK + Xvfb |

## 同机「官网 ↔ 客户端」模型

每个 cell 本地完成：

1. `pnpm` 构建 `wpmmcc-desktop` + `wpmmcc-web-portal/dist`
2. `cargo build --release --target <triple>`：CLI / MCP / cloud-api / desktop
3. `stage-sidecars` + `tauri build`（`tauri.verify.conf.json`，无签名草稿包）
4. 本机启动 cloud-api + 静态 portal，运行完整的真实浏览器 CDP 测试
5. 本机运行桌面 `--smoke-test`、Fit/Skills（含恢复分类及演示测试）、原生窗口 `ui-e2e` 和 beginner

Portal 与原生窗口都是六平台硬门禁。缺浏览器、缺 `ui-e2e` 二进制、缺证据、进程超时或断言失败都不能算通过。失败时检查对应 job 的日志和 `6os-client-portal-<platform>` 报告。

Linux x64/ARM64 在本机用 Docker 生成 L-C 签名证据，并强制执行 beginner 的 `D-CONTAINER` 真实交付启动。完整矩阵尚未在 Windows/macOS 托管 runner 上配置本机 Linux Docker：浏览器和桌面仍在本机实跑完整 Portal 断言，使用同一 workflow 预检 job 输出的真实 Docker 包及签名证据（只传公开验签材料，不传私钥）。报告以 `validation_source` 区分两种来源。Windows/macOS 上的 beginner 仍只验证离线交付，不计入本机容器启动覆盖。

未签名阶段 portal 下载区继续诚实 `available:false`；签名安装包 ↔ manifest 仍由 **Release 6-Platform（tag）** 负责。

## 派发

```bash
gh workflow run full-6os-client-portal-e2e.yml --repo wpmmcc/wpmmcc-dev2 --ref main
```

单个 Windows 检查修复后，可独立派发两种 Windows 架构，不会取消正在运行的完整矩阵。例如：

```bash
gh workflow run full-6os-client-portal-e2e.yml --repo wpmmcc/wpmmcc-dev2 \
  --ref ci/full-six-platform-no-skip -f scope=windows-fit-skills
```

另外两个检查是 `windows-portal` 和 `windows-native-ui`。这些运行只用于复验对应检查，不替代 `scope=all` 的六平台结果。

`windows-native-ui` 专项使用仅在此专项构建中开启的 Owner 阶段诊断。报告保留最近 64 条允许的环境动作、阶段和耗时，不收集路径、参数、凭据或操作 ID；不调整排空时限或 L3 确认。

`scope=linux-arm64-portal` 只复验 Linux ARM64 的 Portal：在原生 runner 上运行 Chromium、桌面安装桥与本机 Docker，不下载其他 runner 生成的签名证据，也不替代完整矩阵。

`scope=docker-capabilities` 在同一组六个 GitHub 托管 runner 上独立检查本机 Docker。只查询本地 socket 或命名管道，要求同架构 Linux 容器引擎和 Compose。没有引擎、只有 Windows 容器引擎或架构不同均失败；这个预检不启动交付栈，不能计为 `D-CONTAINER` 通过。

`scope=windows-wsl2` 在两个标准托管 Windows runner 上导入校验过 SHA-256 的临时同架构 Linux 实例，验证真实 WSL2 内核后移除。它不启用系统功能、不修改已有发行版，也不安装 Docker；不能计为容器交付覆盖。

`scope=darwin-x64-docker` 只在 `macos-15-intel` 上尝试启动隔离的 x64 Linux Docker VM，运行带 `--with-containers` 的 Beginner 验证，不允许退回无容器模式。它不替代 `scope=all`。
