# Seedance 2.5 视频实测

[返回项目契约索引](../../README.md) · [历史验收](../../../../docs/provider-contract-evidence.md) · [对照契约](openapi.yaml)

本页来源为中央仓库 `api-endpoint-docs-maintenance` 的 `outputs/api-seedance-nz/videos/seedance-2.5-series/VERIFIED-CONTRACT.md`，固定提交与摘要见项目索引。原始证据来自本项目，终态链接指向已脱敏的本地夹具。来源、通道别名、终态文件 Git 内容摘要与阶段预期见[清单](manifest.yaml)。证据快照不等于当时契约版本。

| 案例 | 验证日期 | 型号 | 观察范围 | 实扣 CNY | 原始脱敏夹具 |
|---|---|---|---|---:|---|
| [V04](examples/v04.json) | 2026-11-14 | `seedance-2.5-standard-t2v` | 国内 2.5 Standard 文生样片，4 秒、480p，直接取证 | 2.688892 | [终态](../../../../tests/fixtures/provider/contracts-observed/query-draft-3-response.json) |
| [V07](examples/v07.json) | 2026-11-14 | `seedance-2.5-standard-t2v` | 国内 2.5 Standard 文生样片，4 秒、480p、1:1 | 2.688892 | [终态](../../../../tests/fixtures/provider/generation-queue-observed/draft-success.json) |
| [V08](examples/v08.json) | 2026-11-14 | `seedance-2.5-standard-draft-to-video` | #7 转成片，native1080p、MP4，取得 HEVC 1440×1440 | 14.224814 | [终态](../../../../tests/fixtures/provider/generation-queue-observed/final-success.json) |
| [V09](examples/v09.json) | 2026-11-14 | `seedance-2.5-global-standard-t2v` | 国际 2.5 Standard 文生样片，4 秒、480p、1:1 | 2.877682 | [终态](../../../../tests/fixtures/provider/global-queue-observed/draft-success.json) |
| [V10](examples/v10.json) | 2026-11-14 | `seedance-2.5-global-standard-draft-to-video` | #9 转成片，native1080p、MP4，取得 HEVC 1440×1440 | 15.933802 | [终态](../../../../tests/fixtures/provider/global-queue-observed/final-success.json) |

## 适用边界

- `POST /v1/video/generations` 的 queued 只表示建单。按同一标识查询 `GET /v1/video/generations/{task_id}`。案例只保留代表性回执，未逐次保留全部轮询。缺少可对应的 HTTP 状态码时仅比对响应结构。未从示例补造提交体。
- 组合摘要来自历史流水，不能据此推断具体字段位置、默认值或省略项。模型规则版本为 `seedance-contract-2026-11-13.1`。文件名按来源目录关联，标识在案例内重新编码，链接为占位。金额仅按终态 usage 计一次。取件结论另据历史验收记录。
- V04 为独立样片。V07 → V08 和 V09 → V10 分别是国内与国际的样片转成片链路，各任务独立结算。生产复用先核对账号、区域和有效期。约束来自当前契约，未实测跨区复用或过期边界。
- 覆盖仅限上述组合与日期。当前 OAS 还兼容其他状态及结构，未在此证明所有分支。项目开放范围、当前可用性和价格需分别核实。
