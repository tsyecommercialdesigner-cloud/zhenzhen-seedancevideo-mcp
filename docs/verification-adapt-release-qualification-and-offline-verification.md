# 统一 quality 与 Schema 5 隔离验证

2026-12-18，Windows x64，Python 3.12.14。对应 OpenSpec `adapt-release-qualification-and-offline-verification` 第 1–8 组。只验证本地工作区，仓库版本仍为 0.1.2。未触发 Actions、修改远端设置、创建正式标签、提交或推送。未接入真实供应商或真实 Host。

## 1–2　第三层记录和发布资格

- 检查两个 PR 入口共用 quality、分层和单手册裁剪、选择与实际执行计数、候选 JSON 写入失败及上传必需性。受信脚本核对平台 PR、运行、尝试、应用和步骤，解开附件核对归档与原文摘要，复算树、双亲、定义与输入。
- 模拟普通 PR 临时与最终提交不同但双亲和树一致、单 PR 队列可唯一还原时放行。混批、源或基线变化、树变化、外仓、较新运行、合入后尝试和缺件均拒绝。队列仅验证解析边界，本次不新增队列触发。#61 的 50240308211 用缺附件夹具复现，不补造历史证据。
- 发布端平台查询及写入均由夹具替代。未重新查询实际仓库、审批人或保护。工作流文本与模拟通过不证明远端配置有效。

## 3–4　证明和成员网络

- Schema 5 冻结证明只含验收当时可知的事实，单独验证公开核验块。测试覆盖历史行、重复键和类型错误、跨批次、错包、摘要不符、模拟状态、非正式发行、缺批准与引导变化。测试用 Schema 4 旧核验器仅置于 tests/fixtures。
- 子进程正控分别向假传输发起 REST 和 GraphQL，分别捕获一次。真实回环代理拒绝指向 API 主机的 CONNECT。覆盖哨兵登录变量、超时、403、429、错误重定向、缺件与清单篡改。正控与成功路径分开统计。
- 六条成功路径以独立目录运行。Python HTTPS 请求由夹具记录，Git 官方引用映射到本地镜像。子进程审计钩子拒绝外部直连，代理仅转发必要的 PyPI 隧道，离线阶段拒绝出站，缺少代理活动、在线或离线子进程记录时失败。最初的代理未继承上游，停止三个重复慢样本，修订后使用独立目录完成。首次调整测试时旧夹具未拦截新增的 Git 引用查询，不能排除尝试只读 ls-remote，该轮不作零调用证据。
- 计数限定为受控传输、子进程钩子与代理可见范围。未做 Windows 内核级全机抓包，不能据此证明任意第三方原生程序绕过代理时的行为。构建、安装和升级准备访问了依赖源。成员端 GitHub API 零调用不表示升级全程断网。

## 5–6　Windows 实包往返

仅在无远端的临时 Git 副本构造 v9.9.8 测试目标 `91dbd45f7cdb4bce8ecbad43d6845120e9daf28c`。用实际历史 Git 对象和独立维护 ZIP，模拟平台数据与固定下载，未把模拟块写入正式发行物。维护 ZIP SHA-256 为 `3ae4fdc994ca6df193ba73ac83a8438f5e84decaaf6a9da2eb1a40c4de4845d8`。临时版本和摘要不可用于成员升级。

| 原版本 | uv 0.12.9 直升并回滚 | 隔离 uv 0.12.8 切换中断并恢复，再直升并回滚 | 每行两轮固定附件请求 | REST / GraphQL / 离线出站 |
| --- | --- | --- | --- | --- |
| v0.1.0 | 通过 | 通过 | 7 + 11 | 0 / 0 / 0 |
| v0.1.1 | 通过 | 通过 | 7 + 11 | 0 / 0 / 0 |
| v0.1.2 | 通过 | 通过 | 7 + 11 | 0 / 0 / 0 |

- 0.12.8 从矩阵固定地址取得并核对摘要，只展开到本任务目录。各轮使用已有 Python，未改全局环境。维护包从隔离目录以 uvx 离线加载。未演练在无任何 Python 的新机器上安装运行时。
- 每行核对实际原 SHA、锁定依赖、入口和 local 协议，复算 .env、初始化标记、SQLite、凭据绑定、素材、历史和当前产物指纹。新增产物拒绝覆盖。换空缓存，删除入口和依赖文件并改变另一依赖，再用本次清单恢复。重复操作返回 ALREADY_RESTORED。中断样本由 Git 夹具在目标切换完成后返回失败。另测恢复中断、权限不明及超时后同清单接续。
- 一次 v0.1.2 回滚第 6 步子进程失败，已切回原提交。只读核对仅安装 21 包，缺少 10 包，重新执行停于 ENVIRONMENT_UNVERIFIED。确认损坏后人工移开该隔离实例的残缺 .venv，保留备份和清单，断网同清单十步成功。另一新实例完整通过。原始子进程失败原因未确定，保留偶发风险，不把人工恢复计作自动通过。
- 并行准备夹具时出现共享临时矩阵读取为空及临时锁文件截断。将副本从已冻结的测试 Git 对象恢复，执行阶段改为只读共享输入，按实例隔离输出。未修改项目版本文件。

## 7–8　冻结、审批与验收

- 调用构建与候选校验函数。三包清单与证明共五件。源码包和 wheel 各自安装到新环境，31 包一致，协议 2025-11-25，各发现 26 个工具。首次独立复验 wheel 探针出现 ExceptionGroup，原冻结字节在新环境双包复验通过，保留探针偶发风险。
- 使用 verify_results 复算同批六行、来源顺序、目标与工具摘要，复核双包报告摘要和目录五件。平台夹具串联资格、冻结、只读汇总、两次独立审批、草稿与公开下载复算、完成后审计。拒绝缺安装报告、跨批、改摘要、缺批准、部分上传、资产变化和未结束运行。平台状态为模拟，真实包往返单独实测，未在远端执行第四层。
- 本地相关测试使用 `uv run --frozen pytest -p no:cacheprovider --basetemp=<本轮独立目录> -q --tb=short`，选取 tests 下 test_ci、test_release、test_manual、test_quality、test_standalone 前缀模块。初次 503 通过、2 失败，历史夹具补齐摘要函数和常量导出后两项复跑通过。扩充后单次 513 项通过，退出 0。再增加候选落盘及子进程网络正控后对 test_quality_schema5.py、test_release_control.py、test_ci_gates.py 复跑 208 项通过，退出 0。两次集合有重叠，不累计，也不代表全仓发布回归。
- 全仓 `uv run --frozen ruff check .`、`uv run --frozen ruff format --check .`、`uv run --frozen pyright`、`uv run --frozen python scripts/check_manual.py MANUAL.md` 均退出 0。三份 PowerShell 入口语法通过。OpenSpec 严格校验、差异空白检查通过。
- 后续需独立授权正常 PR、实际候选附件与受保护 main、第四层完整回归、两次审批、正式五件及公开引导核对。核验块经独立可信渠道分发后再回填手册。未同步主规范，未归档。

## 8.3　资源复扫

本轮开始时专用目录不存在，使用 [资源清单](test-resource-register.json) 登记的 `.cache/aq5`。先核实专用进程退出，解除目录内测试符号链接，再删除隔离 Git 副本、双包和维护包、专用 uv、应用环境、依赖缓存、测试库、失败探针目录、移出的残缺环境及日志。删除退出 0，复扫目录不存在，git worktree list 仅原工作区。代理与临时环境变量限测试进程，无需恢复持久配置。未改用户全局工具或 Host 配置。

## 2026-12-18　归档前复核

复核对象为本地未提交工作树，依据 proposal、两份增量规范、design 和 tasks。下列复核结论取代前文对应的完成判断。未改实现。

| 维度 | 结果 |
| --- | --- |
| 完整性 | 复核前 37/37，重新打开 2.2、4.5、6.1、6.2、7.4 后 32/37。新增 3、修改 5，无删除或改名，共 36 个场景。 |
| 正确性 | 8/8 项有实现位置。第三层候选记录、Schema 5 与公开事实、按来源直升、匿名完整性核验有本地正反例或前轮往返证据。另 4 项涉及以下缺口。未逐场景重演全部 36 项。 |
| 一致性 | 分层、维护包共享标准库校验器、只读汇总及两个独立写作业符合设计结构，资格关联、进程观测、恢复分流和验收报告校验存在偏差。 |

### 必须在归档前处理的五项

1. **2.2 平台归属**。在 test_quality_join 的 ok 夹具分别清空运行 PR 关联、仅把关联 PR 的基线仓库改为另一仓库、仅把 check-run 的 head_sha 改为其他提交，quality_gate.verify 三次均接受。scripts/quality_gate.py:135–183 允许空关联并仅比对部分字段。补验关联双方仓库身份、分支和检查提交，空关联必须有独立可验证的唯一归属，否则拒绝。保留临时与最终 SHA 不同的有效样本。
2. **4.5 出站证据**。scripts/ci_candidate.py:165–172 的 Python 钩子记录启动阶段，scripts/ci_network.py:86–88 只要求两个阶段标签、依赖连接及无阻断。用回环代理、socketpair 假上游和仅有 online、offline 两行的 children 文件，未启动任何被测子进程，仅一次模拟依赖 CONNECT 即通过 observe。未证明发生过 API 请求，但前轮零计数只能覆盖已观测通道。应把审计关联至本轮各子进程，覆盖原生 Git、uv 与隔离解释器，补漏观测和绕过代理的拒绝测试，再确认在线 REST、GraphQL 与恢复期全部出站尝试均为零。
3. **6.1 旧清单提示**。只读比对 v0.1.2 与当前 maintenance.py，二者均写 format=2。用维护包夹具替代已验封记录读取和阶段读取，传入同实例、旧目标 v0.1.2、Schema 4、verified，cli.py:64 的 _record_info 仍建议显式回滚。maintenance.py:240–260 也只用 format 分流，随后目标不匹配。按已认证的目标、证明和工具版本区分旧工具，doctor 与 rollback 均给原工具指引，保持不写入。
4. **6.2 残缺环境接续**。前轮 v0.1.2 第 6 步失败原因未定。已确认仅 21/31 包，原清单直到人工移开残缺环境后才恢复。maintenance.py:125–169 先执行 uv 核验，两个入口仍在、sync --check 非零的隔离反例返回 UNVERIFIED。单独非零本应停止，不能由此认定损坏。需补独立的确定缺包证据与原清单离线重建测试，超时和权限异常继续保留现场。新实例成功不能证明该中断现场已自动接续。
5. **7.4 汇总证据**。在 test_batch 正例仅两条步骤的报告中将 workflow 改为 other、event 改为 push、source 和工具版本改错，scripts/ci_acceptance.py:64–99 仍返回验收摘要。release_control.py:216–234 已查平台外层作业步骤，但不能证明 ci_release.py:267–321 的内部静态检查与审计完整。补验应有步骤唯一性、执行结果、事件、目标、工具及双包版本和锁，拒绝漏项及错配。该反例只验证本地汇总接受条件，未取得真实草稿权限。

### 正向证据与一项警告

- scripts/quality_candidate.py 与 quality_gate.py 检查分组、双亲、树和输入。release_control.py:68–97 限制受保护 main、手动首次尝试，:184–252、:457 起复核分阶段批准、同批与冻结材料。release.yml 分设 release-draft、release-publish。双审批未发现合并为一次的路径，但上游资格和汇总缺口影响可发布结论。
- maintenance/src/seedance_maintenance/bootstrap.py:148–338 区分冻结证明与独立公开核验块，三包、校验清单和证明共五件。audit_public_release.py 在完成后查验。三来源直升及离线往返沿用前轮隔离证据，成员校验逻辑与发布端平台审计分开。实际公开信任材料尚未核验。
- **警告**。此前 wheel 协议探针一次 ExceptionGroup，原冻结字节在新环境双包复验均发现 26 工具。没有证据表明包内容损坏。单独不阻断归档，保留偶发风险，正式验收失败仍须停机并留脱敏原因，不自动放行。

### 本轮命令与范围

设置 UV_OFFLINE=1、PYTHONDONTWRITEBYTECODE=1，以下命令均退出 0。临时反例通过内存替换运行，未写入测试套件。

~~~powershell
uv run --frozen pytest -p no:cacheprovider --basetemp=.cache/aq5verify/tests -q tests/test_quality_schema5.py tests/test_release_control.py tests/test_ci_gates.py --tb=short
uv run --frozen pytest -p no:cacheprovider --basetemp=.cache/aq5verify/recovery -q tests/test_standalone_maintenance.py -k 'resume_unknown_environment or environment_evidence or record_checker or doctor_mixed or recovery_boundaries' --tb=short
~~~

分别 208 和 41 项通过，第二组另有 114 项未选。此次为定向复核，未重跑全仓、构建及六轮冻结包安装往返。未授权真实 PR、远端门禁、第四层、审批、公开下载或正式升级。五项阻断、一项警告，暂不建议归档。未同步主规范、归档或执行 Git 写操作。

OpenSpec 严格校验退出 0。资源清单已登记并关闭 .cache/aq5verify，回环代理随测试退出，解除 pytest 链接后删除专用目录并复扫确认不存在，仅原工作区保留。

## 2026-12-18　复核后五项修复与隔离复验

本节更新上轮五项阻断的本地实施状态。OpenSpec apply 进度从 32/37 恢复到 37/37。保留前文原始失败、复现条件和协议探针偶发 ExceptionGroup 警告。原冻结字节的历史复验成功不代表偶发原因已消除。

| 任务 | 本地改动与证据 |
| --- | --- |
| 2.2 | quality_gate 要求唯一关联，校验两侧仓库 ID、给出的名称、引用、提交，以及 check-run、作业和运行的 SHA。空关联、关联仓库或引用冲突、检查提交矛盾都拒绝。19 项关联用例通过。若实际平台不提供必要关联则停止，不用标题补证。 |
| 7.4 | release_control 要求回归报告上传步骤成功。ci_acceptance 对照控制端九项步骤序列核对执行状态和完整计数，验证工作流、事件、来源、目标、Python、uv、双包版本、构建器及目标提交两份锁。生产和核验端均将 CRLF 归一后求 SHA-256。仅发布端读取锁，成员工具不调用平台 API。错源、缺步、重复、布尔退出码及版本、锁错配均拒绝。 |
| 6.1 | doctor 与 rollback 共用 recovery.current_manifest，联合判断清单格式、证明 Schema、维护版本和目标。旧版 format 2 / Schema 4 只提示原工具。混合记录枚举顺序与只读哨兵验证通过。 |
| 6.2 | 原版离线演练的发行包目录清单随操作记录验封。原提交核对后能独立发现缺包，命令非零本身仍不足以判定损坏。集成夹具模拟第 6 步中断、仅剩 21/31、读取权限异常不覆盖、解除后同清单离线重建，核对原 SHA、备份 ID、业务指纹及成功标记。 |
| 4.5 | 候选验收把各阶段实际启动 PID 与 Windows 进程及 Winsock AFD 事件、回环代理、固定三文件请求交叉核对。原生 Git、uv、uvx 和 Python 后代缺失、跟踪丢失或未完整退出、非回环直连、离线访问代理、仅有阶段标签均不能通过。合成进程树、IPv4/IPv6、PowerShell 事件投影、采集失败与清理、回环代理、独立子进程 REST 和 GraphQL 正控已测。 |

### 真实依赖的本地补验

从本地 v0.1.2 标签 fdcedaf 在专用目录创建无硬链接 Git 副本，uv 0.12.9、Python 3.12.14。使用 uv sync --offline --locked --no-dev --no-python-downloads --link-mode copy 得到 31 包。仅在该副本以 uv pip uninstall --offline --python 指定隔离解释器移除依赖。首轮一项不在安装集，剩 22 包，第二轮准确移除 10 项剩 21 包。两轮均保留入口，实际调用 original_environment 得到 DAMAGED，隔离旧环境、install_env 离线重建，dependencies 及 31 项清单一致性检查通过。仅在进程内替代本地克隆的 origin 判断，未修改远端。此补验使用已有 uv 缓存，并未重新跑正式冻结包空缓存全链路。原始偶发同步错误的根因仍未知。

### 命令与边界

- 设置 UV_OFFLINE=1、PYTHONDONTWRITEBYTECODE=1。执行 uv run --frozen pytest -p no:cacheprovider --basetemp=.cache/aq5fix/all -q --tb=short，传入 tests 下 test_ci、test_quality、test_manual、test_release、test_standalone 前缀文件，534 项通过，239.71 秒，退出 0。后补 PowerShell 事件投影与三项跟踪收尾测试后，使用独立 final 目录复跑 test_quality_schema5.py、test_release_control.py、test_ci_gates.py，227 项通过，退出 0。两组重叠，不累计。
- 首轮 Ruff 和 Pyright 提示导入、行长及测试类型问题，调整后 uv run --frozen ruff check .、ruff format --check .、pyright、python scripts/check_manual.py MANUAL.md 均退出 0，313 个文件格式通过，Pyright 0 错误 0 警告。OpenSpec 严格校验通过。
- 本机只读核查 Windows 提供程序字段，未启动系统级 ETW。实际托管运行器的采集权限、事件覆盖、六轮冻结包往返及真实零调用结论仍待第四层验证，缺证须阻断。未运行全仓发布回归，未改远端、触发远端 CI、调用供应商、发布、归档或同步主规范。未暂存、提交或推送。

资源复扫确认 .cache/aq5fix 已删除，包含测试库、副本、重建和隔离的依赖环境、缓存及夹具。专用进程无遗留，回环服务已退出，仅原工作区保留。共享 uv 缓存供其他项目使用，未清空。

## 2026-12-18　五项修复后的归档复核

本次使用 openspec-verify-change 对照当前 proposal、两份增量规范、设计、任务与本地实现。以下结论更新上一节的完成状态，不改动历史验收结果。

| 维度 | 复核结论 |
| --- | --- |
| 完整性 | 两份增量规范共新增 3、修改 5 项需求，36 个场景，无删除或改名。复核前 37/37，重新打开 4.5 后为 36/37。 |
| 正确性 | 8/8 项可定位实现。候选记录、正式资格、同批汇总及双审批、Schema 5、匿名完整性、来源直升和显式恢复有对应测试或既有隔离证据。成员零调用的多次恢复观测存在反例。未逐一实跑全部场景。 |
| 一致性 | 发布控制和成员验证职责分离，原工具提示与恢复三态符合设计。原生审计按命令名合并多次启动，与设计中缺失观测须阻断的要求冲突。 |

### 复核通过的四项

- **2.2**　scripts/quality_gate.py 第 140–182 行要求唯一平台关联、双侧仓库身份、引用、源与基线，交叉核对检查、作业及运行的提交。test_quality_join 覆盖此前空关联、仓库冲突及检查 SHA 错配，缺证停止。
- **6.1**　maintenance/src/seedance_maintenance 下 recovery.py 第 28 行、cli.py 第 64 行和 maintenance.py 第 248 行共用格式、证明、工具版本与目标判断。旧 format 2 / Schema 4 记录给出原工具指引，混排只读与显式回滚拒绝测试通过。
- **6.2**　recovery.py 第 168–200 行保存原版演练清单，maintenance.py 第 157–176 行联合磁盘与依赖检查。部分依赖缺失、权限不明停机及同清单恢复测试通过。沿用上一节 v0.1.2 实际 21 包恢复到 31 包的独立证据。第 6 步最初失败原因仍未确定，未发现需要再次打开恢复任务的证据。
- **7.4**　scripts/ci_acceptance.py 第 64–160 行复核完整步骤、双包目标锁及元数据、五组计数和六行往返。scripts/release_control.py 核查平台上传步骤及双包安装摘要。test_batch 和 test_same_batch_public_audit 等合成用例通过，未将此结论延伸到上游网络采集证据。

### 归档阻断 4.5　多次回滚之间可互相补足观测

scripts/ci_candidate.py 第 299、515、533、545、551 行在同一案例内登记多次 rollback，包括正常恢复、预期拒绝及重复调用。scripts/ci_native_audit.py 第 33–59 行按启动顺序匹配根 PID，随后仅按角色合并后代映像。tests/test_quality_schema5.py 第 494 行现有正反例每种角色仅启动一次。

本地直接调用 verify_tree，合成 setup、bootstrap、doctor、upgrade、连续三次 rollback。每次根进程均有独立 PID 和完整起止，setup 有回环代理事件。未实际连接网络或开启系统跟踪。

| 变体 | 实际结果 |
| --- | --- |
| 全部子树完整 | 通过 |
| 三次回滚全部缺少子进程 | 拒绝 Missing native child |
| 中间回滚的已关联 uv 子进程包含非回环连接 | 拒绝 Native direct egress |
| 只移除中间回滚的全部子进程事件，保留前后回滚 | **误通过** |
| 上一变体再加入缺失启动关联的子 PID 连接和结束事件 | **仍通过** |

本反例证明观测完整性判断可能误放行，不能推断成员工具实际调用过 GitHub API。修复时应按每次启动序号、根 PID 与生命周期独立归集。区分预期拒绝、实际恢复与重复核对各自必要的进程证据，禁止同名操作相互补证。增加同角色多次启动、缺中间子树和 PID 复用测试。不能将无关联的系统背景连接直接归责于成员进程。

### 验证与判定

设置 UV_OFFLINE=1、PYTHONDONTWRITEBYTECODE=1，执行以下命令，264 项通过、120 项未选，退出 0。额外五组反例为内存演练，不计入 pytest 数量。OpenSpec 严格校验退出 0。

~~~powershell
uv run --frozen pytest -p no:cacheprovider --basetemp=.cache/aq5review/tests -q --tb=short tests/test_quality_schema5.py tests/test_release_control.py tests/test_ci_gates.py tests/test_standalone_maintenance.py -k "not test_standalone_maintenance or recovery_boundaries or doctor_mixed or partial_distribution or environment_evidence or record_checker"
~~~

**1 项阻断、2 项警告，暂不建议归档。** wheel 协议探针历史 ExceptionGroup 保留为警告，相同冻结字节复验通过，正式验收遇失败仍停止。Windows 托管运行器 ETW 权限、事件字段、丢失统计和真实覆盖为另一项待验证风险。按设计属于后续授权验收，本身不构成本地归档前置条件。此次阻断来自独立复现的本地逻辑问题。未重跑全仓、构建与完整往返，未执行远端 CI、真实审批或发布。未改实现、同步主规范或归档。

已清理 .cache/aq5review 的测试链接及隔离目录，复扫目录不存在，仅原工作区保留，资源清单已关闭。

## 2026-12-18　4.5 多次启动的独立审计

上轮多次回滚互相补证的本地反例已修复。OpenSpec apply 从 36/37 恢复到 37/37。本节仅更新 4.5 的本地判定。

- scripts/ci_native_audit.py 的 verify_tree 将每次真实启动按顺序绑定父进程、根 PID、预期映像和独立证据集合。只在有效生命周期内传递归属。根退出后，仍在运行的后代保留旧轮次。允许回收后的 PID 复用，拒绝重叠、遗失退出和错属。后台无关连接不计入成员操作。
- doctor、upgrade、rollback 的每次调用都要看到各自的 Python、Git 和 uv 子进程。包括拒绝和重复核对路径，依据是 CLI 预检会独立检查工具与 Git HEAD，无需为拒绝路径执行安装。离线子树即使延迟到下一次升级才访问代理，也会阻断。
- scripts/ci_candidate.py 和 scripts/ci_network.py 按启动序号分开测试适配器的请求与子进程日志。引导需完整三件下载记录，每次升级独立提供证明和校验清单请求。回滚不得产生下载，缺失记录、错误阶段、直连和无归属日志均拒绝。
- tests/test_quality_schema5.py 新增 14 个多轮原生事件用例、9 个分轮日志用例和 1 个实际 Python 子进程继承用例。修复前首轮 14 项有 7 项误放行，含中间回滚子树全部缺失、部分缺失、孤立连接、一次升级缺证、根映像错误、父进程错误和 doctor 缺证。修复后均按预期拒绝。最终还覆盖互补子树、相同 PID 跨轮复用、延迟退出、离线代理访问和无关背景事件。

### 隔离验证

设置 UV_OFFLINE=1、PYTHONDONTWRITEBYTECODE=1，使用 .cache/aq5pid 下不同的 basetemp 和 Ruff 缓存。按以下方式复跑最终相关模块。

~~~powershell
$files = (Get-ChildItem tests -File | Where-Object Name -Match '^test_(ci|quality|release).*\.py$').FullName
uv run --frozen pytest -p no:cacheprovider --basetemp=.cache/aq5pid/final -q --tb=short @files
~~~

最终 385 项通过，60.38 秒，退出 0。中间定向 251 项与其重叠，不累计。整理导入和长行后，全仓 Ruff 检查、格式检查（313 个文件）、Pyright（0 错误、0 警告）、手册检查和 OpenSpec 严格校验均退出 0。

保留协议探针偶发 ExceptionGroup 记录。仅以合成 ETW 事件、实际 Python 子进程和本机回环代理验证，未开启系统跟踪。托管 Windows 运行器的事件覆盖、丢失计数和实际冻结包往返出站结果待另行授权。未执行全仓发布回归、真实供应商调用、远端 CI、归档或发布，未改远端配置、同步主规范、提交或推送。

专用进程已退出。解除 pytest 链接后清理 .cache/aq5pid，复扫目录不存在，仅原工作区保留，资源清单已关闭。

## 2026-12-18　4.5 修复后的独立归档复核

本次 openspec-verify-change 对照本地工作树和 spec-driven 的 proposal、两份增量规范、design、tasks。上轮多次回滚相互补证的阻断解除。**本地范围无阻断，保留两项警告，可进入归档流程。** 本记录不授予正式发布资格。

| 维度 | 复核结果 |
| --- | --- |
| 完整性 | OpenSpec 跟踪文件可读，37/37 项完成。新增 3、修改 5 项需求，无删除或重命名。 |
| 正确性 | 8/8 项有实现映射，按 36 个场景核对代码、现有测试及前轮隔离记录。重点复跑 4.5 和相关门禁、恢复测试。场景映射不等于 36 次真实运行。 |
| 一致性 | 按案例内启动顺序和 PID 生命周期分别归集，符合设计。仅候选验收使用追踪和夹具，保持成员端与发布控制端分离。异常拒绝沿用既有 require 和受控上下文清理方式。 |

### 实现及场景证据

- **第三层候选记录、合入资格**。scripts/quality_gate.py 第 31–220 行及 test_capture_actual_candidate、test_quality_join 等覆盖分组、来源、关联、候选双亲、基线、树与输入，缺证不补造。
- **Schema 5 和第四层**。bootstrap.py 第 148–338 行、scripts/ci_acceptance.py 第 85 行起、release_control.py 第 184–318 行及 audit_public_release.py 第 15 行起。test_batch、test_completed_audit、test_same_batch_public_audit 核对同批报告、审批及公开材料。实际平台操作另行授权。
- **直升、匿名完整性和离线恢复**。maintenance_release.py 第 136–258 行、maintenance.py 第 157–176、248–355 行和 recovery.py 的清单与演练逻辑。对照历史版本矩阵、匿名传输、切换漂移、旧记录、三态和中断接续测试。沿用前轮三个来源的隔离往返及 v0.1.2 依赖实测记录。
- **成员端零调用**。scripts/ci_candidate.py 第 273–321 行、ci_native_audit.py 第 34–80 行和 ci_network.py 的 verify_children。每个启动有独立索引，活跃 PID 仅指向所属轮次。跨轮存活的后代保留原归属，退出后数值可复用。每次 CLI 调用须具备各自的 Python、Git、uv 后代证据。预期拒绝也要通过公共预检。分轮请求与子进程日志分别核验。tests/test_quality_schema5.py 第 669、758、814 行起覆盖多轮、日志隔离和子进程继承。

### 独立重放与测试结果

1. 直接向 verify_tree 输入安装、引导、诊断、升级、回滚、升级、回滚、回滚序列。每轮回滚分别枚举三类必要子进程的 8 种有无组合，再分别选择根 PID 不同或退出后复用、缺失子进程时附带或不附带孤立套接字事件。共 8³ × 2 × 2 = 2,048 组。4 组完整正例通过，2,044 组缺证全部拒绝。包含中间回滚无子树、只缺一种映像、各轮合并才齐全。孤立事件仅用合成数据，不把系统背景流量归责给工具。
2. 同一序列创建 6 份子进程日志及 3 份请求日志。完整集合通过，逐个置空均拒绝（9/9），恢复全部内容后通过。未将上述内存及文件反例计入 pytest 数量。
3. 设置 UV_OFFLINE=1、PYTHONDONTWRITEBYTECODE=1，运行下列命令。288 项通过，120 项未选，21.68 秒，退出 0。OpenSpec 严格校验退出 0。

~~~powershell
uv run --frozen pytest -p no:cacheprovider --basetemp=.cache/aq5pidreview/tests -q --tb=short tests/test_quality_schema5.py tests/test_release_control.py tests/test_ci_gates.py tests/test_standalone_maintenance.py -k "not test_standalone_maintenance or recovery_boundaries or doctor_mixed or partial_distribution or environment_evidence or record_checker"
~~~

### 保留警告及验收边界

- **协议探针**。历史 wheel 探针偶发 ExceptionGroup 尚无明确根因。相同冻结字节在新环境复验成功，当前无可复现的包损坏证据，不单独阻断本地归档。第四层若再失败须停止该批次并保留脱敏诊断。
- **Windows ETW**。本轮验证事件消费逻辑，未在开发机启动系统跟踪。托管运行器采集权限、字段兼容性、事件丢失统计及实际进程树覆盖仍待验证。按设计和 tasks 的 Workflow follow-up 归入后续第四层，不单独阻断本地归档。实际缺证或丢失须阻断发布，不能凭合成计数宣称真实零调用。

本次未重跑全仓、构建或六轮冻结包往返，未进行真实 PR、远端 CI、正式审批、公开发行或真实 Host 验收。未改实现或任务勾选，未同步主规范或归档。

已解除测试符号链接并删除 .cache/aq5pidreview（含重放日志），复扫确认目录不存在、仅原工作区保留。资源清单已关闭。

## 2026-12-18 主规范同步与归档

[归档任务清单](../openspec/changes/archive/2026-12-18-adapt-release-qualification-and-offline-verification/tasks.md) 共 37/37 项完成，spec-driven 四类产物齐全。归档前变更严格校验通过。

- [发布证据](../openspec/specs/ci-release-evidence/spec.md) 新增 2 项、修改 2 项，覆盖 12 个增量场景。
- [独立维护工具](../openspec/specs/standalone-maintenance-cli/spec.md) 新增 1 项、修改 3 项，覆盖 24 个增量场景。
- 同步前后核对原有场景，无删除或重命名。同步后及归档后逐项比对，8 项需求与增量正文一致，其他需求及原有目的说明保持不变。`openspec validate --specs --strict` 16/16 通过。含 .openspec.yaml 的 6 个文件移动前后相对路径和 SHA-256 均一致，活动列表中已无此变更。

本轮仅核对文档与归档，未复跑业务测试。保留历史 wheel 协议探针偶发 ExceptionGroup，原冻结包复验通过，根因未明。真实 Windows 托管运行器 ETW 出站审计仍待第四层验证，须核实采集权限、事件字段、丢失统计及逐次启动的进程树覆盖。合成事件无法证明实际零调用。两项均不阻断本地归档，正式验收出现探针失败、审计缺证或丢失事件时必须停止发布。未修改远端设置、触发远端 CI 或发布。

## 2026-12-18 v0.1.3 晋级复验

从最新 dev 组装候选。首轮 539 通过、2 项 Schema 4 历史测试混用新版元数据，固定来源后相关 251 项通过。#62 第二层 785 通过。#63 首轮第三层 410 通过、2 项旧维护入口夹具失败，#64 补齐隔离依赖及逐附件字节并验证等长篡改拒绝。本地 22 项通过，类型修订后 7 项附件用例通过。#63 第三层运行 50271044454 合计 413 通过，合入 eefd49e8cfd68ebc45c25b3de6601de4108c847b。

合入后运行的实时 PR 列表变空，原发布资格核验被拒，未开启发布。仅对普通 PR 空列表使用历史记录。源提交 344a517 仅关联生产者 #64，交叉验证源双亲、唯一合入 #63、历史 dev → main、运行时间和原始附件 17215766397。修订代码只读重放通过，不据此直接发布。隔离回归 257 项通过，包含历史缺失、多解、双亲错误、迟到与队列空关联。新提交仍须按两层 PR 晋级并重新核验。

## 2026-12-19　v0.1.3 第四层原生出站审计调查

[运行 50274373868](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50274373868/job/155073432825) 第一次尝试，提交 6b17f5517c885187c8e6f2a1f3187b2dbb8325a0。只读复核已有日志，未重跑。资格、全量 1,306 项和构建通过，冻结候选验收失败，未取得发布汇总结论。草稿、公开均跳过。此前临时开关已撤销。

### 日志和代码交叉核对

- UTC 10:34:09 安装 v0.1.0，10:35:49 打印往返标记。下一行矩阵已启动，说明第一行的上下文退出成功。10:36:10 安装 v0.1.1，10:37:50 打印第二次标记，10:38:06 在 capture 退出时由 verify_tree 调用 destination 抛出 Native direct egress。未见第三次启动。两个来源均使用 uv 0.12.9。第二行通过业务数据检查，未通过原生审计，不能计为整行通过。其余四行未验收。
- 旧版在 _exercise 返回前打印成功，早于 ETW、代理和子进程核对。当前候选代码在两层上下文均正常退出后才打印成功，并单独记录开始时的版本组合。
- 旧代码到达该异常意味着跟踪停止和丢失计数检查通过，事件头 PID 命中当时的受测进程树，地址族与长度通过解码，地址被判为非回环。它未记录具体启动、事件类型、状态和地址类别。原始 ETL 按规则已删除。无法确定进程、远端服务、传输是否成功或是否调用 GitHub API。也无法证实或排除历史运行中的字段偏移、PID 归属或其他误判。不得据此宣称已解决真实直连。
- 本机只读 Get-WinEvent -ListProvider Microsoft-Windows-Winsock-AFD 核对 1018、1021、1007、1013，分别对应 connect、ConnectEx、sendto、sendmsg。四个本机模板末项均为 Address，前项为 AddressLen，Process 为指针。本机模板不代表托管运行器实测。重放原提交的 IPv4、IPv6、映射 IPv4 回环样例均识别正确，四种非回环合成事件均触发相同拒绝。原投影丢弃了 EnterExit 与 Status，无法把尝试与成功区分开。

### 改进与复验边界

按名称定位地址并核对长度。合成模板末尾追加其他地址时仍取正确字段，错误长度按缺证阻断。仅输出白名单诊断，按启动序号、角色、根或后代、程序类别、AFD 事件、EnterExit 数值类别、状态类别、地址族、范围和端口类别定位。不输出实际地址、端口、PID、完整路径或凭据。端口类别仅为提示，不能识别网站。非回环事件即使状态为 pending 或非零也继续阻断，不能仅凭状态判断连接成功。未放宽离线或进程树要求。

- 本地 Windows 隔离执行 uv run --frozen pytest -q tests/test_quality_schema5.py tests/test_ci_gates.py tests/test_release_control.py --tb=short --basetemp=.cache/etw013/final -p no:cacheprovider，280 项通过，退出 0。包含合成 PowerShell 投影、非回环与回环、脱敏、PID 复用及审计失败不提前打印成功。
- 全仓 Ruff 检查、格式检查（307 文件）及 Pyright 均退出 0。无系统跟踪、真实供应商、远端写入或正式发布。历史协议探针偶发失败仍保留。本轮未复跑全仓测试或第四层。后续须单独授权，以新托管运行确认原始事件类型及进程归属，六行均有完整证据才可晋级。

## 2026-12-19 v0.1.3 第四层 1013/sendmsg 复核

**结论：保持阻断，误判未证实。** [运行 50417337564](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50417337564/job/155565716481) 的 16889333e82618591c1f0bbda1d5e1a44fcfa6db 首行（v0.1.0、uv 0.12.9）业务往返后在审计退出时失败，无该行 ROUNDTRIP_OK。仅此批次有下列分类，不能反推 50274373868 的原因。

```text
launch=4 role=upgrade process=uv.exe node=child event=1013/sendmsg enter_exit=1 status=zero family=ipv4 scope=global port=other
```

### 地址字段与判定

- 本机 Windows 只读 Get-WinEvent -ListProvider Microsoft-Windows-Winsock-AFD，1013 v0（AfdSendMessageWithAddress）含 AddressLen 和 Address（Binary / SocketAddress）。Process、Endpoint 为指针。scripts/ci_native_events.ps1 使用事件头 ProcessId，按字段名与属性索引取原始地址并核长度。EnterExit 是 UInt32，Status 为 NTStatus，模板未给出足以证明送达的映射。
- [微软 WSAMSG](https://learn.microsoft.com/en-us/windows/win32/api/ws2def/ns-ws2def-wsamsg) 将 name 定义为未连接套接字的远端地址。[WSASendMsg](https://learn.microsoft.com/en-us/windows/win32/api/winsock2/nf-winsock2-wsasendmsg) 的调用语义不能证明每个 AFD 事件的调用来源或传输结果。隔离对照用两个不同端口的未连接 UDP 套接字，分别在 IPv4、IPv6 回环发送 1 字节并核对 recvfrom。把同一输入 sockaddr 交给 destination，16/28 字节均识别为回环且端口等于接收端、区别于源端。仅验证 API 输入布局，不是托管 ETL 重放。
- 合成第 4 次启动的 uv.exe 子进程，向 verify_tree 输入 1013、phase=1、全局 IPv4、其他端口，zero 复现同一诊断，pending、nonzero 同样阻断。未发网络包。global 是地址分类，other 仅排除 0、53、80、443。原运行无可重放的 ETL，无法推断站点、协议、实际发包或成功直连。

### 同批冻结包隔离复验

- 只读下载该运行产物 17280629020、17280873057，核对归属、大小、摘要、证明和四个文件。Windows 私有目录用本地 Git 镜像和发行响应夹具运行 ci_candidate._exercise，真实 uv 0.12.9、独立缓存、ci_network.observe 回环代理，未启动开发机系统 ETW。v0.1.0 → 候选 → 原版本通过（退出 0），含新增产物保护、损坏依赖重建、重复恢复拒绝及数据摘要。夹具 REST、GraphQL、离线请求计数均 0。
- recovery.prepare 为原版与目标各预演一次，分别在线同步锁定依赖，再删除环境离线重建。uvx 的 --offline 只约束该次工具启动。代理按启动阶段统计 CONNECT，安装阶段 31 次，升级阶段 pypi.org 2 次、files.pythonhosted.org 60 次，三次回滚均 0，无拒绝。计数不代表唯一包数。
- psutil 7.2.2 按启动根枚举后代，每轮间隔至少 15 ms。升级阶段带 sync 且无 --offline 的 uv.exe 共 525 个进程采样，累计 3499 条 TCP 对端观察全部指向回环代理（含重复观察），未采到非回环 TCP 对端或 UDP 绑定。快照可能遗漏短时套接字，不能还原 UDP 目的地。代理只能看到经过它的请求。本地没有发现直接外连，无法排除托管机上另有非回环发送。
- uv run --frozen pytest -q tests/test_quality_schema5.py -k 'native or etw or roundtrip' --basetemp=.cache/afd013/pytest -p no:cacheprovider，49 通过、77 未选，退出 0。未重跑全仓、第四层或发布，未调用业务供应商。
- 后续若另获授权，建议仅在一次性 Windows runner 内把 AFD 事件与同一进程生命周期、时间窗和地址端口对应的传输层 TCP 连接或 UDP 发送事件交叉核对，并区分 uv 子命令。只输出脱敏匹配类别，缺证仍阻断，不按进程名或事件号放行。

## 2026-12-19 v0.1.3 传输层交叉核验（本地，基于 16889333）

- 现场只读 Get-WinEvent -ListProvider Microsoft-Windows-Kernel-Network 确认 v0 TCP Connect 12/28、UDP Send 42/58。按载荷 PID、daddr、dport 投影，IPv4 从原始 UInt32 恢复字节，IPv6 使用 16 字节，端口按网络序读取。AFD 仍使用事件头 PID。原始投影仅在本机子进程管道传递，不打印 PowerShell 错误正文。
- 按进程创建序号隔离 PID 生命周期，同一规范化地址、目的端口及前后 1 秒匹配。transport=tcp_connect / udp_send 表示有一条相近传输事件，ambiguous 表示有多条，unmatched 表示只有 AFD 侧命中，transport_only 表示传输侧独立发现违规。时间窗为本地诊断选择，不证明同一套接字、送达或具体站点。多次访问同一端点可能无法区分。
- 保留两层非回环拒绝、离线代理拒绝、丢事件阻断。setup 还须在同一进程生命周期看到回环代理 AFD connect/connectex 与 TCP Connect 配对，UDP 不补 TCP 缺证。此正对照只确认可观测性，不能证明每个数据报都能观测到。
- 合成 PowerShell 投影验证载荷 PID 与头部不同、字段重排、IPv4/IPv6、字节序。进程树测试覆盖前后顺序、窗口内外、地址/端口、IPv4 映射、PID 复用、兄弟进程、仅一侧、歧义、脱敏、损坏元数据和跟踪清理。首轮 12 项旧诊断字段连续性断言失败，改为末尾追加分类后定向 71 项通过。整理测试行长与导入顺序后，uv run --frozen pytest -q tests/test_quality_schema5.py tests/test_ci_gates.py tests/test_release_control.py --tb=short --basetemp=.cache/transport013/suite -p no:cacheprovider 共 302 项通过，退出 0。全仓 Ruff check、format --check（307 文件）和 Pyright 均退出 0。
- 未启动本机 ETW，未重跑全仓测试、第四层或发布。50417337564 的 1013 仍无法追溯，未认定误判。真实 Windows 托管机的事件覆盖、模板、回环正对照及六行矩阵仍待后续授权验证。原始日志、地址、PID、端口及时间戳不进入核验记录。
