# Verification

## 2026-11-28 隔离验收

- Windows 本机，uv 0.12.9。运行 `uv run --frozen pytest -q tests/test_tools.py tests/test_scheduler.py tests/test_lifecycle.py tests/test_production_entry.py tests/test_admission.py tests/test_upload_service.py tests/test_protocol_probe.py tests/test_windows_integration.py --basetemp .cache/api-protection-apply/final`，124 项通过，耗时 130.48 秒，退出 0。
- 为任务与队列快照增加实际登记的合成素材和产物后，运行 `uv run --frozen pytest -q tests/test_tools.py -k 'preserves_tasks or legacy or overlapping' --basetemp .cache/api-protection-apply/fixtures`，5 项通过，退出 0。这是对变更后夹具的复查，数量不与主回归相加。
- 通过隔离 MCP 客户端验证保护范围、旧记录、分页、诊断和只读查询。正常核验只通过合成适配器查询原任务，失败保留保护。两种解除的任务库快照比较覆盖任务标识、原入队顺序、授权、预算、占位和素材、产物登记。
- 验证过期单条版本、预览后新增／更新／移除保护、同集合内容回归旧状态、并发解除、写入回执失败，以及重复操作标识与不同参数冲突。独立 Windows 后端重启测试模拟旧版写入，新保护获得新版本。常规旧请求返回冲突，应急旧请求只返回原回执。原结果不明任务仍占用原槽位，合成提交计数保持为 1。
- 生成提交意图的事务会重新检查匹配保护。合成调度测试确认原未提交且符合资格的任务依序派发，已提交、结果不明、待处理、取消或放弃的任务没有重发生成。应急工具本身不访问上游。
- `uv run --frozen ruff check .`、`uv run --frozen ruff format --check .`、`openspec validate add-api-protection-management --type change --strict` 和 `git diff --check` 均通过。本轮运行相关回归，未运行全仓测试。真实供应商修复效果及实际 Host 展示未验证，供应商完整产物集合仍待核实，历史探针偶发失败的根因未在本变更内调查。
- 验证后确认无匹配测试进程。核对并解除 210 个指向测试目录内的链接，删除专用测试目录并复扫确认不存在，已更新资源清单。

## 2026-11-28 OpenSpec 复核

读取 proposal、两项增量 specs、design 和 tasks，对照现有主规范的派发门禁及实现。复核前任务清单为 14/14，发现下述错误响应偏差后重新打开 2.3。

| 维度 | 结论 |
| --- | --- |
| 完整性 | 13/14 项已完成。两项增量规范共 7 条需求均找到实现。 |
| 正确性 | 6/7 条需求在本轮核对范围内一致。常规解除的并发错误响应部分不符合规范，保护本身仍有效。 |
| 一致性 | 现有 SQLite 门禁、旧记录迁移、原子回执、提交意图复核与设计一致。核验失败路径缺少返回前的版本复核。 |

### 需求与证据

| 需求 | 实现与证据 |
| --- | --- |
| 派发保护可查询 | `Protections.list`、接收门禁和 MCP Schema。隔离测试验证重叠范围、分页、旧记录、诊断及只读行为。 |
| 应急解除影响可预览 | `Protections.preview` 读取完整活跃集合并返回范围摘要。分页夹具验证总数完整，回执可与后来新增的保护区分。 |
| 可派发 FIFO 与保护 | 调度器和 `begin_submission` 同步检查匹配门禁。夹具验证新保护先落账时不会产生新的提交意图，其他可派发任务仍保留相对次序。 |
| 依据修复结果解除指定保护 | `Scheduler.verify_protection` 只查询绑定匹配的原任务并核对响应身份。测试验证适用依据、显式确认及核验失败保留保护。 |
| 保护解除可审计且防止过期操作 | `Protections.clear` 在事务内核对版本、删除指定标记并写回执。并发新保护在核验成功时返回冲突，在核验失败时存在下述偏差。 |
| 应急全量解除派发保护 | `Protections.emergency` 先读取持久化回执，再核对完整集合版本。覆盖预览后新增、更新、移除及集合恢复原样，覆盖回执落账失败回滚和同一操作标识的参数冲突。 |
| 解除保护保全任务和去重 | 两种解除前后比较任务、素材和产物快照。原任务 ID、请求标识、队列顺序、状态、授权、预算和占位保留。合成请求计数确认仅原本符合条件的未提交任务依序派发。 |

### 后端重启复核

- Windows 独立合成后端重启后，以已成功的旧请求重放。常规定向解除返回 `PROTECTION_VERSION_CONFLICT`，应急全量解除返回原回执。重启后建立的新保护继续有效，原结果不明任务可按原请求标识找回，状态及占位保持，合成生成提交总数仍为 1。
- 用临时 MCP 测试补测从未执行的旧确认。记录活跃保护版本及集合预览，等待独立后端正常退出，更新持久化保护，再启动新后端。常规请求返回 `PROTECTION_VERSION_CONFLICT` 及当前记录，应急请求返回 `PROTECTION_PREVIEW_EXPIRED`。新保护保持，未产生供应商请求。

### 发现的问题

- **WARNING · 2.3**。两个隔离 MCP 客户端复现了并发偏差。第一端发起服务核验并等待合成查询，等待期间同范围写入新保护版本，再让查询失败。新版本仍在活跃列表中，但 `protections.py:282` 直接传播 `PROTECTION_VERIFICATION_FAILED`，没有进入随后的版本复核。规范要求此时返回 `PROTECTION_VERSION_CONFLICT` 及当前记录。修复应在核验失败后只读复核精确记录，版本已替换时返回冲突，未替换时保留核验错误，并覆盖两个分支。

### 本轮实际命令与范围

- `uv run --frozen pytest -q tests/test_tools.py tests/test_scheduler.py tests/test_windows_integration.py tests/test_protection_verify_probe.py -k 'protection or emergency or fifo or unexecuted_confirmations or conflict_takes_precedence' --basetemp .cache/api-protect-verify/tests`。22 通过、1 失败、48 未选中，49.14 秒，退出 1。唯一失败为上面的并发响应断言。临时测试文件已清理，复现步骤保留在本记录。
- `uv run --frozen ruff check .`、`uv run --frozen ruff format --check .`、`openspec validate add-api-protection-management --type change --strict`、`git diff --check` 均退出 0。
- 已核对并解除 13 个测试根目录内的链接，删除专用目录、临时探针及其字节码。复扫确认目录和探针均不存在，没有匹配的测试进程。资源清单已更新。
- 真实供应商修复效果、实际 Desktop Host 展示及全仓测试未在本轮验证。主规范尚未同步，本变更未归档。

## 2026-11-28 任务 2.3 修复回归

- 常规查询核验失败后，只读复核保护版本和已有回执。同范围出现新版本时返回 `PROTECTION_VERSION_CONFLICT` 及当前记录。版本未变时继续返回原 `PROTECTION_VERIFICATION_FAILED`。
- 参数化双 MCP 客户端用例覆盖查询成功及失败时的并发重触发，核对返回的当前记录与查询结果一致、新保护仍拒绝新提交、原任务快照相同，且没有合成生成提交。对未发生版本变化的核验失败，核对原错误和原保护均保留。
- 修复前单独运行 `uv run --frozen pytest -q 'tests/test_tools.py::test_verified_protection_occurrence_cannot_clear_newer_protection[query-failure]' --tb=short --basetemp .cache/api-protect-23/before`，复现错误码偏差，1 失败，退出 1。
- 修复后运行 `uv run --frozen pytest -q tests/test_tools.py tests/test_scheduler.py tests/test_windows_integration.py -k 'protection or emergency or fifo or verified' --basetemp .cache/api-protect-23/after`，25 通过、45 未选中，41.61 秒，退出 0。包含常规和应急解除的队列保全及后端重启重放用例。
- 另运行 `uv run --frozen pytest -q tests/test_tools.py::test_normal_clear_preserves_overlapping_gate_and_rolls_back_failed_receipt --basetemp .cache/api-protect-23/rollback`，1 通过，2.96 秒，退出 0。
- Ruff 检查与格式检查、OpenSpec 严格校验、`git diff --check` 均通过。任务 2.3 已关闭。真实供应商、实际 Desktop Host 和全仓测试未在本轮验证。主规范尚未同步，本变更未归档。
- 清理已核对的 16 个测试目录内链接并删除专用测试目录。复扫确认目录不存在、无匹配进程，已更新资源清单。

## 2026-11-28 OpenSpec 修复后复核

| 维度 | 结论 |
| --- | --- |
| 完整性 | OpenSpec 状态为 `all_done`，14/14 项完成。两项增量规范共 7 条需求均有对应实现。 |
| 正确性 | 任务 2.3 的两条失败响应路径、新保护继续生效、队列保全及重启重放均通过隔离回归。此前的并发错误响应警告已关闭。 |
| 一致性 | 查询仍在写事务外完成。核验失败后以只读事务复用范围、版本和回执检查。实际解除仍在原子事务内复核目标版本。符合规范的多 Host 并发场景和设计的安全续跑规则。 |

- 隔离双 MCP 客户端测试确认，同范围在核验期间产生新版本且合成查询失败时，返回 `PROTECTION_VERSION_CONFLICT`，`current` 与另一个客户端查询到的保护记录一致。新保护仍生效，新请求收到 `API_PROTECTED`，原任务快照相同，合成生成提交计数为零。
- 保护版本未变且合成查询失败时，返回原 `PROTECTION_VERIFICATION_FAILED`，原保护记录仍在。查询成功时的并发版本检查、重复解除回执、回执写入失败回滚和后端重启重放也通过。
- `uv run --frozen pytest -q tests/test_tools.py tests/test_scheduler.py tests/test_windows_integration.py -k 'protection or emergency or fifo or verified or normal_clear' --basetemp .cache/api-protect-reverify/tests`，26 通过、44 未选中，45.38 秒，退出 0。Ruff 检查、Ruff 格式检查、OpenSpec 严格校验及 `git diff --check` 均退出 0。
- 本轮未发现任务 2.3 的新增偏差。未运行全仓测试，也未验证实际 Desktop Host 或真实供应商。主规范未同步，变更未归档，未提交或推送。
- 核对并解除 15 个测试目录内链接后移除专用目录。复扫确认目录不存在、无匹配进程，已更新资源清单。

## 2026-11-28 全仓隔离回归与 Codex Desktop 验收

- Windows，CPython 3.12.14。运行 `uv run --frozen pytest --basetemp .cache/api-protect-desktop/tests -o cache_dir=.cache/api-protect-desktop/pytest-cache`，657 项通过，703.53 秒，退出 0。测试隔离配置、凭据和状态，供应商交互使用合成适配器及回环测试服务。
- Codex Desktop 26.1120.6357.0 只读验收通过。实际 Desktop 进程启动了临时 stdio 服务 `seedance-protection-acceptance`，使用独立状态和占位密钥。调用 `get_service_status({})` 返回 `phase=running`、`host_count=1`、`execution_mode=local`、`dispatch_allowed=false`、`storage_fault=false`。
- `list_api_protections({})` 返回两条预置保护。全局保护的合成状态为 401、阶段为提交，`seedance-video` API 保护的合成状态为 404、阶段为查询。不带参数调用 `emergency_clear_api_protections({})` 返回只读预览，计数为 2，其中全局和 API 各 1 条，未知原因数为 0。验收后独立 SQLite 只读复查仍有 2 条活跃保护，任务数为 0。
- 本次 Desktop 验收覆盖工具发现、服务状态、保护查询和应急预览。常规解除、应急执行、队列保全、任务 2.3 并发冲突及后端重启重放的证据来自隔离回归。Desktop 会话没有执行解除或提交任务。未调用真实供应商。
- 全仓测试目录与缓存已清理。核对并解除 396 个测试目录内链接，复扫确认无全仓测试进程及对应目录。
- 从 Codex 配置中移除临时 MCP 服务及 Desktop 为该服务生成的工具设置，复查 TOML 可解析且其余配置内容一致。仅停止了经进程链核实的隔离 stdio 前端，确认隔离后端和相关进程均退出后删除专用目录、状态、脚本和 DPAPI 加密备份。复扫无该配置项、临时配置文件、隔离目录或匹配进程，已更新资源清单。

## 2026-11-28 归档核对

- OpenSpec 识别到 4 项规划产物均已完成，任务为 14/14。`openspec validate add-api-protection-management --type change --strict` 通过。
- `agent-task-observability` 主规范新增保护查询与应急预览两条需求。`task-scheduling-recovery` 主规范修订 FIFO 保护解除场景，新增定向解除、审计与版本冲突、应急全量解除、任务保全和去重四条需求。两项主规范与增量逐条比对一致，保留原 Purpose 和其余需求。`openspec validate --specs --strict` 通过，11 项主规范无失败。
- 本轮执行规范与文档校验，运行结果沿用上节记录的 657 项全仓隔离测试和 Codex Desktop 只读验收。未发起供应商请求。

## v0.1.0.dev4 发布前本地检查

- `uv lock --check --offline`、`uv sync --frozen --offline`、Ruff 检查和格式检查、OpenSpec 主规范严格校验均通过。入口版本为 `0.1.0.dev4`。
- `uv build --offline --out-dir .cache/release-dev4-local/dist` 通过。源码包中的手册与发布候选一致，源码包和 wheel 均包含保护管理模块。隔离本地协议探针返回 26 个工具，未调用真实供应商。
- 构建和探针资源已清理并复扫。远端候选 CI 和正式发行包验收待确认。
