# 独立 Windows 安装维护入口 · 本地验证

2026-12-24，feature/standalone-windows-installer。范围见[任务清单](../openspec/changes/archive/2026-12-24-introduce-standalone-windows-installer/tasks.md)。本地开发验证，不提供正式发布资格。

## 输入与隔离

- 保留 v0.1.5 历史五件规则和现行手册。新版本号、实际安装入口摘要和正式包间来源均未批准，`installer/targets.json` 保持空集合。通过测试夹具启用六件分支。未向现有 Release 添加文件。
- Go 1.27.5 在工作区内解包，下载来源及摘要见[第四层指南](four-tier-ci.md)。仅使用标准库。使用局部 uv 0.12.9 验证旧路径，保留本机 uv 0.14.0。合成状态、临时 Git 仓库和本地协议探针与用户安装隔离。未改全局工具、Host 配置或发起视频任务。
- 使用已核对的 v0.1.5 公开三件下载材料、独立 notice 和官方 Python 3.14.11 嵌入式原包验证真实旧载荷。另一组本地模拟只在副本中换入待测 CLI，更新内外层摘要和模拟索引后编译测试 EXE。没有重写正式发行材料。两组结果不能解释为 v0.1.5 已公开 EXE。

## 验证与结果

| 任务 | 已观察到的结果 |
| --- | --- |
| 1、3、4 | installer 内运行 go test 和 go vet。最终启用 SEEDANCE_V015_FIXTURE 时 12 项通过（47.96 秒），含恢复入口保留、自动取得本地映射的真实旧包材料、第二目录只用转交材料复验、中文路径安装、重复拒绝和额外工具文件拒绝。未提供夹具时历史材料用例默认跳过。覆盖无 D 盘、显式选目录、取消、只读哨兵、候选隔离、逐文件替换、重算外包摘要、ZIP 链接和尺寸限制。 |
| 1、4、7.3 | 在工作区 dist 构建模拟单文件，go version -m 确认 windows/amd64、CGO_ENABLED=0。单独目录仅携带自用 ZIP、独立凭据及从包中核对的入口，在仅有 Windows System32 的进程 PATH 下，从另一工作目录用标准输入走菜单 1、本地包、空目录安装。两次独立构建演练均得到本地协议通过与 application.json。未把重定向输入当作实际鼠标双击。 |
| 2、6 | tests/test_windows_installer.py、test_ci_package_gate.py、test_release_control.py 与既有证明测试覆盖精确集合、入口替换、缺件、错批、错误平台、审批、回执、记录成对新增或撤回。模拟启动来宾前截停，检查冻结目录与候选索引。调整后只从只读冻结目录选取演练入口，相关 77 项通过。两个来宾 PS1 均通过语法解析。 |
| 5 | Go 路由与清单测试结合原 Python 维护测试，覆盖三种 Git 原目录、Git 0.1.3 迁入分流、合成包升级、锁和历史准入、同清单续办、回滚中断、损坏重建与超时或权限异常保留。核对配置、SQLite、素材和产物，拒绝新增数据覆盖。恢复入口与已核验的私有环境和材料保留在应用目录外。没有对每个来源执行真实发行 EXE 全流程。 |
| 7 | [六主题模板](windows-installer-member.md)使用待定参数，校验器覆盖版本、固定网址、摘要、菜单、回滚对应关系。旧 MANUAL.md 保留原操作。目标版本进入候选时再将模板合入公开手册，按同版两项条件决定回填位置。 |

7.1 保持未勾选。入口链接、摘要及单文件流程已通过模板和隔离演练。现行 v0.1.5 缺少正式 EXE，不能把测试文件当成推荐下载项。候选版本确定后合入对应手册，实际公开后再核对只下载一个 EXE 的真实路径。

## 本地检查入口

- 在 installer 目录执行 `go test -count=1 -v ./...`、`go vet ./...`。历史兼容用例额外提供 SEEDANCE_V015_FIXTURE，指向与原件摘要相符的独立材料目录。Go 测试通过本地映射提供公开数据，不连接真实发布端。
- 在工作树根执行 `python -m pytest -q tests/test_application_maintenance.py tests/test_windows_installer.py tests/test_application_routes.py tests/test_ci_package_gate.py tests/test_release_control.py tests/test_manual_gate.py`，另测历史 Git、维护恢复、手册交付与 Schema 5。每批独立指定工作区 basetemp。
- `uv run --frozen ruff check .`、`uv run --frozen ruff format --check .`、Pyright、`uv run --frozen python scripts/check_manual.py MANUAL.md` 和入口版本检查均退出 0。391 个 Python 文件格式通过，Pyright 0 错误 0 警告。使用 `uv build --offline` 指定临时输出目录成功构建当前 0.1.5 版源码包与 wheel。
- 对照[资源登记](test-resource-register.json)清理本次独立 SDK、环境、材料副本和合成目录。保留承载未提交变更的工作树和原发行材料。

## 回归过程

- 首轮维护与交付相关 617 项通过。后续组合 569 通过、1 失败，旧 PowerShell 演练前置要求 uv 0.12.9；局部切换后该项单独通过。
- 固定 uv 后 631 通过、10 失败。合成 9.9.8 来源仍声明五件，命中 UNSUPPORTED_OR_AMBIGUOUS。按新六件身份修正夹具，历史五件与错配负例继续保留。复跑中 245 通过、1 项候选测试因前序夹具清理后缺少维护模块搜索路径失败。测试显式注入本地源码目录后，重跑应用维护、入口、路由、包门禁、发行控制和手册门禁共 290 项全部通过。批次有重叠，不累加为全仓通过数。
- 应用请求夹具与子进程测试仅覆盖受测路径。未做系统级网络审计。未运行真实第四层、Windows Sandbox、真实发布、实际 Host 或供应商。保留 Windows 深路径 DLL 加载、恢复目录偶发拒绝访问和系统拦截的既有风险。
- 正式阶段仍须实测真实同批 EXE、联网与断网对照、支持矩阵各来源的恢复和原版协议，分别审批草稿与公开。公开后独立送审静态记录，再匿名复验。演练索引和测试凭据均不可用于正式安装。

## Verification Report: introduce-standalone-windows-installer

2026-12-24 · 归档前轻量复核。对照本工作树的 proposal、五份增量规范、design、tasks、代码与上述隔离记录。OpenSpec 的文档齐备状态仅表示规划文件完整。

| 维度 | 结论 |
| --- | --- |
| 完整性 | 清单勾选 28/29，7.1 未完成。已勾选项中 5.4、6.2、7.3 的完成依据不足，以下列为复开项。 |
| 正确性 | 16/16 项需求可定位到实现或模板，逐项对照 58 个场景的要求。覆盖包含部分实现，不能视为 58 项实测通过。仅有新增、修改，无删除或改名。 |
| 一致性 | Go 标准库入口、Python 维护工具复用、五件内层及六件外层、历史版本分流和双审批设计一致。候选菜单、恢复引导和子进程环境存在偏差。 |

### 分组核对

| 任务 | 实现与证据 | 边界 |
| --- | --- | --- |
| 1.1–1.4 | installer/main.go、setup_test.go、boundary_test.go 及上述独立启动记录 | 菜单、选择、只读和取消有依据。只读页面明确协议未核验。 |
| 2.1–2.3、6.1、6.3–6.5 | scripts/installer_release.py、release_control.py、audit_public_release.py、ci_handoff.py 和发行、回执夹具 | 核对同批、错件、失效和历史分流。installer/targets.json 为空，未启用任何真实六件版本。 |
| 3.1–3.3、4.1–4.4 | installer/kit.go、compat_test.go、setup_test.go 及独立目录模拟安装 | 映射材料、离线转交和安装有依据。子进程隔离见 W1。 |
| 5.1–5.5 | installer/maintenance.go、boundary_test.go 和 Python 维护测试 | 既有维护引擎覆盖备份、保护及恢复。路由和保留文件测试不能代替菜单续办或回滚。 |
| 6.2、7.3 | installer/sandbox.go、scripts/ci/application.ps1、tests/test_windows_installer.py:132 | 候选夹具在来宾启动前截停，独立 EXE 实测覆盖首次安装。见 C1。 |
| 7.1、7.2、7.4 | docs/windows-installer-member.md、scripts/check_manual.py:685、tests/test_windows_installer.py:174、资源登记 | 六主题及恢复分流已有模板。现行 MANUAL.md 仍服务 v0.1.5，保留该历史路径正确。 |

### CRITICAL · 归档前处理

1. **C1 · 6.2、7.3 的候选演练未走完整菜单写入路径。** 发行证据规范第 75–77 行和设计决策 6 要求复用同一流程。installer/main.go:158–191 将演练分流至 sandbox.go:28–87，后者仅接收 1、3，操作 1 在 package-verify 后返回。scripts/ci/application.ps1:67、89、146、183 随后直接调用 Python 安装、升级和回滚。即使这些命令成功，也无法发现菜单参数或续办接线错误。保留候选取件与目录限制，复用正式操作分派，增加一条本地夹具链从安装走到升级、中断、重进和回滚。复用既有 Python 测试，无需复制全矩阵。
2. **C2 · 5.4 缺少优先识别原操作。** 维护规范 standalone-maintenance-cli 第 81 行要求先显示适用操作。installer/main.go:138–144 只提示记录数量和包标志存在，maintenance.go:211–258 按目录列编号，未关联在途 ID 或阶段。Python package_transfer.py:427 仍会拒绝冲突，未见误写证据。复用现有原清单和状态提示，先列对应中断项与可用动作，保留显式确认。用同实例一条历史、一条中断及另一实例记录验证重进和重复选择。
3. **C3 · 7.1 仍未勾选。** 建议将候选六主题整册与校验器联测留在本地任务，真实地址单文件下载、SmartScreen 现场表现及正式摘要留在 Workflow follow-up。若维护者认可拆分，完成本地部分即可关闭此项。保持历史手册可用，不预填未来发布事实。

### WARNING · 建议随上述修复处理

- **W1 · 3.3**。installer/maintenance.go:375 的 uv python find 使用默认继承环境，区别于第 18、418 行的 safeEnv。与设计第 43 行不一致。该调用明确离线，未观察到凭据外送。复用已有环境过滤，用占位变量检查该子进程。
- **W2 · 5.1、5.5**。installer/maintenance.go:48–49、278–309、364 只按长度或非空判断回滚返回的原提交及备份号。底层已有校验，建议菜单将结果与本次清单 before 和 id 比对，再显示已恢复。补错提交、错备份号负例，并在 C1 链路中验证移走目标应用材料、自用 ZIP 和下载缓存后的恢复，区分保留入口可读与实际回滚成功。

### SUGGESTION · 验收范围

保留既有轻量分层。真实第四层 A、同批 Windows Sandbox 断网矩阵、B、草稿与公开审批、公开记录匿名复验及实际 Host 未执行，属于授权后的正式交付环节，单独暂缓不阻止代码归档，也不能据此推荐或发布。无需追加系统级审计。

### 本轮执行与结论

- 读取 status 与 instructions apply。使用已有工作区虚拟环境的 Python，优先导入本工作树 src、maintenance/src 和 scripts，执行 python -B -m pytest -p no:cacheprovider -q --basetemp=.cache/verifyExe tests/test_windows_installer.py tests/test_ci_package_gate.py，77 项通过，退出 0。复核 tests/test_windows_installer.py:132 的候选材料断言，不把夹具通过计作来宾菜单实测。
- 临时资源登记：本变更、v0.1.5 基线与模拟批次、Agent 使用工作树内 .cache/verifyExe 保存上述夹具。记录结果后核实并移除 41 个仅指向本轮目录的 pytest 链接及该目录，复扫不存在。复用环境和源码工作树保留。
- 本轮不重复下载已释放的 Go SDK 或重建安装包，Go、维护引擎与构建结果沿用上方实施记录。未运行远端 CI 或正式发布。
- **3 项阻断、2 项警告，暂不建议归档。** 复开清单记录于此，保留原任务勾选快照供对照。先解决本地接线与手册边界，再复核。
- OpenSpec 严格校验、git diff --check 和暂存区空差异检查均退出 0。另行检查未跟踪验证记录的行尾空白与本地链接。

## 2026-12-24 · 复核后修复与本地复验

本节更新上次复核结论。以下结论限于本地夹具，未执行正式第四层或公开发行。

| 复核项 | 修复与证据 |
| --- | --- |
| C1 · 6.2、7.3 | 演练中的 prepare 只负责准备。安装、升级、续办和回滚从冻结 EXE 进入共用选择、确认、维护调用及结果判断。固定来宾目录，不接受外部信任地址。合成前身、故障注入和数据核查仍由测试夹具负责。回执按目标要求记录 setup.exe，旧版沿用 python.exe。逐项替换入口及遗漏升级预检观测均被拒绝。 |
| C2 · 5.4 | 已核验的私有解释器读取原密封清单和进度，过滤实例、目标与损坏记录。包渠道按在途 ID 定位，其余按阶段优先显示中断项。Git 路线单独回滚。Windows 临时目录实测原加密记录，覆盖坏封印、其他目录、其他目标和有效项。菜单测试覆盖两种枚举顺序、重复续办及错操作。 |
| C3 · 7.1 | 按维护者决定拆分。用模拟版本 1.2.3 校验六主题模板，覆盖待确认和模拟摘要，拒绝错链接、版本、菜单、恢复映射、缺主题和额外脚本。当前公开手册仍对应 v0.1.5。真实单文件下载及同版切换条件保留在 Workflow follow-up。 |
| W1、W2 · 3.3、5.1、5.5 | uv 查找使用同一过滤环境及离线参数。占位凭据和工具变量未传给查找命令。Git 与完整包回滚结果按原清单提交及备份号核对，续办按目标提交和原备份号核对。错误提交、错误备份号负例通过。 |

### 执行记录

- 工作树私有 Go 1.27.5 按固定 SHA-256 核对。installer 中 go test -count=1 -v ./... 退出 0，14 个顶层用例通过，TestV015Payload 因本轮未提供历史原件跳过。go vet ./... 退出 0，gofmt -l 无输出。用 installer_release.build 生成模拟 1.2.3 单文件，版本与平台检查通过，windows/amd64、CGO_ENABLED=0。正常菜单可退出，宿主机演练调用按预期返回 1。
- TestMemberRoundTrip 的模拟公开记录与候选两条子用例均使用本地固定材料及测试进程替身。走真实 Go 菜单、私有工具准备、参数分派和回执判断，模拟安装和旧来源现场，升级中断后重新进入，移除自用包及外部凭据后续办、重复进入，再移除目标版本标记并回滚。维护引擎真实数据和故障保护另由 Python 组件测试覆盖。未将替身当作正式安装，也未在真实来宾执行脚本。
- 使用已有工作区虚拟环境，优先导入本工作树源码。python -B -m pytest -p no:cacheprovider 指定独立 basetemp，范围为 test_application_maintenance、test_windows_installer、test_application_routes、test_ci_package_gate、test_release_control、test_manual_gate。首轮 298 项通过，增加升级预检观测测试后最终 299 项通过（59.62 秒），退出 0。Pyright 首轮提示新增测试变量可能未赋值，显式初始化后复跑 0 错误、0 警告。Ruff 检查和 392 个文件格式检查通过，五份来宾及 CI PowerShell 脚本通过语法解析，scripts/check_manual.py MANUAL.md 退出 0。
- 处置结论为本地复开项和两项警告已处理。真实同批 EXE、官方渠道获取、无预装环境、断网与恢复矩阵、双审批、公开后实测仍需另行执行。未修改全局工具链或 Host 配置，未调用供应商。
- OpenSpec 严格校验及 git diff --check 退出 0，apply 进度 29/29。清理本工作树 .cache/setupFix、dist/setupFix 和 .ruff_cache 后复扫均不存在，无相关工作树进程。资源登记 JSON 可解析，暂存区为空。

## 2026-12-24 · 修复后归档前复核

复核对象为 introduce-standalone-windows-installer。本节取代上次“暂不建议归档”的结论，保留前次问题及处置过程。

| 维度 | 结论 |
| --- | --- |
| 完整性 | 仓库内 spec-driven 变更，proposal、五份增量规范、design、tasks 均可读。29/29 项已勾选，正式交付另列于 Workflow follow-up。 |
| 正确性 | 16/16 项需求可定位实现或模板。沿用上轮对 58 个场景的分组映射，重点复查下表。场景数是规范条目数，未计作实机通过数。无删除或重命名要求。 |
| 一致性 | 继续由 Go 负责交互及分派、Python 负责维护状态与写入。保留历史五件与按版本启用的六件路径、同批回执和双审批。未新增审批或常规系统审计。 |

| 原问题 | 本轮核对结果 |
| --- | --- |
| C2 · 5.4 | installer/operations.go:18–87 读取密封记录及原进度，按实例、目标和在途编号筛选，区分续办与回滚。installer/maintenance.go:304–366 仍需选择和确认。tests/test_application_maintenance.py:1282 复验坏封印、异实例与错目标，installer/roundtrip_test.go:23 覆盖枚举次序及 Git 仅回滚。 |
| C1 · 6.2 | scripts/ci/application.ps1:29–43 将四个写入步骤交给冻结 EXE。installer/sandbox.go:31–91 复用目录确认与 executeWith，installer/maintenance.go:195–260 共用正式分派。scripts/ci_package_gate.py:149、204 对声明 EXE 的版本拒绝直接 Python 写入回执。保留原夹具做前身准备、故障注入和数据检查。 |
| C1 · 7.3 | installer/roundtrip_test.go:163 起分别走模拟公开、候选两条路径，核对安装、模拟旧版、升级中断、重进续办、重复进入及移除目标标记后的回滚。结合 Python 原维护引擎恢复测试及先前构建记录，满足本地分层验收。进程替身没有证明正式发行物在真实来宾可用。 |
| W1、W2 | installer/maintenance.go:422–444 的 uv 查找使用过滤环境和离线参数。第 52–78、433 行按清单检查备份 ID 和相应提交。installer/roundtrip_test.go:14–52 覆盖凭据占位、错提交和错备份，两项警告关闭。 |
| C3 · 7.1 | design.md 第 90 行、tasks.md 第 50 行与发布后待办一致。scripts/check_manual.py:685 和 tests/test_windows_installer.py:186 校验六主题、单入口、菜单、回滚和待确认状态。当前 targets.json 为空，v0.1.5 手册不预告已有 EXE。真实单文件下载在公开后验证。 |

本轮使用工作区既有 Python 和本工作树源码，执行 python -B -m pytest -p no:cacheprovider --basetemp=.cache/preArchiveSetup -q tests/test_windows_installer.py tests/test_ci_package_gate.py tests/test_application_maintenance.py::test_installer_reads_only_sealed_matching_progress tests/test_application_maintenance.py::test_package_recovery，96 项通过（8.49 秒），退出 0。现行手册校验、OpenSpec 严格校验、git diff --check 与暂存区空差异检查均退出 0。本轮复用上节 Go、构建和类型检查记录，未重新下载 SDK 或重跑历史发行原件用例。Agent 使用的本轮夹具目录 .cache/preArchiveSetup 及 60 个目录内 pytest 链接已清理，复扫不存在。

**归档判断：0 项阻断，0 项未解决警告，可以归档。** 真实第四层 A、同批 Windows Sandbox 实际断网验收、B 接续、两次审批、正式发布和公开后单 EXE 复验均待执行。上述事项按授权在正式交付阶段完成，不能用本次结果替代。本次未同步主规范或执行归档。

## 2026-12-24 · 本地归档

已将 [spec-driven 变更](../openspec/changes/archive/2026-12-24-introduce-standalone-windows-installer/proposal.md) 归档。四类规划产物齐全，29/29 项本地任务完成。归档前变更严格校验通过，逐条核对 16 项要求及其 58 个场景，原有标题、用途及未涉及条款保留。归档后 .openspec.yaml 摘要不变，活动列表已移除该变更，OpenSpec 严格校验 18 项主规范全部通过。

| 主规范 | 新增 | 修改 |
| --- | ---: | ---: |
| [发行证据](../openspec/specs/ci-release-evidence/spec.md) | 1 | 5 |
| [完整应用交付](../openspec/specs/complete-application-distribution/spec.md) | 0 | 1 |
| [手册编写](../openspec/specs/manual-writing/spec.md) | 1 | 3 |
| [独立维护工具](../openspec/specs/standalone-maintenance-cli/spec.md) | 1 | 2 |
| [Windows 维护入口](../openspec/specs/windows-maintenance-launcher/spec.md) | 2 | 0 |

**待验证**：真实第四层 A、同批 Windows Sandbox 断网实测及 B 接续，草稿与公开分别审批后的正式发布，公开后从固定地址只下载一个 EXE 并复验组装、安装和维护。当前仍沿用 v0.1.5 手册，未启用新发行目标。本次仅同步主规范、归档和更新记录，未新增运行或发行证据。

## 2026-12-24 归档后补充验证（PR #105）

- [x] 修正手册回填测试的隔离仓库。第三层运行 51493166743 首次执行 453 项通过、1 项失败。临时仓库遗漏 ci_check.branch_check 导入的 installer_release，导致范围停留在 unselected。仅补复制这一模块，未改动门禁或断言。
- 本地独立运行 tests/test_ci_flow.py，修复前复现同一失败，修复后 1 项通过，覆盖错误手册被拒及有效回填依次通过 dev、main 文档检查。Ruff 检查及 393 个文件的格式检查通过。
- 本次安装器变更由 Agent 使用的测试仓库 .cache/pr105before、.cache/pr105after 已在复验后移除并复扫。第四层、正式发布和公开后单 EXE 下载仍待验证。
