# Project Working Agreement

## Project Context

- 项目目标：实现一个用于为 Agent 提供视频生成能力的 MCP Server。
- 实际技术栈以仓库依赖、代码和已有设计为准。
- Python 依赖使用 uv 管理；命令按 Windows PowerShell 表示。
- 规划说明使用简体中文，保留 OpenSpec 需要的英文标题和关键字。

## OpenSpec Workflow

- 变更涉及外部 API 时按[实测回流规范](openspec/specs/api-evidence/spec.md)和[检查步骤](openspec/specs/api-evidence/guide.md)在验收、归档前分别运行 `scripts/check-api-evidence.ps1` 的 acceptance、archive 检查。失败停止相应步骤。离线验证不授权收费或跨仓发送。

- 本项目使用 OpenSpec 2.0 Skills。
- 先定位当前 change；目标不明确时先澄清。
- 使用 openspec status 和 openspec instructions 获取当前状态、指引与真实输出路径。
- 读取 openspec/config.yaml，以及当前阶段已存在且适用的 proposal、specs、design、tasks。
- 对尚未创建或明确跳过的产物，按 status 和 instructions 处理，不把不存在的文档当作已读。
- 按需读取相关主规范；不要假设所有项目都只有根目录三份 Markdown。
- 学习阶段逐份生成、逐份审阅；实施由明确的 apply 请求开始。
- 需求或设计发生变化时，先修订受影响文档并检查一致性，再实施。

## Engineering Practices

- 采用[维护 L3](openspec/specs/engineering-practices/guide.md#本项目的维护等级与同步边界)。共享后端的持久队列含不可重放的收费操作，保留独立 CLI 十步检查、停写和一致性备份、按原清单离线恢复及独立复验。L3 不改变 CI 层级。
- 同步模板按[选择性同步指南](openspec/specs/git-collaboration/guide.md#模板选择性同步)逐项评审。只在实际交付配套 Skill 时采用[技能指南](openspec/specs/skill-writing/guide.md)。

- 修改应符合当前规范与设计边界。
- 对新增的架构选择，说明备选方案、理由与影响。
- 一项任务对应明确交付物和可执行的完成判断。
- 测试和必要文档随所属任务交付。

## Verification

- 使用当前任务中真实存在的验证命令。
- 报告实际执行内容、退出结果、关键输出及未验证事项。
- 测试未运行或失败时，不记录为通过。
- 后续发现缺陷时，重新打开对应任务或补充修复任务。
- 业务需要人工验收时，记录具体产物和验收结论。

## Commands

- 项目测试：`uv run --frozen pytest`
- 代码检查：`uv run --frozen ruff check .` 和 `uv run --frozen ruff format --check .`
- 构建：`uv build`；入口检查：`uv run --frozen zhenzhen-seedance-video --version`（服务尚在实施，版本检查不代表可运行）
- 手册校验：`uv run --frozen python scripts/check_manual.py MANUAL.md`
- OpenSpec 校验：openspec validate "<change-name>" --type change --strict

## Completion Report

- 完成了哪些任务和文档修订。
- 哪些验证实际执行并通过。
- 还有哪些阻塞、风险或未验证项。
- 主规范同步与归档的实际状态。

## Test Resource Cleanup

- 新测试前扫描本任务缓存、worktree、独立安装、运行时、依赖环境、下载包和配置遗留；先复用或清理，确需并存记录原因。
- 维护持久资源清单：路径、用途、版本、任务归属、使用者、状态、释放条件和清理方法；跨Agent/模型交接以清单为准。
- 结论按任务、版本和测试类别文档化后，只保留最小必要脱敏证据，主动清理本任务临时资源和共享目录子目录，恢复临时配置字段且保留并发修改。
- 成功、失败或中断均收尾并复扫，核对磁盘与清单；未清理项记录原因、接管人和处理时点，不默认永久保留。

## Git Operations Order

- 项目根目录空闲时默认检出最新 `dev`，`main` 保持稳定，作为发布候选分支。仅在并行开发、隔离验证或保留现场且无法复用空闲工作树时新建临时工作树，按[工作区收尾指南](openspec/specs/engineering-practices/guide.md#开发工作区同步与临时工作树收尾)处理。
- feature/* 从最新 dev 分出，经 PR 合入 dev；dev 可积累多个功能，再通过发布 PR 合入 main；feature 不直接进 main。
- PR 合入后，核对临时工作树的独有提交、未提交文件及忽略目录中的交付物。先保留未合入资料和实际交付物，确认无其他使用者后移除临时工作树。
- 发布回填完成后，分别将本地 `main` 和 `dev` 快进到各自的远端跟踪分支，根目录回到 `dev` 并核对手册版本。遇到分叉、未保存改动或工作树占用时，先保留现场并报告，禁止强制覆盖。
- 用户本人、Agent 与 CI 协作评审，不强制其他人批准，不伪造审批或绕过实际保护。
- 第一层 feature 开发按改动本地验证。目标工作流不监听分支、合入或标签推送。过渡期间仅在旧绑定仍需时保留旧输入，远端未切换前遵守实际保护。
- 第二层面向 dev 的 PR 和适用队列只运行单元与组件测试。第三层本仓库 dev → main PR 和适用队列只运行契约与集成测试。两轮各自核对当前候选的受信 quality 和全部必需作业，基线或候选变化后重新验收。按[候选与历史归属](openspec/specs/git-collaboration/pr-review-guide.md#候选与历史归属)复核历史运行，缺证、歧义或混批不得晋级。
- 每次合入后只读核对合入事实、最后有效候选和实际输入，差异未解决不得晋级。第四层仅单独授权后从受保护 main 调度，核实第三层资格，独立执行全量回归和冻结包端到端验收。草稿与公开分别批准，禁止覆盖。
- 按需同步，main 仅有合并提交且内容一致时不用同步。main 独有内容走同步 PR。快进 dev 须另有授权、保护允许且无分叉。
- 发布前核对版本、锁、预期标签、安装与升级命令，未完成项写待确认。公开后按[手册切换判定](openspec/specs/manual-writing/guide.md#本地实施手册切换条件)分流。发行证据冲突时暂停推荐。同版两项均通过才将日常事实仅记入授权本地副本，不进 Git 或 CI，不冻结 dev。否则保留必要的 MANUAL.md 公开回填，依次经 feature → dev → main 两轮 PR，再继续合入功能。逐轮独立核对差异，由 Agent 查证标签、完整 SHA、Release、资产与验收，维护者审阅。
- 仅 README.md 和 MANUAL.md 的合规修改可在原层裁剪。单手册公开回填通常一次第 2 层、一次第 3 层，队列另计。校验器失败仍阻断，证据不足走常规范围。分支检查不调用 Release API。回填不重发，不改动已发布标签及资产。
- 实际仓库保护、当前授权与 [切换条件](docs/four-tier-ci.md) 始终优先。工作流文件不证明远端门禁已经生效。
