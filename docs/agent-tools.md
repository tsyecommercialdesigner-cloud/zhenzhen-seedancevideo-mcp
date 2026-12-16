# Agent 工具使用手册

适用范围：本版本实现，MCP SDK 2.3.0，Windows。
本版本默认 `execution_mode=provider`，填写密钥后新任务可自动执行并可能收费；v0.1.0.dev2 的默认仍为 local。已有显式 local 配置继续生效；具体步骤和旧任务限制见[成员手册](../MANUAL.md#启用供应商生成)。既有实际 Host 与供应商证据不代表新版本或完整产物集合均已验收。

## 启动与配置

在 MCP 实际安装目录配置 `.env`，使用 `ZHENZHEN_SEEDANCE_API_KEY`；文件字段优先，缺失才回退到进程／用户环境变量。不要将密钥写入 Host 命令参数。

常见 Host 的 stdio 配置结构如下；实际 Host 配置入口另需按其版本核对：

```json
{
  "mcpServers": {
    "zhenzhen-seedancevideo-mcp": {
      "command": "uv",
      "args": [
        "--directory",
        "D:\\MCP\\zhenzhen-seedancevideo-mcp",
        "run",
        "--no-sync",
        "zhenzhen-seedance-video",
        "stdio"
      ]
    }
  }
}
```

## 调用顺序

每个调用均返回 JSON 对象。业务拒绝用 `ok=false`、`error` 和脱敏 `diagnostic` 表达；检查业务字段，不能只检查 MCP 传输成功。

1. `get_service_status({})` 区分本地状态、额度、存储故障和供应商状态。`generation_execution=not_implemented` 表示当前未启用供应商执行；检查execution_mode，provider模式下为adapter_installed。上游未知不妨碍本地查询和已有产物复制。
2. `get_capabilities({"api_id":"seedance-video","model_id":"seedance-2.0-mini-t2v"})` 读取参数限制与待核实能力。
3. 可选 `preflight_video_task({"request":{"model":"seedance-2.0-mini-t2v","prompt":"一只狐狸在雪地奔跑"}})`。预检不上传、不创建任务，不保证稍后接收；本地素材只检查参数形状，不冒充已经读取验证。

   当 `display_stage=downloaded_unverified` 时，已登记产物均就绪但完整集合未知；原 `stage`、`delivery`、`attention` 和 `attention_count` 保持兼容。`advisory_reasons` 与 `actionable_reasons` 区分提示与待处理原因，`actionable_attention_count` 统计有待处理原因的任务；`list_tasks(actionable_only=true)` 可分页筛选。输入托管素材继续保留，使用 `list_artifacts` 后按产物核验或复制。

   工具 Schema 列出请求的联合字段；按模型调用 `get_capabilities` 查看适用条件。普通生成使用 `request.model`、字符串 `request.seconds`，`ratio` 和 `resolution` 放在 `request.metadata`。例如：`{"model":"seedance-2.0-mini-t2v","prompt":"一只狐狸在雪地奔跑","seconds":"4","metadata":{"resolution":"480p","ratio":"16:9","generate_audio":false}}`。样片转成片及超分的必填字段不同，不要求普通生成的提示词。普通生成省略 `generate_audio` 时有效值为 true；预检的 `audio_source` 区分默认与显式值。

   `authorization` 和 `prompt_optimization_authorization` 均仅表示提示词优化的授权决定，并非生成开关。预检不授权或创建生成任务；provider 模式的正式提交被接收后授权供应商自动执行，local 模式接收不授予切换模式后的供应商执行授权。`estimated_charge: null` 表示没有可靠估价，不代表免费，提交可能产生费用；已返回的实际费用以任务查询为准。参数拒绝可查看 `diagnostic.details` 中安全字段名及修正提示。
4. 提示词优化授权发生在正式提交前。单次允许：提交 `allow_once=true`；总是允许：先读取 `get_prompt_optimization_policy`，再调用 `set_prompt_optimization_policy({"enabled":true,"expected_version":0,"confirmed":true})`（版本使用实际查询值）。撤销用 enabled=false。单次 request.enhance_prompt=false 优先。成片、超分不适用。已入队任务不会再弹确认。
5. `submit_video({"request_key":"my-stable-request-001","request":{"model":"seedance-2.0-mini-t2v","prompt":"一只狐狸在雪地奔跑"}})`。保留返回的 task_id/version。响应丢失用 `find_task_by_request_key({"request_key":"my-stable-request-001"})`，不要换 key 盲目重提。receiving 不等于 accepted。
6. `get_task({"task_id":"实际任务 ID"})` 查询本地快照。`wait_task({"task_id":"实际任务 ID","after_version":1,"timeout_seconds":20})` 等待业务版本变化；默认 20 秒，默认配置上限 30 秒。wait_timed_out=true 只表示等待结束。取消等待不取消生成。
7. `list_tasks({"needs_attention":true,"limit":20})` 是共享非消费异常名单。可叠加 remote_state 或 attention_reason。next_cursor 必须携带相同筛选；不承诺跨页快照，重启后游标失效，从首页重读。生成未知和下载、清理错误分别反映。
8. 单次查询：`refresh_task({"task_id":"实际任务 ID"})` 有远端及保存副作用。恢复持续跟踪：`resume_task_tracking({"task_id":"实际任务 ID","expected_version":实际版本})`。重复恢复不叠加预算，VERSION_CONFLICT 返回最新任务。生产适配器未接入时返回 CAPABILITY_UNVERIFIED。
9. `list_artifacts({"task_id":"实际任务 ID","limit":20})` 返回 artifact_id 与绝对路径。此调用检查存在性并可能更新外部删改状态，因此不是只读标注。`verify_artifact({"artifact_id":"实际产物 ID"})` 进一步检查摘要。
10. `copy_artifact({"artifact_id":"实际产物 ID","target_path":"videos/result.mp4","workspace_root":"E:\\my-agent-workspace"})`。相对目标限制在工作区内，外部目标需显式绝对路径；默认不覆盖，overwrite=true 才允许覆盖。原产物保留，响应没有视频字节、Base64 或签名 URL。

## 管理工具

- `cancel_task(task_id, expected_version)`：仅提交前本地取消；上游取消待核实。
- `abandon_task(task_id, expected_version, reason, acknowledge_remote_may_continue=true)`：释放本地占位并触发托管输入清理，远端可能继续并计费，不冒充失败或取消。
- `retry_unsubmitted_task(task_id, expected_version)`：仅适配器取得可靠未创建证据后允许；不接受调用方提供“已核实”标志或任意 task_id 绑定。
- `repair_task_materials(task_id, material_id, source, expected_version)`：补回相同内容；source 为本地绝对路径。
- `retry_material_cleanup(task_id, expected_version)`：只重试已登记清理待办，不允许任意路径删除。
- `retry_task_download(task_id, expected_version, overwrite=false)`：恢复下载，异常目标显式覆盖；不重新生成。
- `get_diagnostic(diagnostic_id)`：有界脱敏诊断，不输出原始日志。费用尚未返回是 null，不是 0；SUCCESS 与实际费用响应已有局部真实样例，不能推广到所有模型。
- `PROMPT_AUTHORIZATION_REQUIRED` 表示需要用户对提示词优化作出明确决定；用户允许后可单次使用 `allow_once=true`，或明确设置共享偏好。`TASK_NOT_FOUND` 只表示本地任务未找到，可按原 request_key 找回，不代表远端不存在，也不授权重新提交。诊断 ID 可用 `get_diagnostic` 查回，详情只包含安全字段，不回显请求内容。
- `upscale_video(request_key, request)`：独立入口固定 zhenzhen-upscaler，metadata.content 中恰好一个 video_url，目标分辨率默认 1080p；不接受生成提示词优化。不自动由生成任务触发收费超分。

## API 保护排障与解除

本节工具适用于当前工作区实现，已发布的 `v0.1.0.dev3` 尚未包含。

收到 `API_PROTECTED` 时，先调用 `list_api_protections({})`。可传 `api_id` 或 `model_id` 筛选，结果也包括覆盖该目标的全局保护。按 `next_cursor` 翻页时保持筛选条件，保护变化导致游标失效时从首页重读。记录含原因、触发阶段、时间、保护版本和适用的 `evidence_kind`。旧记录的原因或阶段可能未知。

常规解除使用 `clear_api_protection`。先核对目标范围及原因，向用户说明原队列可能恢复派发并计费，并取得本次明确确认。下面是人工核对已完成时的参数形状，`expected_version` 使用实际记录中的版本。

```json
{"scope":"all","expected_version":"<记录版本>","evidence_kind":"operator_confirmed","confirmed":true}
```

`service_verified` 路径会单次查询关联的既有远端任务并核验响应。单次查询只证明对应查询路径能够工作，上传、提交或全局权限需要另行核对。人工路径须由用户核实相关范围及阶段已恢复。定向解除后如仍有重叠保护，按查询结果分别处理。

应急情况下，先调用 `emergency_clear_api_protections({})` 获取全部活跃保护的预览。用户知悉上游恢复未核验、全部范围将解除且原队列可能派发计费并明确确认后，再调用执行模式。

```json
{"execute":true,"operation_id":"<本次唯一操作标识>","preview_id":"<最新预览标识>","reason":"verification_failed","confirmed":true}
```

应急原因可为 `verification_unavailable`、`verification_failed` 或 `other_emergency`。预览过期时重新预览并取得确认。响应丢失时使用原操作标识和完全相同的参数查回回执，并用查询工具确认当前保护。回执仅说明那次操作的结果，新故障仍可触发保护。

两种解除保留原任务、队列顺序、授权和历史，已提交或结果不明的生成不会重发。解除后由调度器评估原排队任务的资格，存储故障、连接身份及并发额度限制继续生效。

## 可执行隔离演练

```powershell
uv run --frozen pytest tests/test_tools.py -q
```

该演练启动真实 stdio 前端与两个协议客户端，使用合成适配器、隔离任务库和本地假下载服务完成能力、预检、优化授权、提交／找回、等待、恢复和复制；不会调用真实供应商。取消与多调用竞争亦在该文件覆盖。通用 Host JSON 只作接入示例；实际 Host 证据及其限制见验证记录。


## 2026-11-13 主视频引用与部分交付

以下为该时点的历史记录；SUCCESS／费用及实际 Host 的后续证据见最新验证记录，完整产物集合仍待核实。

已确认的 metadata.url 可通过内部 CompatibilityAdapter（注入任务库）接通主视频下载、持久化与复制。任务查询新增 artifact_set_status；完整集合未知时为 unverified，已就绪主视频可单独交付，任务保持 partial，保留 ARTIFACT_SET_UNVERIFIED 和输入托管副本。显式放弃仍按既有规则清理素材。测试 tests/test_main_video_delivery.py 使用合成传输覆盖下载、复制、403恢复、数据库重开、重复查询、格式和引用关联以及清理协调。四份样例仍是契约来源；尾帧／完整集合、SUCCESS、费用完整响应待核实，无真实调用证据。


主视频协议复验：独立stdio客户端的提交、等待、主视频下载／复制，以及最后客户端退出、发布前后崩溃和下载待处理恢复，见[端到端验证说明](main-video-protocol-validation.md)。此为合成供应商、多进程协议证据；实际Host和供应商仍未验收。

## 历史查询异常的单次核对（本地候选）

`list_tasks({"attention_reason":"QUERY_RESPONSE_INVALID"})` 只查本地，`refresh_task({"task_id":"本地任务ID"})` 使用原授权、绑定和远端 ID 单次查询。生成成功可能启动下载，终态释放占位后其他已授权任务可能开始计费。未核实结果不得重新提交。待处理任务仍在生成时，按最新版本显式恢复跟踪。

刷新附加 query_succeeded。详情、列表、等待、找回和刷新共用快照。查询成功且 raw_status=FAILURE、normalized_status=failed、remote_state=failed 时，查看 remote_error_code 和 failure_diagnostic。PROVIDER_INPUT_IMAGE_REJECTED 对应核实过的 provider_code 字符串 1501，检查图片，换图需明确新建请求。未知原因显示 REMOTE_TASK_FAILED，扁平 video_generation_failed 仍保留。原任务不会自动重试。charge_issue 与业务失败分开，实扣零不证明退款到账。

查询无法采纳时查看 query_diagnostic.details 的 reason、field（能定位时），current_status_verified=false。progress_is_last_known 表示进度对应 last_observed_at。终态冲突保留原事实。用 `get_diagnostic({"diagnostic_id":"返回的诊断ID"})` 反查，轮转后仍可读任务摘要。回滚限制见[手册](../MANUAL.md)。
