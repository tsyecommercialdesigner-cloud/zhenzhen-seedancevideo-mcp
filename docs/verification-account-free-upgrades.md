# 免 GitHub 认证升级隔离验证

2026-12-17，Windows x64，enable-account-free-upgrades，目标 v0.1.2 候选。当前只覆盖本地验证。未在项目仓库创建提交或标签。

## 任务 1–5、7.3–7.5　两个原版的往返

使用本地历史 Git 对象、合成业务数据和独立临时镜像。外部夹具模拟公开 GitHub 响应和固定仓库取件。测试进程移除 gh、GitHub 身份和供应商配置，使用 local 与占位密钥。依赖和独立工具链准备允许下载，回滚时夹具阻断公开取件，依赖从专用恢复材料离线重建。没有对整台机器断网。

| 来源和实际回滚提交 | 历史资格 | 复用 uv 0.12.9 | 独立 uv 0.12.8 |
| --- | --- | --- | --- |
| v0.1.0 `7b1535a2e2ab4898ec70b93b4f7b3dd49b782b16` | schema 2，四附件 | 直升、离线回滚通过 | 直升、中断恢复、离线回滚通过 |
| v0.1.1 `bcf986a5bccbaec911de29421358c7f9abbe1086` | schema 3，五附件 | 直升、离线回滚通过 | 直升、中断恢复、离线回滚通过 |

- 临时镜像以 `0069d20dde86537899eda3f0810dabca19d4e19a` 表示目标，使用模拟 main 运行 11、发布运行 22、尝试 1、回归作业 501。该 SHA 仅供本次夹具定位，不能用于安装或发布。四格使用同一维护包，目标按 schema 3 五附件验证。
- 运行 [候选脚本](../scripts/ci_candidate.py) 的 run_matrix，四次升级成功，六次恢复成功（含两个步骤 6 中断），退出 0。首轮使用 CPython 3.12.14，逐格调用独立引导、uvx、doctor、upgrade、rollback。回查请求记录，v0.1.0 没有查询中间版本。核对步骤 6 直接切换目标、安装路径、依赖、入口、协议、恢复 SHA 和同批备份 ID。
- 两版数据库均保留结构版本 1，无需数据迁移。以业务指纹与恢复检查核对配置、任务、凭据、素材、当前及历史产物。新增数据时拒绝覆盖，撤销合成冲突后更换普通缓存、移除入口并损坏依赖，再从专用材料还原。重复恢复报告 ALREADY_RESTORED。独立工具组还在切换后故意中断，保留停机与清单，显式回到各自起点。
- 独立准备在隐藏全局 Python、uv、uvx、gh 的 PATH 下验证固定摘要的 uv 0.12.8 与专用 CPython 3.12.14，使用 --no-bin 和 --no-registry。仅本次进程使用隔离路径。

## 任务 2、6、7　反例、检查与构建

- 首轮定位到换行策略、Windows DPAPI 调用及测试目录隔离问题，已修正。历史 PowerShell 测试对锁文件做全局版本替换，误将 mdurl 0.1.2 改成 1.2.3，改为仅替换项目条目。定向执行 `uv run --frozen pytest -q tests/test_maintenance.py tests/test_manual_gate.py tests/test_standalone_maintenance.py`，145 项通过。
- 反例覆盖匿名请求受限、异常跳转、证据冲突、附件替换、来源不受支持、工具能力不符、恢复材料异常、业务漂移及验收矩阵缺项或混批。验证手册保留待确认值时不可执行，升级与回滚分离。公开复验只测试判定逻辑，未执行真实 --public。
- `uv run --frozen ruff check .`、`uv run --frozen ruff format --check .` 通过，279 文件格式合规。Pyright 为 0 错误、0 警告。入口 `uv run --frozen zhenzhen-seedance-video --version` 输出 0.1.2。手册校验与 `openspec validate enable-account-free-upgrades --type change --strict` 通过。
- `uv build --out-dir .cache/account-free/latest` 后使用 ci_release.inspect_packages 和 verify_install。仅将两个发行包交给验证器，排除 uv 自动生成的 .gitignore。两个空缓存环境各检查 31 个兼容包，local 协议 2025-11-25，各发现 26 工具。维护项目使用 scripts/build_maintenance.py 的构建与封装逻辑，复用已下载依赖重新封装。下面的摘要用于本地复核，服务包在文档更新后重建，未将其替换进先前的模拟批次。

| 本地文件 | SHA-256 |
| --- | --- |
| zhenzhen_seedancevideo_mcp-0.1.2.tar.gz | `b447202eb8e18fd8e055e6793f8db8ebf6d1ae5086356aec3a6bbdd36481e33a` |
| zhenzhen_seedancevideo_mcp-0.1.2-py3-none-any.whl | `1b1995931d532d47f7d2152baef9334b9a8cb2da978fb465f63f443e67024a03` |
| seedance-maintenance-0.1.2-win_amd64.zip | `0750ef49396f695b41d474937792faa2bcecbe0b4e96628631dc1cd8a66dc14d` |

## 最终复跑与异常记录

- 首轮全仓 993 项通过、1 项失败，为上述锁文件夹具。修正并补测后运行 `uv run --frozen pytest -q --tb=short --basetemp=.cache/account-free/last`，998 项全部通过，退出 0，耗时 846.69 秒。文档链接、手册和敏感信息检查通过。
- 首轮四格使用已有解释器。最终脚本增加分格证据汇总和专用解释器安装后，两个 0.12.9 来源再次通过。0.12.8 专用解释器组 v0.1.0 通过，v0.1.1 完成中断恢复和正常升级后，正常回滚步骤 6 切回原版时出现 CalledProcessError，进程非零退出，未报告恢复成功。
- 同一包、同一起点、同一专用运行时，重新创建隔离实例并在外部夹具追加子进程诊断。v0.1.1 整格通过，唯一捕获的非零子进程为预设的 Git 故障注入退出 77。正常回滚偶发失败未复现，根因未定。未拼接失败运行与重跑结果作为发布资格，正式发布仍须最终脚本在同一合格作业内四格全通过。
- 资源路径及处置见[测试资源清单](test-resource-register.json)。验证保留脱敏结论、来源与摘要，不保留用户凭据或临时镜像。

## 待验证范围

未运行远端第四级 CI、草稿或公开发布。正式提交、同批冻结资产、真实匿名下载、两条公开标签往返均待验证。在公开复核前不推荐成员执行候选命令。未改实际 Host 或调用供应商，实际 Host、供应商与完整产物集合不在本次验证内。主规范同步、归档、发布和手册事实回填另行处理。

## 2026-12-17 归档前复核

本轮复核时的结论为暂缓归档。后续处理见文末。按 proposal、三份差异规范、design 和 tasks 复核 11 条要求（新增 4 条、修改 7 条）、52 个场景，无删除或重命名。场景按实现与测试映射审查，不代表逐个现场执行。复核前 37/37，重新打开 4.6 和 5.4 后为 35/37。

| 范围 | 依据及判断 |
| --- | --- |
| 独立获取与工具判定 | MANUAL.md 第 219–286 行及 bootstrap.py 第 31–114、264–352 行核对固定值、受限匿名传输、包内文件与入口。cli.py 和 toolchain.py 提供只读诊断。成员取件路径未发现必需 gh 或 Token，发布端授权保持独立。 |
| 来源与直升 | matrix.json 和 maintenance_release.py 第 135–224 行按版本和提交约束两条来源，历史四附件和五附件分开校验。maintenance.py 第 215–248 行直接核对原版与目标，跳过中间版。最终本地复查见阻断一。 |
| 发布资格及验收 | bootstrap.py 第 117–262 行关联工作流、运行尝试、主分支资格、源码与工作流 SHA、附件及摘要。release_control.py 和 ci_candidate.py 第 464 行起保留同批冻结和缺格拒绝。候选模拟不能证明公开服务可用。 |
| 离线恢复 | recovery.py 第 114–215 行预演并封存材料，maintenance.py 第 189–213、266–348 行核对清单、数据和恢复阶段。未完成回滚的复验存在阻断二。 |
| 手册及第四级 CI | MANUAL.md 分开列出版本分流、标准操作、备用环境、故障处置与离线回滚。手册校验及候选、正式证据分离测试通过。真实第四级运行和公开后验收仍待单独授权。 |

### 阻断一　4.6 切换前未重新检查本地引用

静态核对发现 maintenance_release.py 第 177–204 行在预检检查本地标签，maintenance.py 第 228–239 行检查祖先关系并记下原分支。第 302–326 行复查 HEAD、工作树、工具、业务和远端资格，却未重查本地标签与原分支。备份预演期间若改指标签或切到相同 SHA 的另一分支，现有检查仍可能通过。固定 SHA 限制了实际切换目标，但不满足冲突时停止的要求。应在最后一次远端核验后重查并补并发漂移拒绝测试。未对实际仓库注入漂移。

### 阻断二　5.4 回滚已恢复环境时无法续验

沿用 test_recovery_boundaries 的隔离替身，将来源改为 v0.1.1，清单阶段设为 restoring，HEAD 和分支已回到原版。两项行为探针分别确认以下结果。

- 模拟依赖和入口完整，maintenance.py 第 282–290 行返回 1、步骤 5、ORIGINAL_INTACT，调用记录为空，未执行协议复验或写入 restored。重复进入仍走相同分支。该路径不会误报成功，但无法完成原清单验收。
- 模拟入口损坏，可进入安装、协议检查和 restored，返回 0。首次探针因临时替身错误返回 VERSION_OK 给协议检查而失败，修正替身后两项观察断言通过。未修改产品或仓库测试源码。

应区分 switching 与 restoring。恢复环境已完整时跳过重装，继续校验原版依赖、身份、协议、分支和业务状态，全部通过后才落账。失败保留现场，已完成时继续拒绝重复写入。

### 警告与证据边界

1. v0.1.1 步骤 6 的偶发 CalledProcessError 仍未定位。历史失败非零退出，无成功标记。此前整格重跑用了新实例，不能证明原清单接续，也不能把本次复现的步骤 5 问题当作其根因。建议按 Git 切换、离线同步、锁检查和依赖检查分别记录脱敏子阶段及退出码，并在同一实例重试原清单。偶发事件本身不证明数据损坏，当前阻断来自上述可定位缺口。
2. ci_candidate.py 第 143、270、383、401 行的离线标志只约束候选 Python HTTP 替身，公开路径不安装替身。uv 离线参数和更换缓存提供部分证据，不能证明所有子进程均未联网。建议在隔离验收机对恢复进程树增加出站拒绝与请求记录，并同时验证离线成功及缺件停止。

### 本轮执行

- 设置进程级 UV_OFFLINE=1，执行 `uv run --frozen pytest -q -p no:cacheprovider --basetemp=.cache/verify-account-free tests/test_standalone_maintenance.py tests/test_manual_gate.py tests/test_release_control.py tests/test_ci_flow.py --tb=short`，退出 0，167 项通过，22.67 秒。额外两项为临时状态探针，断言的是观察到的行为，不作为修复通过证据。
- 未重复全仓、构建、真实四格往返或远端发布。998 项通过为上轮记录。本轮未修改全局工具链、实际 Host 或调用供应商。未同步主规范、归档、提交或推送。临时目录和探针已删除，复扫无新增 worktree。

## 2026-12-17 任务 4.6、5.4 修复复验

### 引用漂移

维护工具在预检时记录原分支、来源和目标标签的原始对象标识。最后一次发布核验结束后，先复查工具、数据、工作树和 HEAD，再核对标签快照、祖先关系与原分支。通过后才能设置当前批次并写入切换意图。关闭的是预检到最终验收之间的检查缺口，外部 Git 写入仍应在维护期间暂停。

在最终资格核验返回时分别模拟来源标签改指、目标标签改指、来源标签被删、同提交换分支和浅历史截断。五例均在步骤 6 拒绝，未写入批次或切换日志，未执行安装，原 HEAD 与业务指纹不变，临时恢复缓存已释放。

### 原实例回滚续验

使用独立临时 Git 仓库、合成提交和两条矩阵来源，分别以分支和 detached HEAD 验证。固定同一安装目录、实例、Windows DPAPI 封存清单、当前批次和备份 ID，每次显式请求创建新的维护操作。实际执行 Git 切换、文件锁、清单回读、进度写入和业务指纹核对。发行查询、工具与停机检测、安装、依赖及协议响应使用替身。

| 故障位置 | 两个来源的预期与实测 |
| --- | --- |
| 步骤 6，切回原提交后同步中断 | 保留 restoring。模拟环境损坏后，用原清单重新安装原版并复验。 |
| 步骤 9，协议检查超时 | 使用原清单续验，重新检查入口及协议，禁止切换和替换已完整的环境。 |
| 步骤 10，最终进度写入失败 | 仍保持 restoring。再次核验成功才写 restored，保留原清单和备份 ID。 |

六个场景均在中断后加入新文件，确认拒绝覆盖，撤销夹具变化后才允许恢复。成功后再调用返回 ALREADY_RESTORED，进度文件字节不变，安装次数不增加。MANUAL.md 已说明同一清单的适用条件与停止条件。

### 执行及限制

- 首次准备缺少 pytest 父目录，随后夹具触发状态路径重叠与模拟包文件缺失。仅修正夹具布局并提供占位包，未放宽产品检查。定向运行 test_late_git_drift_stops_before_switch 与 test_resume_same_rollback，11 项通过。随后加强步骤和防重复安装断言。
- 最终设置进程级 UV_OFFLINE=1，执行 `uv run --frozen pytest -p no:cacheprovider -q --tb=short --basetemp=.cache/resume46/related tests/test_standalone_maintenance.py tests/test_manual_gate.py tests/test_release_control.py tests/test_ci_flow.py tests/test_maintenance.py`，199 项通过（含上述 11 项），182.20 秒，退出 0。
- `uv run --frozen` 下的 Ruff 全仓检查与格式核对、Pyright、手册校验、服务入口版本均退出 0。Pyright 无错误或警告，服务版本 0.1.2。OpenSpec 严格校验通过，任务进度 37/37。
- 离线构建命令为 `uv build --offline --wheel maintenance --out-dir .cache/resume46/build`。本地维护 wheel SHA-256 为 `ccb686c983de3d072a2529adbc0bec80dcb0f03beebd0d72263438d6935eb728`，包内 maintenance.py 和 maintenance_release.py 与当前源码逐字节一致。
- 本轮没有重跑全仓、完整四格发行包或真实公开下载。此前 v0.1.1 步骤 6 偶发 CalledProcessError 的具体子进程原因仍未定位。这里验证了模拟中断后的原实例接续，不能据此宣称该偶发故障消失，也未新增整棵进程树断网证明。未修改全局工具链、实际 Host，未接触真实供应商。尚未同步主规范、归档或发布。
- 复扫确认 .cache/resume46 已删除，临时进程和额外 worktree 无遗留。资源清单已更新。文档和敏感信息检查通过。

## 2026-12-17 修复后再次复核

使用 openspec-verify-change 复核 spec-driven 的 6 份规划文件。完整性复核前 37/37，新增反例后 36/37。三份差异规范共 4 条新增、7 条修改、52 个场景，没有删除或重命名。11 条均有实现映射。按代码、测试与已有记录复查场景和 7 项设计决策，未把场景数当作实测通过数。命名、目录和分层沿用独立维护包模式。

| 要求组 | 实现和测试依据 |
| --- | --- |
| 独立入口、工具判定、匿名核验 | bootstrap.py 31–354、toolchain.py 38–101、cli.py、maintenance_release.py 28–82。核对匿名读取、工具用途、限流、工作流和附件摘要。test_standalone_maintenance.py 49–198、615–885。 |
| 升级资格、直升、回滚 | maintenance_release.py 134–244、maintenance.py 189–370、recovery.py 28–215。对照来源矩阵、清单、锁及恢复阶段。test_standalone_maintenance.py 345–608、1023 起。 |
| 手册安装升级及分流 | MANUAL.md 189–338、scripts/check_manual.py 82 起、test_manual_gate.py。标准、备用与历史入口分开，公开固定值待回填。 |
| 发布资格、固定入口、多来源验收 | scripts/release_control.py 109–346、scripts/ci_candidate.py 214–587、test_release_control.py、test_ci_flow.py。冻结与公开复核分开，缺格或混批拒绝。 |

**4.6 通过。** 原始标签快照、原分支和祖先关系均在最终资格核验后、写入切换意图前检查。五种漂移均有回归覆盖。

**阻断 5.4。** 步骤 6、9、10 中断后的常规接续和重复调用已有测试。另用现有 maintenance_instance 夹具模拟 v0.1.1 detached HEAD，升级后让回滚步骤 10 写 restored 失败，保留同实例同清单。清除写入故障，在下一次显式回滚时分别让 dependencies 或 independent 首次调用抛出 TimeoutExpired。两例均额外执行一次模拟安装，最终退出 0、日志 restored、业务指纹不变。未模拟依赖损坏。此处统计的是安装替身调用，未实际覆盖用户环境。

maintenance.py 287–300 将所有检查异常归入环境不完整，345–348 随后隔离并重新安装。身份不明时应非零停止，保留 restoring 和原环境。区分已确认损坏与暂时无法核验，为两个来源添加超时、权限异常及同清单再次续验的反例。仅记录发现，未修改实现。

**两项警告。** 一是历史步骤 6 CalledProcessError 未定位，建议按子阶段记录脱敏退出码，不能由本次超时注入推断原故障原因。二是 scripts/ci_candidate.py 143、270、383、401 的离线标志只约束候选 HTTP 替身，建议在隔离验收机对恢复进程树阻断出站并复查请求。

本次进程级 UV_OFFLINE=1，执行 `uv run --frozen pytest -p no:cacheprovider -q --tb=short --basetemp=.cache/verify-resume46 tests/test_standalone_maintenance.py tests/test_manual_gate.py tests/test_release_control.py tests/test_ci_flow.py`，178 项通过，110.46 秒，退出 0。另两项内存探针仅观察上述缺陷。OpenSpec 严格校验通过。未重跑全仓、四格发行包、真实公开获取、Host 或供应商。结论为暂缓归档，未同步主规范。

## 2026-12-17 任务 5.4 暂时无法核验时保留原环境

针对上次复核发现的重复安装，更新维护 CLI、设计、手册和测试。以下结果覆盖回滚已经回到原提交、原分支后的环境判定。历史问题与本轮验证分别记录。

| 证据 | 回滚处理 |
| --- | --- |
| 依赖检查和原入口身份均通过 | restoring 继续步骤 7–10，不隔离、不重装。已完成或尚未切换的原版继续受原有幂等保护。 |
| 确认应用解释器、入口或已登记依赖文件缺失，或依赖文件长度、摘要不符 | 允许进入原有恢复流程。仍须通过备份、权限、数据、工具与缓存核验。 |
| 超时、权限不足、检查工具缺失、未解释的进程错误或异常输出 | 步骤 5 非零返回 ENVIRONMENT_UNVERIFIED 和 restart=no，保留安装、当前批次、清单、进度与业务数据，不记录成功。排除问题后用同一清单显式重试。 |

### 隔离证据

- tests/test_standalone_maintenance.py 的 test_resume_unknown_environment 覆盖两个来源与依赖、入口两种检查。隔离仓库使用合成提交和真实 Windows 封存记录。模拟最终落账中断后，每格对同一实例和清单依次注入超时和拒绝访问。共 8 次受阻，断言未复制恢复缓存、未改进度、未隔离或安装，错误无敏感原文。四格均在解除故障后完成复验，重复调用无新增安装。安装及协议调用使用替身。
- test_environment_evidence 覆盖 10 种判定，test_record_checker_in_child_interpreter 用合成 RECORD 和真实独立解释器验证正常、缺失、长度变化和等长摘要变化。分组运行分别 14 项与 14 项通过，含重叠用例，不累加。
- 另从本轮 wheel 提取核验脚本，在隔离目录用 Windows 独占句柄阻止读取合成依赖文件。子进程退出 1，确认 PermissionError 且无 FILES_DAMAGED。释放句柄后原文件不变，复验退出 0 并返回 FILES_OK。
- 首次 Ruff 发现测试中循环变量未绑定，显式绑定后复查。进程级 UV_OFFLINE=1 下，uv run --frozen 的 Ruff 检查与格式核对（280 个文件）、Pyright（0 错误及警告）、手册校验和服务入口版本（0.1.2）均退出 0。
- `uv build --offline --wheel maintenance --out-dir .cache/resume54/wheel` 成功。本地维护 wheel SHA-256 为 `dcdce6cfef3d877015c7efcc0825f865a6578c6e859b57476628a3696e6adbf2`，包内 maintenance.py 与工作区源码逐字节一致。
- 最终执行 `uv run --frozen pytest -p no:cacheprovider -q --tb=short --basetemp=.cache/resume54/related tests/test_standalone_maintenance.py tests/test_manual_gate.py tests/test_release_control.py tests/test_ci_flow.py tests/test_maintenance.py`，退出 0，217 项通过（包含上述新增 18 项），227.24 秒。OpenSpec 严格校验通过，任务 37/37。
- 此轮未复跑全仓及正式发行矩阵，不构成公开升级验收。历史 v0.1.1 步骤 6 偶发子进程错误根因仍未定位，完整进程树的出站阻断仍待验证。未修改全局工具链或实际 Host，未调用真实供应商，未同步主规范、归档或发布。
- 临时资源归档证据后已清理，.cache/resume54 复扫不存在，无额外 worktree，处置已登记在测试资源清单。

## 2026-12-17 任务 5.4 修复后归档复核

结论为可归档，未执行归档。上轮 5.4 阻断已解除。openspec-verify-change 复核 37/37 项任务、三份差异规范的 4 条新增和 7 条修改，无删除或重命名。沿用上文四组映射逐项对照实现、测试和记录，11/11 条有对应实现，52 个场景为审阅范围。7 项设计决策与独立维护包既有分层一致。4.6 的引用检查仍在最后一次资格核验之后、切换意图之前。

- maintenance/src/seedance_maintenance/maintenance.py 80–169、334–415 与设计第 6 节及 MANUAL.md 336 一致。原提交及分支已恢复且处于 restoring 时，完整环境跳过切换和重装，继续步骤 7–10。只有确认解释器、入口或登记文件缺失或文件长度、摘要不符才视为损坏，仍须通过恢复材料与漂移检查。无法核验则在步骤 5 非零退出，返回 ENVIRONMENT_UNVERIFIED、restart=no 和原备份 ID。
- tests/test_standalone_maintenance.py 1103 起覆盖 v0.1.0 分支和 v0.1.1 分离头两种来源，分别在依赖检查、独立身份核验注入超时及权限异常。四条链路共八次安全拒绝。禁止隔离、安装、提取恢复缓存和写日志，逐字节比对清单、封印、进度及当前批次，核对 HEAD 和数据指纹。故障解除后同清单显式续验成功，再次调用拒绝重复恢复。安装与业务检查使用替身，另有十例三态判定和四例真实子解释器 RECORD 检查。
- 进程级 UV_OFFLINE=1 下执行 uv run --frozen pytest -p no:cacheprovider -q --tb=short --basetemp=.cache/check54 tests/test_standalone_maintenance.py tests/test_manual_gate.py tests/test_release_control.py tests/test_ci_flow.py，退出 0，196 项通过，168.33 秒。OpenSpec 严格校验通过。本轮按变更复核，未重跑全仓或正式第四级发布验收，未验证公开发行、实际 Host 或供应商。

无阻断，保留两项警告。历史 v0.1.1 步骤 6 子进程失败根因仍未知，后续按切换和安装子阶段记录脱敏退出码。scripts/ci_candidate.py 143、270、383、401 的 HTTP 替身不能证明整棵进程树无出站，后续在隔离验收机阻断出站并观察 Git、uv 和 uvx 子进程。两项均不影响本轮同清单恢复结论。

测试退出后已清理 .cache/check54，复扫目录不存在，仅保留原工作树。处置已登记。

## 2026-12-17 主规范同步与归档

enable-account-free-upgrades 已按 spec-driven 归档至 [2026-12-17-enable-account-free-upgrades](../openspec/changes/archive/2026-12-17-enable-account-free-upgrades/proposal.md)。归档前四项规划产物完成，37/37 项任务完成，变更严格校验通过。

先同步 engineering-practices（新增 1、修改 2）、manual-writing（新增 1、修改 1）、standalone-maintenance-cli（新增 2、修改 4）。逐条比对 11 个变更需求及 52 个场景，原有场景、标题、Purpose 和未涉及需求保留。同步后主规范严格校验 14/14 通过。移动时核对 7 个文件相对路径及 SHA-256 一致，含 .openspec.yaml。随后文档检查发现目录加深导致 tasks.md 两处验证记录链接失效，仅更正这两处相对路径，反向比对其余字节不变。归档后 openspec list --json 活动列表为空，openspec validate --all --strict 通过 14/14。

保留两项警告。v0.1.1 回滚步骤 6 偶发子进程失败根因未明，待按子阶段采集脱敏退出码。完整进程树出站阻断尚未实证，待在隔离验收机覆盖 Git、uv 和 uvx。v0.1.2 仍为候选，正式第四级 CI、公开发行及公开资产升级验收待验证。归档仅核对规范和记录，沿用前次隔离证据，未重跑业务测试、修改全局工具链或调用供应商。

## 2026-12-18 · v0.1.2 公开匿名往返复验中断

正式发布运行 50054903757 已完成。重新下载的五个附件与手册大小、摘要一致。引导文件直连有成功样本，也有两次约 55 秒无响应断开，经已有代理两次约 0.85 秒成功。直连在配额恢复后仍出现 NETWORK_FAILURE，未确定底层网络故障原因。隔离测试仅为指定 GitHub 域名使用现有代理的 HTTPS 隧道，保留 TLS 和原包完整性检查。

v0.1.0 先前一次升级在步骤 6 返回 RATE_LIMIT，原提交未变。后一次引导核验实测使用 19 次 REST 请求，doctor 通过，余 38 次，预计升级需要 41 次。按用户要求在配额等待时终止，未启动该轮升级。v0.1.1 尚未执行。两条路径的离线回滚、数据保留均未验收，保留暂缓升级提示。未调用供应商、未修改 Host。下次从独立安装重新开始，先检查配额与网络。

## 2026-12-18 · v0.1.2 公开匿名升级与离线回滚复验通过

本节接续前述中断记录。Windows，CPython 3.12.14，uv 和 uvx 0.12.9。发行运行 50054903757，第 1 次尝试，回归作业 154310827293，冻结包 ID 17117498092。正式标签及两次升级目标均为 fdcedaf7bcb8658d5b64b8e0d1b1b4cd48ffaeeb。重新匿名下载 5 个附件并对照手册长度及 SHA-256，全部一致。维护 ZIP 摘要 fe500ae09e5b051feb678881d7825bfa1a484adce3794eb67a443b1ced800e4a，资格记录摘要 38415b602f99eebf5ff37fb1df90ea9b310d6b0166d7faf408990177f95963e1。

| 来源及回滚后的完整提交 | 公开升级 | 离线回滚 | 退出码 |
| --- | --- | --- | --- |
| v0.1.0 7b1535a2e2ab4898ec70b93b4f7b3dd49b782b16 | 直升，未安装中间版 | 原版恢复成功 | 0 |
| v0.1.1 bcf986a5bccbaec911de29421358c7f9abbe1086 | 直升 | 原版恢复成功 | 0 |

在独立克隆中由临时驱动逐来源调用正式标签 scripts/ci_candidate.py 的 exercise(public=True)，复用正式标签、资格摘要与资产绑定检查。两次均得到 UPGRADE_OK、ROLLBACK_OK、PUBLIC_ROUNDTRIP_OK，操作前后全局工具快照一致。使用 local 合成业务数据、独立目录和清空认证变量的子进程，成员路径不使用 gh。未修改发行代码，未模拟 GitHub 回包。此次按来源拆分，未直接运行整套 --public 命令。

网络诊断沿用本机已有 HTTPS CONNECT 代理，仅由测试进程注入，保留 TLS 和原有完整性验证。两组引导文件及附件均经代理，v0.1.0 的 GitHub API 经代理，v0.1.1 的 API 直连。每组记录到 62 个 API 域名请求，扣除 2 个查询额度的探测，实际消耗 60 次，余量均为 60 → 41 → 0。证实本样本几乎没有余量，不能据此保证共享出口可连续升级。先前连接不稳定的底层原因仍未定位，未在产品内修复代理支持或减少请求。

升级后及回滚后均逐项比对 .env、数据库、初始化标记、托管素材、合成凭据绑定、历史和当前视频共 7 项摘要。新增视频时均按预期返回 BUSINESS_STATE_CHANGED，保留新文件和目标版本。撤去新增测试文件、切换空缓存、删除入口并破坏依赖后，使用各自清单恢复，缺失及损坏依赖摘要复原。重复回滚被 ALREADY_RESTORED 拒绝。此前 v0.1.1 的步骤 6 偶发失败未复现，未认定根因消除。

回滚阶段显式设置 UV_OFFLINE、Git 仅 file 协议和不可用的外部代理，并以 Python 审计钩子拒绝非回环连接，每组记录 3 次钩子加载。此为进程级离线约束，未做整机断网或全进程树抓包。未修改实际 Host、全局工具或调用真实供应商。

手册校验通过，tests/test_manual_gate.py 20 项通过。已清理本轮临时克隆、安装、缓存、数据、驱动及附件，复扫确认资源清单中的专用目录已移除。
