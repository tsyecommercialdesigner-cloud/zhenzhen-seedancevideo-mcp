# Spec Delta

## MODIFIED Requirements

### Requirement: 成功状态别名与费用片段

系统 SHALL 将任务状态 SUCCESS 和 completed 映射为生成成功，将扁平 `failed` 和经关联核实的嵌套 `FAILURE` 映射为生成失败，保留原状态及出处。只按已核实的响应结构解释状态，不凭 HTTP 200、顶层 `code=success`、进度或费用单独判定终态。

#### Scenario: 费用示例不是完整响应
- **WHEN** 只收到 code=success、data.status=SUCCESS 和 data.usage 片段
- **THEN** 记录可关联的状态及费用证据，但不凭片段推断任务 ID 或结果 URL 路径，不报告产物就绪；未观察的封装与状态仍待完整示例核实。

#### Scenario: 实测尾帧标签与文件不同
- **WHEN** 已核实Mini响应的尾帧URL或outputType标签为png，但下载文件为JPEG
- **THEN** 按文件结构校验和JPEG原格式落盘，不以标签转码或宣称PNG支持；其他编码、模型及集合穷尽继续待核实。

#### Scenario: 样片ID已有完整查询证据
- **WHEN** 2.5常规模型已关联SUCCESS响应在data.data.content返回draft=true和匹配原任务的draft_task_id
- **THEN** 保存并在本地查询返回该样片ID，不自动创建成片；同账号、有效期起算及外部样片核验仍按待核实处理，缺失字段不猜测，矛盾ID拒绝。

#### Scenario: 已接单任务查询尚未开始
- **WHEN** 已知任务ID及模型匹配的兼容查询封装返回实测NOT_START
- **THEN** 归一为queued并保留原状态，继续按原预算跟踪和保留占位；不能将名称解释为未接单或允许重新提交，未观察的其他状态仍按待核实处理。

#### Scenario: 既有响应保持兼容
- **WHEN** 已关联的兼容端点返回扁平 `queued`、`in_progress`、`completed`、`failed` 或已支持的嵌套 `IN_PROGRESS`、`SUCCESS`
- **THEN** 保留原有状态映射及费用语义，成功响应继续从相应的 `metadata.url` 或 `data.result_url` 获取主视频引用，扁平失败不要求嵌套字段。

## ADDED Requirements

### Requirement: 嵌套失败回执的关联与解释

系统 SHALL 仅在 `GET /v1/video/generations/{id}` 查询已知远端任务时，按已核实的失败封装检查任务身份、原始模型和内外层状态。确认失败后将供应商业务错误与费用作为独立信息处理，不将失败回执中的内容解释为产物。

#### Scenario: 查询成功且生成失败
- **WHEN** 顶层 `code=success`，`data.task_id` 与原远端 ID 一致，`data.properties.origin_model_name` 与原模型一致，`data.status=FAILURE` 且 `data.data.status=failed`，内层返回的任务 ID 和模型也一致
- **THEN** 保留原始 `FAILURE` 及其来源，归一为 `failed`。即使 `data.progress="100%"`，也不报告生成成功或查询解析错误。数值记录号 `data.id` 不用于替代远端任务 ID。

#### Scenario: 身份缺失或矛盾
- **WHEN** 缺少已知查询目标、`data.task_id` 或原模型字段，或外层关联不符，或返回的 `data.data.id`、`data.data.model` 与原任务矛盾
- **THEN** 拒绝将状态、错误、费用或产物关联到目标任务，报告关联异常。即使内层字段匹配也不能用其补猜外层身份。

#### Scenario: 失败证据不足或冲突
- **WHEN** 仅有错误文案、错误码或内层 `failed`，或 `FAILURE` 缺少已核实的内层失败状态、与内层状态矛盾，或收到未核实的状态
- **THEN** 保留最后可信事实并提示核对，不推断终态或采纳该回执的费用。已确认终态与新回执冲突时沿用终态冲突规则。

#### Scenario: 外层非失败但内层矛盾
- **WHEN** 外层 SUCCESS、IN_PROGRESS 或 NOT_START 与已返回的内层状态矛盾，或内层 ID、模型不符
- **THEN** 自动轮询与显式刷新均拒绝采纳这次状态、费用与下载引用，提供受限字段诊断，保留原可信事实和占位。非失败封装允许省略内层身份和状态字段。

#### Scenario: 错误说明出现在结果字段
- **WHEN** 已关联的失败回执中 `data.result_url` 重复了 `data.fail_reason` 的错误说明，或包含形似可下载的 URL
- **THEN** 不产生任何下载引用，不访问该值，不从内层内容补取视频或尾帧，也不把该字段作为可信错误指令。

#### Scenario: 失败与附加信息独立
- **WHEN** 身份和失败终态已确认，但 `data.data.error` 缺失或含未知业务码，或 `data.usage` 缺失、不完整或格式异常
- **THEN** 仍返回生成失败。仅从该任务的 `data.usage.amount` 和 `data.usage.currency` 采纳有效实扣，不用 `quota`、估价或内层用量替代。单一回执不证明所有模型的错误码含义或退款规则相同。
