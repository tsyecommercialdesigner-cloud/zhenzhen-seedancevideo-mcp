# Seedance 历史证据补遗验证

2026-12-31 在本项目 `dev` 的 `75ca735` 工作区离线核对。以下日期、调用、交付和实扣均来自历史资料。本次未请求供应商、取回媒体、产生费用或向中央仓库发送资料。

## 1. 基线与适用范围

只读使用 [proposal](proposal.md) 指定的中央提交 `d7b2081b672a3dea8fffaff88a397e8da07b1df0`。两个系列均为 OpenAPI 3.1.0、契约版本 1.1.0。按 Git 原始字节计算的两份 SHA-256 与提案逐字一致。各来源保留模型规则 `seedance-contract-2026-11-13.1` 和证据快照 `b55f394471baf9e0cb31c100ac4c558011d13054`，实测当时的 OAS 版本、提交仍为空。

首次比对把清单总数与项目开放数直接比较，2.5 得到 15 与 8。改为完整枚举两份 OAS 的型号，分别与清单及项目 `VIDEO_MODELS` 作集合比较，核对通过。中央 2.0 的 18 个型号均在项目中，2.5 仅 8 个 Standard 在项目中。多出的 6 个 Flash 与 1 个 lowprice 均无案例，保留中央原文，不计入项目 26 个型号。

## 2. 回放与交付核对

在项目虚拟环境内用一次性 Python 检查读取本地 Git 对象、YAML、JSON 和账本。12 个案例的来源、日期、通道、型号、组合、文件名均与 [design](design.md) 的批次表及清单相符。38 条阶段引用（21 + 17）对应的夹具在项目证据快照和当前 HEAD 的字节一致，工作区忽略检出换行后也一致。12 个终态 SHA-256 均与清单匹配。

逐条把原夹具传入 `provider_response.decode_response`，按同一案例的原始脱敏标识核对任务及型号，逐字段对照节选，允许案例重编码标识与占位 URL。解析得到 11 次 queued、4 次 NOT_START、11 次 IN_PROGRESS、11 次 SUCCESS、1 次 FAILURE。这里只统计保留的阶段，重复轮询不计新案例。另运行 `uv run --frozen --no-sync pytest tests/test_provider_response.py -q -p no:cacheprovider --basetemp=.cache/test-runs/backfill-seedance-api-evidence`，89 项通过，退出 0。

| 案例 | 项目内证据（仓库相对路径） | 核对结果 |
| --- | --- | --- |
| V01 | `tests/fixtures/provider/live-observed/README.md` | 成功查询后未下载 |
| V02 | `tests/fixtures/provider/last-frame-observed/`、`docs/provider-contract-evidence.md` | 取得 MP4 与 JPEG，尾帧 URL 后缀和输出标记为 PNG，未据此改写文件格式 |
| V04 | `tests/fixtures/provider/contracts-observed/`、`docs/provider-contract-evidence.md` | 独立国内样片，实际取得 MP4，未计为 V08 的来源 |
| V06、V07 → V08 | `docs/generation-queue-acceptance.md` | 单 JPEG 图生上传，排队后按原任务继续查询。国内样片另行显式转成片，三份主视频均下载和复制 |
| V09 → V10 | `docs/global-queue-acceptance.md` | 国际样片关联同区域成片，两份主视频均下载和复制 |
| V11、V12 | `docs/fast-multi-queue-acceptance.md` | 国际 Fast 单图与国内 Standard 图加视频，合计三次上传，两个主视频均下载和复制 |
| V13 | `docs/optimization-queue-acceptance.md` | 单次授权优化，主视频下载和复制，未改变长期偏好 |
| V-FAIL | `tests/fixtures/provider/failure-observed/query-failure.json` | 只有事后查询。外层 code 为 success，任务 FAILURE，内层 failed，字符串码 `"1501"` 映射为 `PROVIDER_INPUT_IMAGE_REJECTED`，解析结果无视频地址 |

两组 `draft_case` 对应国内 V07 和国际 V09。样片均为 4 秒、480p，成片显式选择 native1080p、MP4。样片与成片分开核算。按 `ledger_ordinal` 将 11 个成功终态的外层 usage、案例汇总及解析结果与 `docs/paid-test-ledger.json` 第 1、2、4、6–13 笔逐笔核对，模型、十进制金额一致，合计 **45.270240 元**。回执及账本记 ¥，案例汇总记 CNY。该小计不含独立超分和第 14 笔跨 Host 交付。V-FAIL 明确实扣 0，退款到账未知。

全部案例仅保留响应节选，未捕获出站体。V01、V02、V04 的节选带 HTTP 状态码，其余维持未知。未验证完整产物集合、国际版 403 原因、2.5 普通文生、跨区复用、有效期及其他未测参数边界。

另用已有的 JSON Schema 2020-12 校验器按方法、路径读取两份 OAS 中的响应结构，38 条节选均符合相应结构。10 条有 HTTP 200 记录，另外 28 条只对照响应体，不推定 HTTP 状态。未根据节选推断完整 HTTP 交换或缺失参数。

## 3. 下游资料与回流登记

两包共 18 份文件，来源 Git 模式均为 `100644`。两份契约、两份清单和 12 个 JSON 与来源逐字节相同。两份实测说明仅调整导航、出处和终态路径。项目索引和两份说明共 52 条本地链接均可解析，目标均为包内文件或已有版本控制资料。按清单的型号与案例对应关系核对，项目内为 8 个成功覆盖型号、1 个仅失败型号和 17 个仅文档型号。未修改服务、夹具、账本、CI 或主规范。

逐项检查实测说明、清单及案例，案例标识为对应编号的代号，媒体链接仅用 `example.invalid`。未见真实身份、凭据、签名、任务号、私有文本、媒体或本机路径。OAS 认证示例引用环境变量。按系列和来源在 [复用记录](api-evidence.json) 登记 9 组、12 个唯一案例。均为 `pending`，项目维护者通过 `backfill-seedance-api-evidence` 跟踪。中央远端未核实，未登记正式收录。

## 4. 离线检查与资源清单

| 命令 | 实际结果 |
| --- | --- |
| `pwsh -NoProfile -File scripts/check-api-evidence.ps1 -Change backfill-seedance-api-evidence -Phase acceptance` | 首轮退出 1，误填了整个 provider 对象。重新打开 4.2，改取清单的 provider.id 字符串，复跑退出 0，`acceptance OK (reuse, 12 cases)` |
| `openspec validate backfill-seedance-api-evidence --type change --strict --no-interactive` | 退出 0。仅补资料，按声明跳过规范增量 |
| `pwsh -NoProfile -File scripts/check-api-evidence.ps1 -Change backfill-seedance-api-evidence -Phase archive` | 退出 0，`archive OK (reuse, 12 cases)`。9 组均有责任人、跟踪编号及原因。仅完成归档前检查，未执行归档 |

本次变更使用既有虚拟环境和只读中央本地快照。专用目录 `.cache/test-runs/backfill-seedance-api-evidence` 由本次 Agent 用于上述项目版本的 pytest 隔离测试，运行前不存在。记录结果后核对 30 个 pytest 临时链接均指向目录内，移除链接及该目录，复扫确认已释放。无新增工作树、安装、下载包或配置。保留项目长期证据、原有两份独立文档及共享环境。

## 5. 归档前复核（2026-12-31）

**可以归档。** 本次按 `openspec-verify-change` 对照 [任务清单](tasks.md) 和 [设计](design.md) 复核，未发现阻断项或警告，有 1 项归档时的链接维护建议。未移动变更目录。

| 维度 | 复核结果 |
| --- | --- |
| 完整性 | OpenSpec 返回 15/15，逐项核对了两包 18 份文件、长期索引和变更内登记。按 `skip_specs: true`，规范增量覆盖、增量需求映射与场景检查不适用，无主规范同步项。 |
| 正确性 | 重算两份契约摘要，核对 16 份原文与中央固定提交逐字节相同。按批次回放 38 条原夹具并对照节选，12 个终态摘要、案例对应型号、日期、样片关系和费用一致。11 个成功任务小计 45.270240 元，另 1 个失败任务实扣 0，无下载地址。 |
| 一致性 | 设计表中的 18 + 8 是项目开放数。中央 2.5 多出的 7 个型号未纳入项目统计。两份实测说明仅适配来源及导航。长期索引与两份说明的 52 条链接逐条核对路径大小写及目标，均不依赖活动变更目录。既有夹具、账本、业务代码及 CI 无变更。 |

**9 组 pending 不阻碍归档。** 按 `openspec/specs/api-evidence/spec.md:20–25` 和 `openspec/specs/api-evidence/guide.md:45–50`，待反馈可保留。逐组核对 [登记](api-evidence.json) 的系列、基线、来源 run_id 和案例集合，2.0 六组、2.5 三组，12 个编号各出现一次。均有项目维护者、跟踪编号和待核对中央正式提交的原因。后续仅在获准且核实中央 main 收录相同案例后，才改为 `incorporated` 并登记 40 位提交。未核实远端，未发送资料。

本次按第 4 节原命令依次重跑 acceptance、OpenSpec 严格校验和 archive 检查，均退出 0，两次脚本均报告 `reuse, 12 cases`。`git diff --check` 退出 0。第 2 节的 89 项测试为实施阶段记录，本轮直接离线回放，未重复运行 pytest。无新增临时资源、真实调用或 Git 提交。

**归档建议**　按归档目录多一层静态推演，若原样移动，`proposal.md:5,36` 的 2 处和 `design.md:5,11,66` 的 5 处跨目录相对链接会少一级 `../`。当前链接有效。获准归档时按实际路径调整这 7 处，复查归档文档和长期索引，再按同一变更编号重跑 archive 检查。

## 6. 归档与复查（2026-12-31）

已将本变更的 6 个文件（含 `.openspec.yaml`）移入 `openspec/changes/archive/2026-12-31-backfill-seedance-api-evidence/`。移动前确认 15/15 项完成，按第 4 节命令重跑 acceptance、OpenSpec 严格校验及 archive 检查，均退出 0。无规范增量，未改动主规范。移动后 `openspec list --json` 返回空的活动变更列表。

- 第 5 节的链接建议已处理。修正 proposal 中 2 处、design 中 5 处跨目录相对链接，逐条核对解析目标与移动前一致。归档内 4 份 Markdown 的 17 条链接均有效。
- 复查 `refs/api-contracts/README.md` 和两份实测说明，52 条本地链接均可解析，且不依赖活动变更目录。两份契约摘要与索引相符，12 个案例均能定位到原终态，38 条阶段引用（21 + 17）均指向已跟踪的项目夹具。
- 从项目根目录重跑 `pwsh -NoProfile -File scripts/check-api-evidence.ps1 -Change backfill-seedance-api-evidence -Phase archive`，自动定位归档目录，退出 0，输出 `archive OK (reuse, 12 cases)`。
- `api-evidence.json` 归档前后 SHA-256 均为 `d6bdd80eba604065a3e78eaaebcc4b954a7bdb58620c93083597e12a785735a3`。9 组均保留 `pending` 及原责任人、跟踪编号和原因。中央远端收录仍待另行核实。本次未调用供应商或跨仓发送资料，无新增临时资源。
