# 四级 CI 验证记录

## 2026-12-16 · 0.1.0.dev4 工作区 · 1.1 入口盘点

| 当前调用 | 迁移目标 |
| --- | --- |
| pr-checks.yml 的 windows 及内联手册、测试路径 | dev 推送 integration-dev，main 候选与推送分别执行 quality，分层入口统一选择范围 |
| ci_docs、ci_backfill、ci_reuse、ci_evidence | 保留语法、来源和运行指纹，退出历史复用，按事件独立输出证据 |
| windows-candidate 与 release.yml 的 candidate_run | main_run_id 定位主分支推送，发布层独立验证和冻结 |
| release_control 的 prepare、过期重建与 publish | 资格核对、只读全量、批准草稿、授权公开，失配即停 |

已对照两个工作流、scripts、test_ci_*、test_release_control、ci-evidence-design 及历史验证记录。实际保护依赖、队列、环境审批和可信来源待远端核实。当前仅一个 worktree，复用项目 .venv，专用目录见资源清单。保留已有业务修复与其他缓存。

## 2.1–2.5 · 文档范围与维护入口（首次检查，六项缺口已在第 9 组修复）

隔离 Git 与差异解析 18 项通过，手册解析、语法与固定入口 6 项通过。测试用伪配置和不可执行占位文件，不代表正式维护工具可用。

真实仓库运行 `uv run --frozen python scripts/check_manual.py MANUAL.md` 返回 1。缺少 scripts/upgrade.ps1、scripts/rollback.ps1、scripts/smoke.py、scripts/verify_upgrade.py，手册未提供两条独立维护命令，共 6 项。关联工程主规范「MCP Server 正式升级工具」与手册主规范「标签克隆安装与原目录升级」。在独立交付工具并修订手册前，适用手册门禁和发布验证受阻。未修改用户手册、Host 配置或用夹具替换真实校验。

## 2026-12-16 · 0.1.0.dev4 工作区 · 第 1 至 4 组

平台为 Windows，uv 0.12.9、CPython 3.12.14。工作树含既有回执修复和规范修改，记录对应本地文件，未把分支头当作本次代码的完整版本。

- 归组前后按完整收集盘点 764 项旧用例。新增归属检查隔离样例 8 项通过。入口无参数退出 2，仅显示用法。人为设置不匹配任何用例的 PYTEST_ADDOPTS 后，入口仍按分层收集。首轮 dev 412 项通过。首轮 main 259 通过、1 失败，安装用例误用协议 is_error 判断结构化业务拒绝，改查 MODEL_NOT_SUPPORTED 后单独通过。main 复验 258 通过、567 未选择，含 169 项契约与 89 项集成，退出 0。期间已替换依赖旧工作流的测试，数量不能与首轮逐项等同。
- 首轮 release 入口 784 项通过，耗时 715.70 秒，无跳过。五组按 unit、component、contract、integration、release_only 分别执行 151、271、168、92、102 项，覆盖压力、并发、恢复、大文件和历史兼容。此为测试入口记录，未取得平台发布资格。
- 文档分支专项首轮 dev 4 项、main 8 项通过。手册解析和固定 CLI 增补后 8 项通过。来源关系覆盖直接祖先、可信已合并来源、无关父提交、缺标签和混改。迁移中曾有普通编辑样例删除发布事实，首轮 30 通过、1 失败，改为只追加普通说明后关联 9 项通过。
- 分支和发布控制脚本测试以合成响应核对来源、运行、尝试、分页、工作流路径、作业和必需步骤，覆盖失败、取消、迟到及证据写入失败。CI-01 至 CI-04 对应 test_ci_tier、test_ci_flow、test_ci_docs、test_ci_manual_only 和 test_manual_gate。临时 Git 历史运行实际分支入口，错误的旁路配置被拒，修正后一次 dev 与两次 main 文档检查通过，发布专属故障哨兵未执行。未对真实 Host 或供应商进行验收。
- 全部 test_ci_*、test_release_control 和 test_manual_gate 定向复验 141 项通过，耗时 49.63 秒。旧 PR 取包、历史复用和过期重建路径不再用于新发布。实际工作流用 actionlint v1.7.7 验证，退出 0。首次选用的 v1.7.9 需要 Go 1.24，本机 Go 1.23.0，未升级系统环境。

## 第 5 至 7 组 · 资格、隔离安装及发布模拟

- 首次启用 Pyright 1.1.414 时 161 项诊断，含 57 项源码。配置项目搜索路径并修复 CI 边界后 117 项。经授权扩展 5.7，补充配置与 RPC 非空收窄、状态更新类型、Windows 句柄绑定、异步工厂及负面测试。保留只读配置非法写入、异常伪造等原有断言。开发工具锁在 dev 组，临时环境 uv sync --frozen --no-install-project 安装 67 个包成功，运行安装未包含新增开发工具。
- 新发布控制测试以合成平台验证主分支历史、错误输入、资格变更、冻结、审批、草稿 ID、部分上传、公开前后复读和摘要失配。首次及后续发布都调用全量入口，失败时不构建。CI-05 与门禁迁移分别见 test_release_control 和 test_ci_transition。演练覆盖缺少实际检查、来源不明、保持旧绑定、在途 PR、授权和回滚。两个迁移方向均通过。
- uv build 首轮发现源码包会包含根目录 .gitignore，核对后允许该文件。第二轮在两个独立空 uv 缓存及独立虚拟环境安装，运行依赖按锁和哈希校验，uv pip check 各检查 31 个包。导入位置、脚本版本及本地探针均通过，协议 2025-11-25、26 个工具。一次缓存重命名遇到 Windows 暂时拒绝访问，uv 自动重试成功。后续在原始构建目录复查双包元数据通过。双包文件名和版本均按 0.1.0.dev4 核对，仅保留本次构建摘要，非正式发行资产。
  - 源码包 SHA-256 为 dcff938d9bb849f2f3540946284652a12af3b91f4be5c9b98ae86a32596c9ebd。
  - wheel SHA-256 为 bed0ce7515c1574241a3fcedd1c98afbe8e566c470f7940e34b1c982c00e9992。
- pip-audit 2.10.1 对 uv 导出的锁定依赖执行严格审计，退出 0，未报告已知漏洞。此项访问公开依赖数据。敏感模式首轮命中测试中的已脱敏签名 URL，按文件名和完整字面量限制两个已核实占位样例，额外密钥或相同路径的新值仍拒绝。重新执行受跟踪文件检查通过，真实手册仍返回上列 6 项错误。验证、构建与安装按隔离分项执行，正式串行入口遇到手册失败会中止。

## 8.2 · 远端只读盘点

2026-12-16 17:05（北京时间）使用 gh api 读取 tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp。仓库公开，默认 main。dev 指向 e8ebe66a2bae6bdd99fdc8ffb29138d427fe8e63，main 指向 fab8f2857650c3d6ccdf1862c35268ffecf4652f。两个分支均返回 protected=false，保护详情均返回 404 Branch not protected，两份生效规则及包含父级的 rulesets 均为空。未发现旧 windows 必需绑定、强制评审或队列规则。开放 PR、环境列表与指定启用变量查询均为空。现有 pr-checks.yml 的平台工作流 ID 为 418125227，状态 active，不能据此证明新检查已运行。

缺少受信来源约束、受保护 main、草稿和公开审批环境。保护及独立核验能力未实测。保留未切换状态，先在受控目标取得新检查来源和阻断证据，再单独授权配置保护与环境。基线未绑定旧门禁，回滚不应凭空添加 windows 或移除已生效的保护。恢复受审工作流且保持发布关闭，复读规则并核对在途 PR。未触发远端 CI、未写入 GitHub、未发布。

## 复验结果与边界

- 5.7 修复后执行 `uv run --frozen coverage run --source=src scripts/ci_check.py release`，显式注入无法匹配用例的外部筛选以验证入口清除筛选。退出 0，825 通过，725.71 秒，无跳过。五组发现、选中与执行一致，依次为 191、274、169、89、102。压力、并发、恢复、大文件和历史兼容均执行。coverage report 统计 4,923 条语句，未覆盖 466 条，显示 91%，不包含未接入覆盖率的独立进程执行明细。
- 该轮收集后继续调整了发布和切换测试。最终收集为 853 项，dev 入口复验 492 通过、361 未选择，37.90 秒。变动的 CI 用例另经上述 141 项专项复验。扩展扫描至未跟踪文件后曾命中扫描器内的示例签名参数，改为用参数名构造精确匹配后，发布控制 39 项再验通过。未将分次结果拼接成 853 项同一运行的发布凭据。
- 最终 `uv lock --check` 解析 69 包，`uv run --frozen ruff check .` 通过，`uv run --frozen ruff format --check .` 243 文件合规，`uv run --frozen pyright` 0 错误、0 警告、0 信息，版本入口返回 0.1.0.dev4。上述命令退出 0。核对 7 份相关文档链接、资源清单 JSON、工作树敏感模式及 Git 空白，OpenSpec 严格校验通过。
- 5.3 的完成范围为工具接线、正反例和分项验证。当时真实手册仍有 6 项阻塞（后续结果见第 9 组），未取得第 4 层成功记录。远端 CI、队列、环境审批、正式发布及真实供应商均未运行。现有协议探针历史偶发失败及供应商产物集合未核实状态不变。

## 资源清理

所有测试会话结束后核对进程与目录，逐项解除 381 个 pytest 临时符号链接，再删除 .cache/four-tier-ci 下的临时仓库、测试状态、独立 uv 环境、安装包、Go 和 Node 专用缓存、日志和覆盖率数据。复扫专用根目录不存在，git worktree list 仅原工作区。保留项目受管 .venv 和原有共享工具缓存，不改 Host 配置。资源清单已登记释放。未同步两项增量主规范，未归档。

## 2026-12-16 · 9.1–9.4 · Windows 维护入口

本轮工作树基于 0.1.0.dev4，未发行。独立工具包含 upgrade.ps1、rollback.ps1、verify_upgrade.py、smoke.py，依赖同提交的 maintenance、maintenance_release、maintenance_state、ci_platform 和 release_control。无覆盖开关。AGENTS.md 已登记手册命令。两个入口的 PowerShell 语法、真实手册校验及文档与敏感模式检查退出 0，首次缺少四个文件和两条命令的六项阻塞已消除。此结果不授予发布资格。

- 隔离 Git 副本通过真实 PowerShell 入口运行。仅在测试副本替换发行查询和 Git 标签传输、禁用用户环境读取，使用模拟正式目标 v1.2.3、预热离线 uv 缓存、占位配置和路径含空格的独立工具、安装、外置产物目录及 SQLite。测试检查安装身份、备用清单、文件及 ACL、数据库完整性、原提交与回滚结果。新增文件时回滚在第 5 步非零停止，保留该文件与目标提交。测试移除自己的新增文件后回滚成功。另测篡改备份、错误实例、占用、未结束任务、忽略路径冲突、架构版本不匹配、旧入口、锁漂移、缺失依赖、分页 schema 异常和发布资格不符。十步故障注入为受控替身，含超时，不等于实际等待所有超时或真实平台故障。
- 初版探针创建 Job Object 时空名称被当前绑定拒绝，改用唯一名称后成功。首轮阶段注入 5 通过、10 失败，测试数据路径在真实工具根内，修正独立根后 12 通过、2 失败，进一步将错误脱敏哨兵与正常提示词区分。专项 87 通过后扩充到 94 项，首轮 93 通过、1 失败。删除隔离安装中的 mcp/__init__.py 后，Distribution.files 未报告缺项，改为读取实际 RECORD 并核对路径、存在性、大小和摘要。原缺件副本复验退出 2，完整副本退出 0。
- 最终 `uv run --frozen pytest -q --tb=short --basetemp .cache/maintenance/run6 tests/test_maintenance.py tests/test_manual_gate.py tests/test_ci_tier.py tests/test_release_control.py tests/test_ci_manual_only.py` 退出 0，94 通过，79.78 秒。全仓 Ruff check 和 format --check 退出 0（249 文件），Pyright 1.1.414 复核 0 错误、0 警告、0 信息，uv lock --check 解析 69 包，入口返回 0.1.0.dev4，OpenSpec 严格校验通过。
- 另从本机 Git 标签 v0.1.0.dev4 克隆独立副本，完整提交 9f2d0f2f86896b0c439c4646adeea090fdf2996a。第一次安装输出截取后立即核验出现 VERSION_FAILED，未确认原因。保留原目录独立核验成功，再用完整离线锁定安装命令检查 31 包，verify_upgrade 和 smoke 分别返回 VERSION_OK、DISCOVERY_OK。验证服务身份、协议 2025-11-25、26 个工具及输入 schema、空资源、模板和提示词与 local 禁派发状态。未据此认定真实正式版本间升级或实际 Host 已通过。历史协议探针偶发失败、供应商产物集合待核实状态不变。

## 9.5 · 正式仓库只读复核

2026-12-16 17:28（北京时间）只对正式仓库执行 GitHub GET。dev 和 main 的 HEAD 与 8.2 一致，均 protected=false，生效分支规则及父级规则集为空。开放 PR、环境、仓库 Actions 变量数量均为 0。未配置 release-draft、release-publish 或仓库级 FOUR_TIER_RELEASE_ENABLED。两个工作流均 active，但 main 上 pr-checks.yml 仍为面向 dev、main 的 PR 和手动 windows，release.yml 仍为 prepare、publish。线上定义与新工作树不同，不认定现行发布入口已停用。

dev 的唯一检查来自[旧 PR 运行](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/46128790229/job/140929188724)（GitHub Actions app 15368，windows 成功）。main 当前提交无检查。两个 HEAD 的 push 运行均为 0，缺少 integration-dev 与 quality 证据。v0.1.0.dev4 标签和公开预发布的提交一致，仅源码包、wheel 与 SHA256SUMS.txt，无 qualification.json，不能作为新的正式升级目标。

本轮未创建临时远端仓库、未上传或触发 CI，未改保护、环境、主规范或已发布资产，未归档。8.1、8.3、8.4 仍未验收。未执行第 4 层全量发布验证，未接触真实供应商、用户安装或 Host 配置。

### 本轮构建与清理

离线 uv build 生成本地 0.1.0.dev4 版本源码包和 wheel。首次直接检查输出目录时，多出 uv 创建的单字节 .gitignore，核对内容为星号后按 ci_release.build 的处理方式移除，再执行 inspect_packages 通过。检查范围为双包及其内部清单，未发布或替换已有资产。后续验证记录和资源清单的追加未重新打包。

复扫确认没有持有隔离目录的测试进程。核验 228 个 pytest 符号链接均位于本次目录且指向内部后解除，清除 .cache/maintenance 下的隔离仓库、维护及应用环境、模拟状态和清单、构建包、日志与专用缓存。复扫目录不存在，git worktree list 仅原工作区。资源清单已更新，保留原项目 .venv 及共享缓存。

## 2026-12-16 · 0.1.0 合入候选

维护者选择准备正式候选 v0.1.0，经 PR 依次合入 dev 和 main。8.1、8.3、8.4 保持未完成，正常 PR 与推送检查不替代远端故障、保护切换或审批验收。正式发布和手册事实回填待门禁具备后另行进行。

包版本、uv.lock、手册安装与升级命令已对齐。uv lock --check、uv sync --locked、入口版本 0.1.0、全仓 Ruff 检查及格式（249 文件）、Pyright 零诊断、手册与秘密检查、OpenSpec 严格校验通过。离线 pytest 专项覆盖 test_manual_gate、test_maintenance、test_configuration_docs、test_failure_protocol、test_failure_recovery、test_provider_response、test_release_control，212 通过，80.30 秒。uv build 构建 0.1.0 源码包和 wheel 并通过 inspect_packages，仅作本地内容检查，不用作发行资产。未联系供应商。临时目录 .cache/v010-candidate 已清理并复扫。

### 2.2 · dev 集成后的符号链接夹具修复

[首次 dev 推送](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/49765683509) 在 6334880fd3f29e9f9ca0272f4410c3ceb1a47e80 执行 492 项，test_fallback[link] 失败，暂停推进 main。在临时仓库用进程级 core.symlinks=true 复现，ls-tree 确认第二次 commit -a 把索引中的 MANUAL.md 从 120000 改回 100644，因此实际差异只剩 README。改为只暂存 README，并断言最终链接及可执行位模式。分类规则未放宽。分别以 true 和 false 执行 tests/test_ci_docs.py，各 18 项通过。Ruff、格式及全仓 Pyright 通过。已移除 .cache/ci-link 和 37 个临时链接。远端复验以修复合入后的独立推送记录为准。

## 2026-12-16 · 8.1、8.3、8.4 正式仓库与首次发布

按维护者决定，使用现有候选和真实发布取证。保留只读全量检查、冻结、草稿和公开独立审批。未建立演练仓库，未向正式仓库注入故障。

- [修复后 dev](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/49766269173) 对 6be4caef51b4dfa01adc4be1b3005fe0ee22b5f8 通过 196 单元及 296 组件测试。首次失败后人工暂停推进，不据此推断平台自动阻断。
- [PR 34](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/pull/34) 的[有效候选](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/49766602380) 782a7485344876299434916b363d6b2b30d0e049 及 [main 实际推送](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/49767738779) 7b1535a2e2ab4898ec70b93b4f7b3dd49b782b16 各通过 169 契约及 111 集成测试。共同树 05b68083a563baa196ca2cc3ee197d7d5b58fa25。上述事件发生在规则启用前。
- 8.3 经单独授权于 18:07（UTC+8）启用 [main-release-protection](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/rules/29681703)。原规则、队列、在途 PR 和旧必需检查均无。回读 main 受保护，要求 PR、GitHub Actions 应用 15368 的 quality，禁止删除与强推，无绕过主体，未改 dev。应用绑定无法区分同应用同名工作流。独立运行 qualify 核对分支工作流路径、ID 418125227、推送事件、SHA、尝试 1、作业 153318357904 及步骤通过，后续合并仍须独立核验来源。
- 两个审批环境仅允许 main 分支，指定维护者、允许本人审阅、禁止管理员绕过。确认标签与发行未占用后临时开启发布，18:08:32（UTC+8）发起[受控发布](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/49771533147)。资格作业 153331279204 通过。

### 第 4 层 · 尝试 1

[只读作业 153331579245](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/49771533147/job/153331579245) 通过。独立发现并执行 874 项（196 单元、296 组件、169 契约、111 集成、102 发布专属），跳过和失败均为 0，含压力、并发、恢复、大文件及历史兼容。全量步骤 703.89 秒，覆盖率 90.53%。锁、Ruff、格式、Pyright、文档与秘密检查、依赖审计、构建与双包干净安装检查均退出 0。未调用视频供应商或更改实际 Host。

从 Actions 下载到内存验证三个归档的 SHA-256，回归记录 16985643906、包 16986184527、资格 16986407351。核实目标、推送运行、本次运行、尝试、作业、大小及各文件摘要一致。草稿在维护者审批前处于 waiting。冻结内容如下。

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| zhenzhen_seedancevideo_mcp-0.1.0.tar.gz | 355093 | 979ea7392820025c596b47edd99730f955150e1ef106ddb7cf40a521bc7c4421 |
| zhenzhen_seedancevideo_mcp-0.1.0-py3-none-any.whl | 116524 | 2180b19d8e462b3da42db66d718375911d73e320395999ebecb9489fd71e089c |
| SHA256SUMS.txt | 222 | 954ef41c98353f39e825f33d76320d419b3418824830274be49f0af6ea021f9f |
| qualification.json | 1262 | 9fff360baf93cbc058e3b7e101ba6250f80ff2abde75cf096c1963178281691a |

### 两次审批和正式标签验收

维护者分别批准 release-draft（作业 153340073148）与 release-publish（153341066524）。二者均观察到等待审批及批准后成功。回读 [Release 484610406](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/releases/tag/v0.1.0) 已于 2026-12-16 18:25:35（UTC+8）正式公开，非草稿、非预发布。标签与目标均为 7b1535a2e2ab4898ec70b93b4f7b3dd49b782b16，四项附件大小与摘要逐一匹配。运行完成后确认开关未被其他人修改，删除本次创建的临时变量并回读确认不存在，保留分支保护及审批环境。

使用 .cache/v010-live 两个独立 Git 安装、独立 LOCALAPPDATA、占位凭据及 local 模式。正式版从官方标签克隆，dev4 从该克隆的原版标签检出并核对官方 origin。uv 0.12.9 复用依赖缓存离线 sync --locked --no-dev，分别得到 0.1.0 与 0.1.0.dev4，两版 protocol_probe 均为协议 2025-11-25、26 工具、local=ok。调用正式 upgrade.ps1 核对线上来源、资格和实际 Git 标签，十步通过，UPGRADE_OK v0.1.0。随后在该测试副本用本次备份的 manifest.json 执行 rollback.ps1，十步通过，ROLLBACK_OK 9f2d0f2f86896b0c439c4646adeea090fdf2996a。两次切换后分别核对提交和 .env、含一条已结算模拟任务的 SQLite 库、初始化标记及模拟视频摘要，均未改变。未验证实际 Host 或供应商。保留协议探针历史偶发失败、供应商完整产物集合待核实及已关闭的 Job 生命周期限制。

### 单手册回填与远端结论

按授权仅提交 MANUAL.md。check_manual.py、ci_docs.check_document、git diff --cached --check 及线上四附件大小与摘要比对通过。审阅安装、维护和升级固定提交，历史限制不变。回填不修改标签或发行包。

- [PR 35](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/pull/35) 功能分支 86a0bc7603d6044ad0c98272a2a5ca7a73ee860d 无常规检查。[dev 推送](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/49775289718) 758e99b14e08a6d292738a1390f3bf6f146afe36 通过 3 单元、3 组件。
- [PR 36](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/pull/36) 在必需检查待完成时显示 BLOCKED。草稿运行 49775544723 已取消，未借用结果。核验[当前候选](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/49775559153) ad2d16e64b56771f4bf865fd1aa917330900f09e 通过 3 契约、5 集成，来源绑定上述 dev 运行。确认必需 quality 及各步骤成功、合并状态 CLEAN 后按源 SHA 正常合入。
- [main 推送](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/49775844118) 80d1c62747c457d5959fdf08f81b439e91939fa2 独立通过 3 契约、5 集成。回读三次 evidence.json，scope 均为 documentation，manual_exit 与 exit_code 均为 0，候选比较 changed 为空。两分支树相同，相对 v0.1.0 只改 MANUAL.md。未再次触发发布。复扫临时目录已移除，运行开关已恢复，保护保留。

8.3 配置验收通过。8.1、8.4 正常发布与回填路径通过，完整远端故障验收部分通过。未实测错误手册、旧候选或缺失资格放行尝试、dev 失败时平台自动阻断、失败候选拒绝合并及 main 推送失败拒绝发布。待自然出现可验证的失败或另获隔离验收授权后补证。未启用队列，不适用。没有在正式仓库制造失败，未将本地负面测试或等待中状态算作上述阻断证据。

## 2026-12-16 · 归档复核与已知限制

维护者确认接受两项远端验收限制。[归档任务清单](../openspec/changes/archive/2026-12-16-adopt-four-tier-ci/tasks.md)保留 41/43 项完成，8.1、8.4 未勾选。8.3 已完成。上述发布和手册回填记录证明正常路径通过。归档不扩大验收范围。

| 任务 | 已有证据 | 保留的远端验收限制 |
| --- | --- | --- |
| 8.1 | 正式发布独立执行 874 项测试。手册回填三次检查分别执行 6、8、8 项。旧运行取消，当前候选通过。 | 未在远端实测旧候选、错误手册示例或缺失资格被拒绝，也未逐一构造改名和缺失基线等回退情形。 |
| 8.4 | dev 曾失败并由维护者暂停推进。PR 36 在等待必需检查时受阻，通过后合入。实际发布依次取得两次批准。 | 未实测 dev 失败时平台自动阻断推进、候选失败阻止合并、main 推送失败阻止发布。未启用合并队列，队列验收不适用。 |

后续由维护者在自然发生相关失败或另获授权使用隔离目标时，补记提交、运行链接、阻断结果和修正后的新结果。正式仓库不注入故障。发现误放行时暂停受影响的合并或发布并单独跟踪修复。

[工程实践主规范](../openspec/specs/engineering-practices/spec.md)新增 5 项、修改 1 项、移除 2 项已转为正式要求的审议稿。[Git 协作主规范](../openspec/specs/git-collaboration/spec.md)修改 4 项。保留原有标题、用途、未涉及要求和原有修改项的场景。工程指南已区分正式四级 CI 与仍在审议的双模式升级，[设计文档](../openspec/changes/archive/2026-12-16-adopt-four-tier-ci/design.md)已区分实施前基线和归档时状态。

归档前 `openspec validate adopt-four-tier-ci --type change --strict` 和同步后 `openspec validate --specs --strict` 均退出 0，13 份主规范通过。逐项比对两份增量，无剩余同步差异。移动时核对全部 6 个文件的 SHA-256，保留 `.openspec.yaml`，随后调整任务清单的相对链接。`openspec list --json` 返回空的活动变更列表。本次仅核对文档和既有证据，未新增远端运行、供应商调用或 Host 验收。

归档后复查通过。归档增量与两份主规范一致，`openspec validate --all --strict` 通过 13 项，`uv run --frozen python scripts/check_manual.py MANUAL.md` 和 `git diff --check` 均退出 0。对 10 份 Markdown 检查本地链接、代码围栏和敏感模式，核对资源清单 JSON 与任务计数，均通过。

## 2026-12-17 · 旧版无维护入口时的升级与回滚复验

按[手册](../MANUAL.md#升级与回滚)使用两份官方 Git 克隆。旧安装固定到 v0.1.0.dev4（9f2d0f2f86896b0c439c4646adeea090fdf2996a），不向其中复制工具。维护副本用 `git clone --no-checkout` 获取，核对 origin、v0.1.0 标签、HEAD 和干净工作树后使用锁定依赖。Windows PowerShell 7 环境使用 uv 0.12.9、Python 3.12.14 和已有离线依赖缓存，Git 和 GitHub 资格核验联网。有效策略 RemoteSigned，两入口均为 NotSigned，仅有默认数据流。未解除阻止或改变策略，未实测带互联网标记、AllSigned 或组织拦截。

独立 LOCALAPPDATA、占位密钥、local 模式。正式入口各十步完成，退出码均为 0。UPGRADE_OK 指向 v0.1.0（7b1535a2e2ab4898ec70b93b4f7b3dd49b782b16），回滚使用本次 manifest.json，ROLLBACK_OK 返回原提交和相同备份 ID。升级前、升级后和回滚后均核对 HEAD、版本、锁定环境及 31 个包依赖，协议探针均为 `protocol=2025-11-25 tools=26 resources=0 templates=0 prompts=0 local=ok`。三次比对 .env、含一条已结算模拟任务的 SQLite 库、初始化标记和模拟视频，四份 SHA-256 一致。未接入实际 Host 或供应商。历史探针偶发失败及产物集合待核实状态不变。
