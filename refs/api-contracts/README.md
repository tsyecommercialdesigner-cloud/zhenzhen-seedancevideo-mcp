# 视频接口验收入口

按[回流指南](../../openspec/specs/api-evidence/guide.md)登记新增验收。先查[供应商矩阵](../../docs/provider-acceptance-matrix.md)和[脱敏夹具](../../tests/fixtures/provider/)。既有夹具保留原位置，不把请求模板当作实际出站体。

| 范围 | 现有证据 |
|---|---|
| Seedance 2.0、2.5 常规生成、草稿与成片 | [队列验收](../../docs/generation-queue-acceptance.md)、[全球通道](../../docs/global-queue-acceptance.md) |
| 快速图生、多参考和提示词优化 | [快速与多参考](../../docs/fast-multi-queue-acceptance.md)、[优化验收](../../docs/optimization-queue-acceptance.md) |
| 现场失败 | [失败查询](../../tests/fixtures/provider/failure-observed/query-failure.json)，终态失败时 result_url 可能是错误文字 |

以上为项目历史证据，未声明完整采用中央契约。后续按实际依赖在本目录的 `api-seedance-nz/seedance-2.0-series/`、`api-seedance-nz/seedance-2.5-series/` 等包中记录基线与脱敏案例。分别核对草稿来源、任务号关联、MP4、尾帧、结算及未知结果，独立超分不得并入生成费用。
