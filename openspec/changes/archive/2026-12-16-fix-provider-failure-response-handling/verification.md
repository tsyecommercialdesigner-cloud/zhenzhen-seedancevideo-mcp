# 失败回执处理验证

2026-12-16，基线 v0.1.0.dev4（9f2d0f2f86896b0c439c4646adeea090fdf2996a）与本地候选。下列测试均离线，使用合成传输和独立状态，未连供应商、未改 Host。

## 1.1 旧版复现

开测前检查资源清单、worktree、进程及安装，专用目录 .cache/failure-replay 无旧资源，已登记。使用 .venv/Scripts/python.exe -B -I -X utf8 - 运行内存 SQLite、Scheduler 和 CompatibilityAdapter 重放，退出 0。先模拟进度 50%，再返回现场 2026-12-16 事后 GET 脱敏正文。旧版拒绝 REMOTE_STATUS_UNVERIFIED，自动查询和单次刷新均未取得可信结果，保留 running、50%、QUERY_RESPONSE_INVALID 和一个槽位。对照扁平 failed 可释放。已逐字段核对[最小夹具](../../../../tests/fixtures/provider/failure-observed/query-failure.json)的层级、类型、匿名 ID、原模型、错误和费用，无请求回显、用户素材、真实标识或凭据。仅代表该次事后查询。

## 1.2–1.4 契约

uv run --frozen pytest -p no:cacheprovider --basetemp .cache/failure-replay/g1 -q tests/test_provider_response.py tests/test_compatibility_adapter.py --tb=short 退出 0，98 passed。覆盖关联、矛盾与缺失、进度、无引用、提交及 403 隔离和原有兼容样例，已更新适配器说明。其他封装未核实。

## 2.1–2.4 业务与费用

沿用第 1 组 pytest 命令，目录 g2，追加 tests/test_charges.py，退出 0，129 passed。核对合成变体、单模型完整提示、多种金额及币种、重开独立 SQLite、补记与去重。已更新契约证据。零金额无法证明退款到账，其他模型的错误语义及 403 具体原因待核实。

## 3.1–3.6 结案及恢复

uv run --frozen pytest -p no:cacheprovider --basetemp .cache/failure-replay/g3b -q tests/test_failure_recovery.py tests/test_scheduler.py tests/test_task_state.py tests/test_cleanup.py tests/test_compatibility_adapter.py --tb=short 退出 0，127 passed。覆盖授权及路径拒绝、自动和显式结案、并发共享、迟到与冲突、400/404 与成功、队列及保护、清理归属和预算。独立 SQLite 在观察、费用、清理建单前分别注入 OperationalError，均回滚并保护，重开已提交状态无重提。已更新调度说明。无真实网络或退款验证。

## 4.1–4.5 工具与诊断

使用前述 pytest 参数，g4a 覆盖第 3 组及 test_diagnostics、test_tools、test_charges、test_provider_response，退出 0，254 passed。g4b 的 tests/test_failure_recovery.py 追加字段诊断、工具一致性、恶意输入、反查及轮转测试，退出 0，28 passed。确认刷新结果与远端生成结果分开，旧进度有最后可信标记，重复读取不写日志。引用失效只影响反查。已更新 MANUAL.md、配置和工具说明。用隔离 Python 调用 scripts/ci_docs.py 的 check_document 和 SECRET，并解析新增工具 JSON 示例、资源清单及样例，13 份 Markdown 和 2 份 JSON 通过，退出 0。首次 Ruff 提示导入顺序与 6 处长行，整理后变更文件检查通过。

## 5.1 跨客户端

同一 pytest 命令，g5a，tests/test_failure_protocol.py，退出 0，1 passed。两台逻辑客户端经独立 stdio 连接同一隔离子进程，一端筛选并刷新，另一端按已知版本等待。模拟托管副本被修改，清理失败保留独立提示。退出后启动新后端，原标识、费用、诊断与清理异常可查，已解决项消失。传输记录只有一次原 ID 的 GET，无上传、提交、下载或派发保护改变。并非实际桌面 Host 或真实供应商验收。

## 5.2 标签升级与回滚演练

git archive v0.1.0.dev4 提取两个独立安装目录，其中一个叠加候选 src。未改软件版本。各自执行 uv sync --offline --frozen --no-dev --link-mode copy 及入口 --version，均退出 0，CPython 3.12.14、31 包、0.1.0.dev4。两套环境和仓库 uv.lock 的 SHA-256 均为 1A867B0615C3138B91F45F56F11C4304D755E978210B4CFCBE2DCFACFE3BE8F8。

分别用两套 .venv/Scripts/python.exe -B -X utf8 -I - 运行隔离脚本，顺序为旧版、候选、原旧版，逐次正常关闭 Lifecycle 和 SQLite。禁用外网与用户环境读取。使用独立 LOCALAPPDATA、占位 .env、合成 GET 和产物保留标记。三段均退出 0。

| 阶段 | 合成 GET 次数 | 观察 |
| --- | ---: | --- |
| dev4 建样 | 2 | 50% 后失败回执无法解析，tracking / running，持有 1 槽，无清理单 |
| 本地候选 | 1 | 启动和只读找回为 0 次，历史异常仍在。显式刷新后 settled / failed，原状态 FAILURE、图片拒绝、实扣 0 ¥，0 槽，1 条清理待办 |
| 停机切回 dev4 | 0 | settled / failed、0 槽、费用及同一条待办保留，旧版 raw_status 为空，无法展示新增诊断 |

核对 schema 摘要前缀 3468c09335c7、integrity_check、任务与请求标识、远端 ID、配置和保留标记摘要一致。特意在清理运行前停机，未还原快照、未重放生成。未执行真实桌面 Host 升级。

## 5.3 全仓验证

- 原取证报告的完整脱敏 GET 再次在内存 SQLite 中通过 .venv/Scripts/python.exe -B -I -X utf8 - 回放，退出 0。自动轮询、模拟历史异常后显式刷新均得到 FAILURE / failed、PROVIDER_INPUT_IMAGE_REJECTED、0 ¥、0 占位。无副本不建单，无下载，无变化重复刷新不推进版本。
- uv run --frozen ruff check . 和 uv run --frozen ruff format --check . 初次均退出 1，唯一阻塞为原有未跟踪的 scripts/hooks/guard_manual_write.py。经用户单独授权仅整理导入顺序与格式，复跑均退出 0，223 files already formatted。git diff --check 退出 0。
- uv build --out-dir .cache/failure-replay/dist、uv run --frozen zhenzhen-seedance-video --version、openspec validate fix-provider-failure-response-handling --type change --strict 均退出 0。入口仍为 0.1.0.dev4，本地候选未发布。用 tarfile/zipfile 比较两个包的 Python 文件与本地来源，核对源码包内手册与相关使用说明，未发现测试库、日志、真实 .env 或现场报告，退出 0。
- 手册补充只涉及第 5 节历史查询异常，已核对示例调用及费用、清理和回滚语义。PowerShell Parser 校验 5 个代码块，json、tomllib 和 OpenSpec 所带 yaml 解析三种 Host 示例，核对十节结构、服务名、入口和本地发布标签 SHA，均退出 0。未执行手册命令。仓库尚无 scripts/check_manual.py 及新版手册规范提到的 upgrade.ps1 / rollback.ps1，既有标签切换章节与新维护工具要求的差异不在本修复内，未宣称整本手册或正式升级工具验收通过。

- uv run --frozen pytest -p no:cacheprovider --basetemp .cache/failure-replay/full -q --tb=short 首轮退出 1，726 passed、1 failed（701.72 秒）。test_default_provider_composition_upload_delivery_and_restart 在首次派发后无远端 ID，仅有合成上传请求，尚未进入生成查询。原样复跑 tests/test_production_entry.py tests/test_failure_recovery.py（目录 entry-recheck）退出 0，37 passed。
- 只读核对首轮隔离库，上传已 ready，上传起止时间相同，任务仍 preparing，未创建生成意图。以该库调用 UploadService.guard，原始秒数比持久化时间小一个浮点步长（约 0.238 微秒），二者序列化结果相同，仍可复现 UPLOAD_CLOCK_ROLLBACK，等值及稍后时间通过。证实存在精度边界，首轮未记录原始时钟值，不能断言这是首轮失败的唯一原因。

## 5.4 上传时钟精度补充修复

经授权补充 proposal、调度规范、design 与 tasks 后，严格校验退出 0。固定时钟为向下相邻的浮点秒，与落库时间同一微秒。修改前 uv run --frozen pytest -p no:cacheprovider --basetemp .cache/failure-replay/clock-red -q tests/test_upload_service.py -k microsecond --tb=short 退出 1，派发、复用、退避资格三项均稳定失败，真实回退一微秒的保护通过。仅统一 started_at 的回拨比较精度后，改用 clock-green 目录执行 tests/test_upload_service.py tests/test_production_entry.py，退出 0，24 passed，覆盖原失败用例、过期、预算、重启及真实回退。全仓 Ruff 检查及格式检查均再次通过。

同一首轮库重测 guard，前移 0.238 微秒仍在同一存储微秒内时通过，前移 1 微秒被拒。更新候选目录中的 upload_service.py，在新隔离状态 round2 重做 5.2 三段演练，退出 0，结果一致。

## 5.3 最终复验

- uv run --frozen pytest -p no:cacheprovider --basetemp .cache/failure-replay/final -q --tb=short 退出 0，731 passed，691.25 秒。首轮失败的默认入口用例通过，隔离库确认一次合成上传、一次生成提交、重启后查询与主视频交付，仍保留 ARTIFACT_SET_UNVERIFIED。
- 修复后的 uv run --frozen ruff check .、uv run --frozen ruff format --check .（223 文件）、uv build --out-dir .cache/failure-replay/dist-final、uv run --frozen zhenzhen-seedance-video --version（0.1.0.dev4）、openspec validate fix-provider-failure-response-handling --type change --strict、git diff --check 均退出 0。重验构建包内容及文档检查通过。以下仅为本机构建摘要，非已发布资产。
  - sdist SHA-256 为 5a26beef95adc53897168e307af9d7f794d6fcf889ab3cb7b23093aada5d5d2b
  - wheel SHA-256 为 378beed7872e503132fc53978c2f3d7925273cd81e12b54cd414dd79c6761240

| 增量规范 | 对应证据 | 仍未核实 |
| --- | --- | --- |
| provider-api-contracts | 第 1、2 组及完整事后 GET 回放，身份、失败终态、引用隔离和费用 | 其他失败变体、不同模型拒绝码、退款到账、403 具体原因及完整产物集合 |
| task-scheduling-recovery | 第 3、5 组，原任务单次刷新、跨进程、回滚、并发、故障保护、上传时钟 | 真实供应商终态稳定性及历史任务逐条结果 |
| agent-task-observability | 第 4 组及 5.1，查询投影、筛选、等待、费用、诊断脱敏与轮转 | 实际桌面 Host 展示 |

未调用真实供应商、未改实际 Host 配置、未同步业务主规范、未归档或发布。

### 收尾

清理前后匹配进程均为 0，git worktree list 仅本工作区。核对 .cache/failure-replay 绝对路径及 1312 个目录内符号链接，越界 0。先移除链接，再复扫无重解析点后删除专用目录。复核目录不存在，独立运行环境、测试状态、演练副本和构建包均已移除，无本任务遗留。已更新[资源清单](../../../../docs/test-resource-register.json)。

## 2026-12-16 归档前复核

使用 openspec-verify-change 对照 proposal、三份增量规范、design 和 tasks。复核前 23/23 项已勾选。共 5 项修改、3 项新增、38 个场景，无删除或重命名。8 项需求均有实现及测试依据，但合成反例暴露了嵌套回执关联、历史任务刷新和实扣记录的边界缺口。新增 6.1、6.2，暂缓归档。

| 范围 | 实现与覆盖 | 复核结果 |
| --- | --- | --- |
| 供应商契约，2 项 10 个场景 | provider_response、compatibility_adapter、test_provider_response、test_compatibility_adapter、test_artifacts | 现场失败、既有状态、样片、尾帧和费用片段有覆盖。反向状态冲突及非失败分支的内层身份检查见 6.1 |
| 调度恢复，3 项 15 个场景 | scheduler、task_state、cleanup_rules、upload_service、test_failure_recovery、test_scheduler、test_upload_service | 正常结案、重放、事务回滚、并发、清理与时钟边界有覆盖。历史刷新可误采纳矛盾回执，见 6.1 |
| 可观察性，3 项 13 个场景 | queries、tools、diagnostics、query_diagnostics、charges、test_charges、test_failure_protocol | 业务码、费用、脱敏、反查与跨客户端读取有覆盖。数值解析异常见 6.2 |

本轮离线运行下列命令，退出 0，264 passed，29.82 秒。731 项全量通过及构建为上轮 5.3 记录，本轮未重跑全仓或重建包。

```powershell
uv run --frozen pytest -p no:cacheprovider --basetemp .cache/failure-replay/verify -q --tb=short tests/test_failure_recovery.py tests/test_charges.py tests/test_compatibility_adapter.py tests/test_provider_response.py tests/test_task_state.py tests/test_scheduler.py tests/test_diagnostics.py tests/test_upload_service.py tests/test_production_entry.py tests/test_failure_protocol.py tests/test_cleanup.py
```

另以 .venv/Scripts/python.exe -B -I -X utf8 - 执行内存 SQLite 回放，使用 CompatibilityAdapter、Scheduler 和仅允许合成 GET 的传输。先写入 50% 的可信进度。显式刷新模拟历史 QUERY_RESPONSE_INVALID，自动轮询使用 Lifecycle.run 并以空操作替代实际派发、下载和清理。观察脚本均退出 0，以下反例仍属验收失败。

- 对照组使用现场事后脱敏 GET，两条路径均归为 settled / failed，实扣 0 ¥，占位为 0，无下载。
- 6.1 只将外层状态改为 SUCCESS 并提供示例 HTTPS 结果地址，保留内层 failed，或将内层改为 succeeded 但 ID 错配。两条路径均错误进入 succeeded / downloading、采纳费用并释放占位。显式刷新 IN_PROGRESS 配合内层 failed 也将进度更新为 100%。provider_response.py 第 151 行起只在 FAILURE 分支检查内层矛盾，违反调度规范的「历史任务仍无法核实」场景。
- 6.2 将失败金额替换为 JSON 数字 `1e999999999999999999999`。provider_response.py 第 118 行的 Decimal 转换抛出 InvalidOperation，显式刷新异常退出。后台异常经 scheduler.py 第 445 行附近的查询处理传播至 lifecycle.py 第 113 行，调度循环退出，任务仍为 running / tracking，占位为 1，无查询诊断。普通零值 `0.0` 显示为 `"0.0"`，与设计约定的 `"0"` 不同。

文档建议：docs/compatibility-adapter.md 第 3、25 行仍有早期生产入口未接线的描述，建议标明历史阶段并与 runtime.py 现行 provider 入口对齐。未发现新增模块的命名或组织偏差。合成反例不代表供应商实际返回过这些变体。未调用真实供应商、未改 Host 配置、未同步主规范或归档。

本轮 uv run --frozen ruff check .、uv run --frozen ruff format --check .（223 文件）、git diff --check 和 openspec validate fix-provider-failure-response-handling --type change --strict 均退出 0。补记任务后 apply 进度为 23/25。沿用资源清单中已登记且开测前不存在的 .cache/failure-replay，复核 151 个符号链接均指向 verify 子目录内的测试目标。移除链接并复扫无重解析点后清理目录，复查目录不存在、匹配进程为 0，仅原工作区，清单中的已清理状态与磁盘一致。

## 2026-12-16 修复后复核与主规范同步

基线仍为 v0.1.0.dev4，本地候选使用隔离 SQLite、合成 GET/POST 与占位配置。未访问供应商、实际 Host 或用户任务库。开测前复扫，仅原工作区，登记目录不存在，无匹配进程。复用 .cache/failure-replay，分轮使用独立子目录保留对照至复核结束。

### 6.1 内层关联

- 运行下方命令中的四个模块 test_provider_response、test_failure_recovery、test_compatibility_adapter、test_charges，保留相同参数。red61 追加 -k "inconsistent_nested_observation or optional_inner_evidence"，退出 1，14 项反例失败、6 项缺省兼容通过。共用身份和状态校验后 green61 退出 1，178 通过，两个自动轮询用例尚未产生查询诊断。隔离夹具显式清空查询预算的下次执行时间，确定查询已到期。green61b 退出 0，180 通过。
- 自动轮询和显式刷新均验证外层非失败但内层 failed、ID 或模型错配。拒绝采纳时保留 50% 及观测时间、槽位和托管副本，无费用及产物写入，字段诊断可以反查。已观察的成功、处理中、NOT_START、可缺省字段和严格失败封装均通过。

### 6.2 数值错误隔离

- 相同四个模块 red62 追加 -k extreme，退出 1，9 项失败。green62 退出 0，189 通过。再补充扁平进度大整数和非标准非有限数边界，green62b 退出 0，193 通过。校验正负极端指数、部分异常及其他字段同时越界、精确小数、不同形式的零和已确认费用保留。首条任务异常后同一调度器可以派发下一条独立合成任务。
- 以 .venv/Scripts/python.exe -B -I -X utf8 - 重放上轮 Lifecycle.run 内存实验，退出 0。仅金额越界时为 failed / settled、占位 0、费用 invalid。内层状态或 ID 矛盾时为 running / tracking、保留 1 个占位和 QUERY_RESPONSE_INVALID。现场对照组仍正常结案。四种情况下循环均运行到测试主动截止，未再出现 InvalidOperation。

### openspec-verify-change 复核

原 23 项及补充的 6.1、6.2 共 25/25 完成。8/8 项需求均有实现与验证依据。按上轮映射逐一复核供应商契约 11 个场景、调度恢复 15 个场景、可观察性 14 个场景，共 40 个。新增检查入口为 provider_response._checked_inner、_decode_json 和 diagnostics 的受限原因表。已更正 docs/compatibility-adapter.md 中早期生产入口描述。复核范围内无未解决阻塞或警告。

```powershell
uv run --frozen pytest -p no:cacheprovider --basetemp .cache/failure-replay/review -q --tb=short tests/test_failure_recovery.py tests/test_failure_protocol.py tests/test_provider_response.py tests/test_compatibility_adapter.py tests/test_charges.py tests/test_scheduler.py tests/test_task_state.py tests/test_artifacts.py tests/test_cleanup.py tests/test_lifecycle.py tests/test_diagnostics.py tests/test_tools.py tests/test_upload_service.py tests/test_production_entry.py tests/test_main_video_delivery.py
```

本轮 15 个模块共 379 passed，88.53 秒，退出 0。含跨客户端 stdio、故障回滚、重启、上传时钟、费用和诊断。全仓 731 项为补充修复前的历史结果，本轮未重复全仓、旧版升级演练或实际 Host 验收。

uv run --frozen ruff check .、uv run --frozen ruff format --check .（223 文件）、uv run --frozen zhenzhen-seedance-video --version（0.1.0.dev4）、uv build --out-dir .cache/failure-replay/build、git diff --check 以及变更严格校验均退出 0。源码包和 wheel 内 43 份 Python 文件与工作区逐字节一致。检查 13 份 Markdown 的语法、链接与秘密模式，解析两份 JSON，退出 0。未验证其他模型错误码含义、国际版 HTTP 403 具体原因、退款到账、历史任务逐条结果或完整产物集合。

按用户选择同步 agent-task-observability、provider-api-contracts、task-scheduling-recovery 三份现有主规范。新增 3 项、修改 5 项，无删除或重命名。核对标题、Purpose、其他需求与原有场景保留。openspec validate --specs 退出 0，13 项通过。重新比较全部 8 个需求块无剩余差异。
清理前后复扫无本任务进程，只有原工作区。核对 511 个符号链接均在各自隔离子目录内，先移除链接再复查无重解析点，随后删除专用目录。复扫 .cache/failure-replay 不存在，资源清单已更新。

已归档至 openspec/changes/archive/2026-12-16-fix-provider-failure-response-handling，保留 .openspec.yaml 和全部规划文件。
