# Seedance 2.0 视频实测

[返回项目契约索引](../../README.md) · [历史验收](../../../../docs/provider-contract-evidence.md) · [对照契约](openapi.yaml)

本页来源为中央仓库 `api-endpoint-docs-maintenance` 的 `outputs/api-seedance-nz/videos/seedance-2.0-series/VERIFIED-CONTRACT.md`，固定提交与摘要见项目索引。原始证据来自本项目，终态链接指向已脱敏的本地夹具。来源、通道别名、终态文件 Git 内容摘要与阶段预期见[清单](manifest.yaml)。证据快照不等于当时契约版本。

| 案例 | 验证日期 | 型号 | 观察范围 | 实扣 CNY | 原始脱敏夹具 |
|---|---|---|---|---:|---|
| [V01](examples/v01.json) | 2026-11-13 | `seedance-2.0-mini-t2v` | 国内 2.0 Mini 文生，4 秒、480p、1:1，直接提交和查询，未下载 | 0.8028 | [终态](../../../../tests/fixtures/provider/live-observed/query-success-usage.json) |
| [V02](examples/v02.json) | 2026-11-14 | `seedance-2.0-mini-t2v` | 国内 2.0 Mini 文生，4 秒、480p、1:1，另取尾帧。取得 MP4 与 JPEG，不能从占位链接推断格式 | 0.8028 | [终态](../../../../tests/fixtures/provider/last-frame-observed/query-success-last-frame.json) |
| [V06](examples/v06.json) | 2026-11-14 | `seedance-2.0-mini-i2v` | 国内 2.0 Mini 图生，单张 JPEG、4 秒、480p、adaptive，上传至复制交付 | 0.8028 | [终态](../../../../tests/fixtures/provider/generation-queue-observed/regular-success.json) |
| [V11](examples/v11.json) | 2026-11-14 | `seedance-2.0-global-fast-i2v` | 国际 2.0 Fast 图生，单张 JPEG、4 秒、480p、adaptive | 1.504578 | [终态](../../../../tests/fixtures/provider/fast-multi-queue-observed/fast-success.json) |
| [V12](examples/v12.json) | 2026-11-14 | `seedance-2.0-standard-multi` | 国内 2.0 Standard 多模态，JPEG 加 MP4、4 秒、480p、1:1 | 2.14038 | [终态](../../../../tests/fixtures/provider/fast-multi-queue-observed/multi-success.json) |
| [V13](examples/v13.json) | 2026-11-14 | `seedance-2.0-mini-t2v` | 国内 2.0 Mini 文生，4 秒、480p、1:1，单次开启提示词优化 | 0.8028 | [终态](../../../../tests/fixtures/provider/optimization-queue-observed/optimized-success.json) |
| [V-FAIL](examples/v-fail.json) | 2026-12-16 | `seedance-2.0-fast-multi` | 现场仅查已知任务。错误 1501，输入图片被拒，result_url 为错误文字，实扣 0，未取件 | 0 | [终态](../../../../tests/fixtures/provider/failure-observed/query-failure.json) |

## 适用边界

- `POST /v1/video/generations` 的 queued 只表示建单。按同一标识查询 `GET /v1/video/generations/{task_id}`。案例只保留代表性回执，未逐次保留全部轮询。缺少可对应的 HTTP 状态码时仅比对响应结构。未从示例补造提交体。
- 组合摘要来自历史流水，不能据此推断具体字段位置、默认值或省略项。模型规则版本为 `seedance-contract-2026-11-13.1`。文件名按来源目录关联，标识在案例内重新编码，链接为占位。金额仅按终态 usage 计一次。取件结论另据历史验收记录。
- V01 没有下载。V02 的尾帧与视频分别计件。V13 单次开启优化不足以判断通用计价。V-FAIL 的外层 code 为 success，任务 FAILURE，内层 failed，不能下载 result_url 中的文字。流水第 14 项仅有交付结论，未纳入响应回放。
- 覆盖仅限上述组合与日期。当前 OAS 还兼容其他状态及结构，未在此证明所有分支。项目开放范围、当前可用性和价格需分别核实。
