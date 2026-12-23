# Verification Report: fix-maintenance-upgrade-compatibility

2026-12-23，Windows 本地工作树基线 `ee55800`，下一版开发实现。已发布 v0.1.4 的维护包和标签保持原样。以下为本地验证，未对成员的真实数据库操作。

| 复核项 | 结果 | 核对依据 |
| --- | --- | --- |
| 完整性 | 10 项任务，3 份增量规范，7 条要求，22 个场景 | proposal、specs、design、tasks 及本地实现逐项比对 |
| 正确性 | 历史提醒和实际阻断分开，升级后可生成并交付 | 混合库、停机与锁、恢复、调度、失败回执、代理和手册隔离用例 |
| 一致性 | 沿用 L3 快照、工具锁、原清单及调度事务 | 首次接续前保持原库，未新增远端查询、强制清库或系统审计 |

## 实施与证据

- 1.1–1.3。`maintenance_state.py:78`、`:194`、`:213` 和两路 CLI 将历史计数与准入分开，私有副本包含 WAL。独占权、接收中写入、库完整性、文件占用、路径、备份复验与漂移仍受保护。诊断不替代执行时重查。`test_admission_and_errors`、既有维护测试覆盖真实读库、错误映射、未知异常脱敏、发行身份及未完成恢复。
- 2.1–2.3、4.1。`maintenance.py:428`、`package_transfer.py:514` 在切换核对后写入实例、任务版本和意图标识，原版恢复撤销。`lifecycle.py:29` 在派发前事务处理，`cleanup_rules.py:7`、`cleanup.py:131` 分别阻止新建和执行隔离任务的清理。保留原远端状态和费用，不代表取消或退款。普通重启及新提交未知仍按原规则保留占位。
- `tests/test_upgrade_compatibility.py:78` 按问题报告构造 729 条含已就绪文件的成功记录、48 条已放弃、27 条待处理持槽及 1 条已结清任务。6 条意图含同一任务多条和孤立记录。Git 布局与包路径检查、快照备份回读均通过。首次接续后仍有 805 条任务，75 条历史隔离，旧待清理素材保留。重复提供原标记未产生第二批隔离事件。合成提交、查询、本地 HTTP 下载和复制内容通过，重复请求键返回原任务，安全队列继续执行。
- `tests/test_upgrade_compatibility.py:275` 和 `tests/test_application_maintenance.py` 的 history 分支分别用实际本地 Git 提交切换、包目录切换验证未新增业务时的原版离线回滚。检查原提交或目录身份、配置、库、产物内容和权限。发行服务、依赖准备和协议探针使用夹具。启动写入后仍遵守原有数据漂移保护，不能直接覆盖新数据。
- 3.1。`maintenance_release.py:29`、`bootstrap.py:32` 分别处理 Git 与独立发行下载。模拟会话优先、官方地址代理、旁路、拒绝不支持的隧道配置及三段失败。保留证书、重定向和来源限制。未定位现场超时唯一成因。
- 3.2。`MANUAL.md` 纳入已有核验块、固定脚本、独立链接、连续升级和外部停机步骤，区分 v0.1.4 与后续修复。`git cat-file -s v0.1.4:maintenance/src/seedance_maintenance/bootstrap.py` 得 17942，校验器按发布版长度检查，不随开发脚本漂移。手册交付、本地副本和停机测试见 `tests/test_manual_deployment.py`。

## 本地检查与限制

使用现有隔离 Python 环境显式指定本工作树的 src、maintenance/src 和 scripts，禁用外网依赖下载与 pytest 缓存。各次 pytest 均使用独立 basetemp，以下批次有交集，不相加。

1. 首轮维护、生命周期及手册 353 通过、5 失败。更新两处历史拒绝预期和两处发布脚本长度误判。另有 `test_rehearsed_environment[interrupted-git]` 在目录改名时遇到 WinError 5，原用例在以下两批复跑通过。未改变离线重建逻辑，保留偶发风险。新增混合用例首次夹具别名错误已修正。
2. `test_upgrade_compatibility`、`test_application_maintenance`、`test_lifecycle`、`test_scheduler`、`test_cleanup`、`test_standalone_maintenance` 及 `test_manual*.py` 共 407 通过。排除首轮通过的 16 个耗时恢复用例（resume_same_rollback、resume_unknown_environment、resume_partial_distribution_set）。
3. 代理、数据准入、混合库和包恢复等定向 49 通过。补充实际本地 Git 切换后 `test_upgrade_compatibility.py` 全部 8 通过。`test_upload_service.py` 与 `test_failure_recovery.py` 70 通过，覆盖时钟精度、失败终态、保护及重启。
4. 全仓 Ruff check、format --check（378 文件）、Pyright（显式解释器，0 错误 0 警告）、手册静态检查均通过。工作树无独立 .venv，使用父工作区已有环境。未执行全仓测试、正式构建、真实成员代理、供应商、Host 或发布验收。

归档前复核未发现阻断项。保留一项非阻断建议，后续版本发布演练留意 Windows 恢复目录偶发拒绝访问，失败时保留原清单复验。

OpenSpec 严格校验通过。已清理工作树内 .cache/upgradeCompatibility 的临时库、仓库、链接、备份和原始日志，复扫目录不存在。资源清单见 [test-resource-register.json](test-resource-register.json)。

## 归档核对（2026-12-23）

归档前四份产物均已完成，任务 10/10，变更严格校验通过。已同步 manual-writing（新增 1 条）、standalone-maintenance-cli（新增 2 条、修改 1 条）、task-scheduling-recovery（新增 1 条、修改 2 条）。逐条复核 7 条要求与增量一致，原有场景保留。全部 17 份主规范严格校验通过。

已将 [变更及任务](../openspec/changes/archive/2026-12-23-fix-maintenance-upgrade-compatibility/tasks.md) 归档，移动前后 7 个文件的相对路径及 SHA-256 一致，含 .openspec.yaml。此次仅核对文档与归档，沿用上文隔离测试结果，Windows 恢复目录偶发拒绝访问仍为非阻断风险。
