# 视频接口验收入口

查某个型号时，在对应系列的清单中搜索完整模型 ID，按 `models[].cases` 打开实测结论中的案例与终态。查某次调用时，从案例的 `evidence_file` 回到[项目脱敏夹具](../../tests/fixtures/provider/)。该字段与清单的 `evidence.path` 均从仓库根目录解析。

| api.seedance.nz | 供应商声明 | 型号与案例 | 历史实测结论 | 中央型号 / 项目型号 |
| --- | --- | --- | --- | ---: |
| Seedance 2.0 | [OpenAPI](api-seedance-nz/seedance-2.0-series/openapi.yaml) | [清单](api-seedance-nz/seedance-2.0-series/manifest.yaml) | [6 个成功、1 个失败](api-seedance-nz/seedance-2.0-series/VERIFIED-CONTRACT.md) | 18 / 18 |
| Seedance 2.5 | [OpenAPI](api-seedance-nz/seedance-2.5-series/openapi.yaml) | [清单](api-seedance-nz/seedance-2.5-series/manifest.yaml) | [3 个样片、2 个成片](api-seedance-nz/seedance-2.5-series/VERIFIED-CONTRACT.md) | 15 / 8 |

## 项目范围

本项目按[供应商契约规范](../../openspec/specs/provider-api-contracts/spec.md)、[模型清单](../../src/zhenzhen_seedance_video/models.py)及参数预检开放能力。这里只复用 `POST /v1/video/generations`、`GET /v1/video/generations/{task_id}` 的历史证据和有关的上传、取件及结算记录。中央 2.5 契约还列出国内和国际 Flash 共 6 个型号及 1 个 lowprice，均未在本项目开放。估价、定价及 `/v1/videos` 等声明也不表示项目已接入。

项目 **26 个型号** 中，8 个有成功案例，1 个仅有失败案例，17 个只有文档依据。2.5 文生仅验证样片。样片与同区域成片分别建单、分别结算。每个案例只计一个历史任务。通道均为 `apiSeedanceNz`，按完整型号区分区域。历史可用性和费用不能推断为当前结果。

## 取件与结算依据

案例保留代表性响应节选，未捕获出站体。参数摘要、契约模板和省略项不能还原实际请求。分别核对受理、终态、取得的原件、复制交付和[账本实扣](../../docs/paid-test-ledger.json)。回执的 ¥ 与案例汇总的 CNY 对应同一笔金额，缺失费用保持未知。独立超分不并入生成费用，第 14 笔跨 Host 交付仅作旁证。

| 范围 | 现有证据 |
|---|---|
| V01、V02、V04 | V01 [止于成功查询](../../tests/fixtures/provider/live-observed/README.md)。V02 [取得 MP4 和 JPEG 尾帧](../../tests/fixtures/provider/last-frame-observed/)，PNG 标记与实际格式有差异。V04 [独立样片](../../docs/provider-contract-evidence.md) 已下载，未用于后续成片 |
| V06、V07 → V08、V09 → V10 | [单图上传、国内样片及成片](../../docs/generation-queue-acceptance.md)、[国际样片及成片](../../docs/global-queue-acceptance.md) 均完成主视频下载和复制 |
| V11、V12、V13 | [快速图生与多参考上传及交付](../../docs/fast-multi-queue-acceptance.md)、[单次授权优化与交付](../../docs/optimization-queue-acceptance.md) |
| V-FAIL | 仅有[事后查询](../../tests/fixtures/provider/failure-observed/query-failure.json)。任务失败，`result_url` 为错误文字，实扣 0，退款到账未知 |

完整产物集合、国际版 403 原因、样片跨区复用及未测参数边界仍待核实。追查具体组合见[供应商矩阵](../../docs/provider-acceptance-matrix.md)，新增验收按[回流指南](../../openspec/specs/api-evidence/guide.md)登记。

## 离线对照基线

采用中央仓库 `api-endpoint-docs-maintenance` 本地提交 `d7b2081b672a3dea8fffaff88a397e8da07b1df0` 下的 `outputs/api-seedance-nz/videos/<系列>/`。两份契约均为 OpenAPI 3.1.0、版本 1.1.0。中央远端正式收录状态尚待核实。

| 系列目录 | openapi.yaml 的 SHA-256（Git 原始字节） |
| --- | --- |
| `seedance-2.0-series` | `2676658ee47b5f9fa6cc54cc90afbdeed889a585b44758aacd9da6e606d0a975` |
| `seedance-2.5-series` | `19b23af74697669fb7adc33487d5fc77655594a28af8f9c61f6475cb75b18650` |

契约、清单和 12 份案例保持原文。仅两份 `VERIFIED-CONTRACT.md` 适配了来源说明和项目相对链接。历史模型规则为 `seedance-contract-2026-11-13.1`，项目夹具快照为 `b55f394471baf9e0cb31c100ac4c558011d13054`。实测时的 OAS 版本和提交未知，未用对照基线倒填。
