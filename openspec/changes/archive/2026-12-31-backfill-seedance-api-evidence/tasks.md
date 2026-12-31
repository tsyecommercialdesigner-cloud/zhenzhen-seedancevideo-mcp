# Tasks

## 1. 固定两个系列的对照基线

- [x] 1.1 只读核对中央本地提交 `d7b2081b672a3dea8fffaff88a397e8da07b1df0`。按 [proposal](proposal.md) 比对两份 OpenAPI 3.1.0 契约的版本 1.1.0、Git 原始字节 SHA-256 和 18 + 8 个完整模型 ID。缺少对象、摘要不符或目标已有冲突内容时停止并列出差异。
- [x] 1.2 从该提交的 `outputs/api-seedance-nz/videos/` 将 `seedance-2.0-series`、`seedance-2.5-series` 的契约与清单放入 `refs/api-contracts/api-seedance-nz/` 下的同名目录。核对四份文件的内容和 Git 模式，保留实测时契约版本及提交的空值，另记历史模型规则和项目证据快照。

## 2. 复用并核验 12 个历史案例

- [x] 2.1 按 [design](design.md) 的批次表原样采用 12 份 `examples/<小写编号>.json`。逐项核对清单、文件名、日期、来源、`apiSeedanceNz` 通道、型号与参数组合。确认 7 + 5 个唯一案例均保留 `synthetic: false`、`request_source: not_captured` 和响应节选范围，不补造请求或状态码。
- [x] 2.2 按项目根目录解析 `evidence_file` 和 `evidence.path`，确认 21 + 17 条阶段引用均指向现有夹具，12 份终态文件的 Git 字节摘要与清单一致。用原夹具离线复核提交和查询解析结果，按批次及阶段比对节选，避免按匿名任务号串联。
- [x] 2.3 核对 2.0 的 V01 止于成功查询、V02 实取 MP4 和 JPEG 尾帧且保留 PNG 标记差异、V06/V11/V12 的上传与主视频交付、V13 的单次优化授权。逐项标明原件及复制证据来源，不从查询成功推断已下载。
- [x] 2.4 核对 2.5 的独立样片 V04 和同区域 `draft_case` 关系 V07 → V08、V09 → V10。确认样片为 4 秒、480p，成片显式选择 MP4、`native1080p`，各自独立结算，普通文生和跨区复用仍未验证。
- [x] 2.5 按 `ledger_ordinal` 对照 `docs/paid-test-ledger.json`，逐笔核实 11 个成功案例的模型、十进制实扣及 ¥ 与 CNY 的对应关系。第 14 笔仅作跨 Host 交付旁证，不新增案例或费用记录。
- [x] 2.6 单独复核 V-FAIL 的事后 GET，确认外层 `FAILURE`、内层 `failed`、字符串码 `"1501"` 和明确零实扣。保留退款到账未知，不将 `result_url` 错误文字作为下载地址。身份、摘要、终态或费用冲突时暂停相应案例并记录差异，不重发请求。

## 3. 适配下游导航与长期索引

- [x] 3.1 仅调整两份 `VERIFIED-CONTRACT.md` 的外部链接和来源说明。保留包内链接，改用 `../../README.md` 和向上四级的项目文档、终态夹具路径。确认两包共 18 份文件，除这两份说明外其余 16 份与中央原文一致，清单与案例路径未改写。
- [x] 3.2 更新 `refs/api-contracts/README.md`，列明来源、提交、版本、摘要及下游差异。核对 8 个有成功证据、1 个仅有失败证据、17 个仅有文档依据的型号。从索引离线逐项查到契约、清单、结论、案例和原夹具，不依赖活动变更、中央工作区或未提交资料。
- [x] 3.3 在索引区分供应商声明、实测组合和项目开放范围。核对仅覆盖既有视频生成提交、查询及相关证据，完整产物集合、国际版 403 原因和未测参数边界仍待核实。确认未扩展服务端点，未改动夹具、账本或 CI。

## 4. 登记复用与回流状态

- [x] 4.1 逐项复核结论、清单和案例的脱敏情况，排查凭据、签名、身份、任务号、私有文本、媒体及本机路径。发现敏感信息时停止采用并报告，全部通过后才在变更目录的 `api-evidence.json` 标记 `redaction_reviewed: true`。
- [x] 4.2 按回流指南填写 `mode: reuse`、结论和限制。按系列与来源将清单的 `run_id` 写入 `run`，核对 9 个 `packages` 条目覆盖 12 个案例且无重复。逐条填 `feedback: pending`、项目维护者、跟踪编号 `backfill-seedance-api-evidence` 及仅核实中央本地快照的原因。

## 5. 分阶段离线检查

- [x] 5.1 验收前运行 `pwsh -NoProfile -File scripts/check-api-evidence.ps1 -Change backfill-seedance-api-evidence -Phase acceptance` 和 `openspec validate backfill-seedance-api-evidence --type change --strict --no-interactive`。两者均须退出 0，在变更验证记录中写明命令、结果、未覆盖范围和回流处置，失败则停止验收并修复复验。
- [x] 5.2 归档前单独运行 `pwsh -NoProfile -File scripts/check-api-evidence.ps1 -Change backfill-seedance-api-evidence -Phase archive`。确认所有待核实条目具备 `owner`、`follow_up` 和 `reason`，单独记录命令和退出结果，失败则停止归档并修复复验。

## Workflow follow-up

- 获准归档后，按同一编号重跑 `archive` 检查，复查长期索引到案例及夹具的链接，记录结果。
- 另获授权核对中央远端后，仅对已证实中央 `main` 收录同批案例的条目填写 `incorporated` 和 40 位 `revision`。差异继续跟踪，不重复发送，不自动变更项目基线。
