# Design

## Context

[提案](proposal.md)中的两个系列已在中央仓库本地快照中找到。本项目保留了同源的脱敏回执和账本，缺少从[长期索引](../../../../refs/api-contracts/README.md)到固定契约、案例及原件核验结果的路径。沿用[实测回流规范](../../../specs/api-evidence/spec.md)和[回流指南](../../../specs/api-evidence/guide.md)，本变更只补资料，不改变规范行为。

## Goals / Non-Goals

**目标**　仅检出本项目即可从模型或案例编号找到当时实测的组合、结果、费用和限制。归档后仍可离线复核，无需中央工作区、私有缓存或分发 ZIP。

**非目标**　不扩展[项目接口能力](../../../specs/provider-api-contracts/spec.md)，不补发请求、重新计费、修改解析器、增加 CI 作业或常驻同步工具。独立超分、公共上传和查询错误暂不建包。第 14 笔跨 Host 交付仅作旁证，不补造 HTTP 回执。

## Decisions

### 1. 固定来源，分别记录对照版本与实测版本

从 `api-endpoint-docs-maintenance` 的本地 Git 对象读取 `d7b2081b672a3dea8fffaff88a397e8da07b1df0`。这是核对时本地保存的 `origin/main`，不随分支移动，不代表已在线核实中央发布。取 `outputs/api-seedance-nz/videos/<系列>/` 下的指定文件，落到 `refs/api-contracts/api-seedance-nz/<系列>/`。

| 系列 | 契约 | 型号 | 案例 | 原响应引用 |
| --- | --- | ---: | ---: | ---: |
| `seedance-2.0-series` | OpenAPI 3.1.0，版本 1.1.0 | 18 | 7 | 21 |
| `seedance-2.5-series` | OpenAPI 3.1.0，版本 1.1.0 | 8 | 5 | 17 |

- 对照基线在长期索引记录中央仓库、完整提交、来源目录、版本、[提案](proposal.md)中的两份 OAS 摘要及下游改动范围。按 Git 对象原始字节计算 SHA-256，避免 Windows 检出换行影响结果。固定提交缺失或摘要不符时停止采用，不回退到工作区当前文件。
- 历史依据为模型规则 `seedance-contract-2026-11-13.1`、证据快照 `b55f394471baf9e0cb31c100ac4c558011d13054` 和各案例原日期。保留清单中 `contract_version_at_test`、`contract_revision_at_test` 的空值。对照版本不能倒填为实测版本。
- 中央 OAS 说明供应商声明，案例说明实际观察，项目主规范和预检决定开放范围。核对 26 个完整模型 ID，保留 8 个有成功证据、1 个仅有失败证据、17 个仅有文档依据的区分。兼容路径以 `POST /v1/video/generations` 和 `GET /v1/video/generations/{task_id}` 为准。OAS 另列的估价、定价及 `/v1/videos` 不自动开放。

### 2. 按中央编号复用，按历史批次登记

采用原有编号和小写文件名，如 `V-FAIL` 对应 `examples/v-fail.json`。每个案例对应一个历史任务。以系列和案例编号定位，用来源批次、原模型和阶段核实，避免不同批次的匿名任务 ID 相同而串联。通道保留 `apiSeedanceNz`，区域依完整模型 ID 区分。

下表每行对应变更记录中一个 `packages[]` 条目，`run` 取清单中来源的 `run_id`。同一批次涉及两个系列时分开登记。共 9 条登记、12 个唯一案例，日期沿用 2026 年原记录。

| 系列 | 来源批次 | 案例及日期 | 核对重点 |
| --- | --- | --- | --- |
| 2.0 | `live-observed` | V01，11-13 | 国内 Mini 文生，成功查询后停止，未下载 |
| 2.0 | `last-frame-observed` | V02，11-14 | 国内 Mini 请求尾帧，取回 MP4 和 JPEG，保留 PNG 标记与实际格式差异 |
| 2.0 | `generation-queue-observed` | V06，11-14 | 国内 Mini 单张 JPEG、adaptive，排队后按原 ID 查询 |
| 2.0 | `fast-multi-queue-observed` | V11、V12，11-14 | 国际 Fast 单图 adaptive，国内 Standard 图片加视频 1:1 |
| 2.0 | `optimization-queue-observed` | V13，11-14 | 国内 Mini 单次授权优化，不推断通用偏好或效果 |
| 2.0 | `failure-observed` | V-FAIL，12-16 | 国内 Fast 多模态，只留事后 GET，无提交体或下载 |
| 2.5 | `contracts-observed` | V04，11-14 | 国内独立文生样片，不关联后续成片 |
| 2.5 | `generation-queue-observed` | V07 → V08，11-14 | 国内文生样片与显式成片，分别结算 |
| 2.5 | `global-queue-observed` | V09 → V10，11-14 | 国际文生样片与显式成片，分别结算 |

普通成功案例和样片的历史组合为 4 秒、480p，成片为 `native1080p`、显式 MP4。两组样片关系按清单 `draft_case` 核对，不按占位 ID 推导。样片成功不证明普通模式、跨区复用或七天有效期边界。

### 3. 只适配导航，保留证据原文

两套包共 18 个文件。保持两份 `openapi.yaml`、两份 `manifest.yaml` 和 12 份案例 JSON 与来源 Git 内容一致。仅改两份 `VERIFIED-CONTRACT.md` 的外部引用和来源说明，并更新既有索引。相比复制整套中央资料，这样能复用本仓库已有证据，也不必维护第二套夹具。

| 引用位置 | 下游解析规则 |
| --- | --- |
| `refs/api-contracts/README.md` | 用 `api-seedance-nz/<系列>/` 下的相对链接分别指向契约、清单、实测结论。标明仅采用历史证据和对照基线 |
| 系列结论中的包内链接 | 保留 `openapi.yaml`、`manifest.yaml` 和 `examples/<小写编号>.json`，确保脚本可逐项找到 |
| 系列结论中的中央 `ref/.../index.json`、`contract.md` | 改为本项目 `../../README.md`、`../../../../docs/provider-contract-evidence.md` 等已跟踪来源，注明原始出处。模板和历史事实分列 |
| 系列结论中的终态链接 | 以清单 `evidence.path` 为准，从系列目录向上四级。如 V01 指向 `../../../../tests/fixtures/provider/live-observed/query-success-usage.json` |
| 清单 `evidence.path` 和案例 `evidence_file` | 均以项目根目录解析，保持原值。指向已跟踪的 `tests/fixtures/provider/`，不加 Markdown 的目录前缀 |

长期资料不依赖活动变更路径、未提交的独立手册、缓存或个人盘符。保留中央来源信息用于追溯，不将中央工作区的相对路径当成本地可用链接。

### 4. 以现有文件完成离线核验

- **结构与来源**　逐包核对文件集合、Git 模式、契约版本、模型清单、案例编号及双向引用。核对 38 份阶段引用实际存在，按清单比对 12 份终态夹具的 Git 字节摘要。用原夹具复核解析结果，中央节选只对照保留的字段，允许稳定匿名代号不同。
- **真实止点**　全部保留 `synthetic: false`、`request_source: not_captured` 和响应节选标记。历史组合摘要不能证明实际出站体、字段默认值或省略项。缺失 HTTP 状态码保持未知。上传、原件及复制结果引用已有专项验收，不从查询成功推造上传或下载事件。
- **状态与费用**　分别核对受理、任务终态、原件和结算。11 个成功案例按 `ledger_ordinal` 与[收费账本](../../../../docs/paid-test-ledger.json)逐笔核对模型与十进制金额，保留回执中的 `¥` 和中央汇总中的 `CNY`。V-FAIL 单独核对 `FAILURE`、内层 `failed`、字符串码 `"1501"` 和明确零实扣，无退款到账结论。失败时忽略 `result_url` 中的错误文字。完整集合、国际版 403 原因及未证实参数继续标为待核实。
- **脱敏与失败处理**　逐项排查凭据、签名、真实身份、任务号、私有文本、媒体与本机路径。缺证如实标注。若摘要、身份、终态或金额矛盾，或发现敏感信息，暂停受影响案例的采用，保留原件并报告差异，不静默删减案例、改写上游材料或重新提交任务。

### 5. 分开管理项目采用与中央回流

变更目录内的 `api-evidence.json` 使用 `mode: reuse`，填写结论、限制及上表的系列、基线、批次和案例。完成逐项脱敏复核后才填 `redaction_reviewed: true`。本轮默认 `feedback: pending`，责任人为项目维护者，`follow_up` 为 `backfill-seedance-api-evidence`，原因是仅核实了中央本地快照，待确认正式提交。

后续获准核对远端时，确认中央 `main` 包含对应提交和同一批案例，再将已核实条目标为 `incorporated`，写入可追溯的 40 位 `revision`。若有差异，保留待核实记录并列出差异，不重复发送案例。项目采用基线不会随回流状态自动升级。

## Risks / Trade-offs

- **中央快照可能落后** → 固定提交保证复核可重复。保留 `pending` 和跟踪信息即可完成本地补遗，不声称核实了最新中央版本。
- **检查脚本只覆盖部分结构和敏感模式** → 复用现有脚本，另按上节一次性核对摘要、链接与事实，不为本次补遗新增工具或门禁。

## Migration Plan

实施时先比对目标目录和来源，再按系列补齐资料。已有不同内容时保留现场。包内引用核对通过后更新长期索引，登记复用与验证记录。按回流指南在验收前运行 `acceptance`、归档前运行 `archive`，并执行 OpenSpec 严格校验。任一步失败即暂停相应阶段。获准归档后按同一编号再跑 `archive` 并复查长期链接。

如需撤回，仅撤销本次引入的资料和索引差异，保留既有夹具、账本、独立文档及并行修改。无需迁移数据库、重启服务或修改中央仓库。
