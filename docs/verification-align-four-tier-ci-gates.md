# align-four-tier-ci-gates 本地验证记录

2026-12-17，Windows，基线 64cdd0f 加工作区变更，v0.1.2 候选。核对 [任务](../openspec/changes/archive/2026-12-17-align-four-tier-ci-gates/tasks.md) 和 [门禁说明](four-tier-ci.md)。文首为第 1–7 组初验快照，归档结论见文末。初验时第 8 组未执行，未回读或修改 GitHub 设置，未触发托管运行或发布。

## 场景与证据

以下按两份规格中的场景顺序列出。路径相对 tests，平台、审批和发行响应均为本地样例。真实 Git 差异、pytest 收集及进程调用与模拟的平台身份分开验证。

| CI 场景 | 隔离检查及判断 |
| --- | --- |
| 1 开发与推送 | test_ci_transition.py 的 test_windows 对比旧、并行、最终 YAML，最终无 push。 |
| 2 合入 dev | test_ci_gates.py 的 test_route、test_ci_suite.py 检查候选事件、unit 和 component。 |
| 3 合入 main | test_double_check、test_toolchain_drift、test_protocol_probe.py 检查本仓库 dev、基线及受管环境，另做下述独立安装。 |
| 4 同步和队列 | test_queue、test_dev_queue_batch、test_public_chain 检查顺序、范围和组合资格。 |
| 5 单手册 | test_ci_flow.py 在临时 Git 库依次运行两层，校验失败保留非零结果。 |
| 6 不确定差异 | test_ci_docs.py、test_ci_manual_only.py、test_pin_vs_command 和 test_missing_docs_category 覆盖完整差异、命令漂移及选例前恢复常规范围。 |
| 7 结果失效 | test_ci_suite.py、test_merges、test_metadata_run_cannot_replace_candidate 覆盖收集、空选、跳过、取消、缺报告和上传失败。 |
| 8 SHA 不同 | test_merges 核对平台源、临时合并对象、实际合入父关系、文件树及输入。 |
| 9 归属或差异不明 | test_multiple_dev_landings、test_paged_results、test_merges 拒绝累计范围缺证、拼接、工具或树漂移。 |
| 10 准入 | test_release_control.py 的 test_no_implicit_dispatch、test_release_pipeline 核对保护、目标历史、调度身份及必需作业。 |
| 11 追溯 | test_public_chain 将 PR 和队列两种核对结果分别送入 proof_for、候选响应生成器和匿名 audit，核对冻结编号与矩阵摘要。 |
| 12 发布阻断 | test_release_pipeline、test_install_failure_never_freezes、test_explicit_regression_no_prior_checks 检查独立回归、安装、冻结件、两次审批、冲突及替换。 |
| 13 首次接入 | test_dev_first_binding、test_missing_proof 检查暂停、授权、首次绑定及缺证停止。 |
| 14 撤旧 | test_no_gap_or_untrusted_transition、test_windows 检查双绑定、可信来源、在途等待和最终触发集合。 |
| 15 失败回退 | 同一快照测试反向检查旧依赖、旧检查和旧绑定恢复顺序，条件不齐保持冻结。 |

| 成员端场景 | test_standalone_maintenance.py 及交叉验证 |
| --- | --- |
| 1 同批资格 | test_anonymous_evidence、test_public_chain 核对外部固定摘要、正式标签、五件资产及第三、四层。 |
| 2 发行矛盾 | test_anonymous_evidence 和 test_bootstrap_rejects_unsafe_before_extract 拒绝资产冲突、错误摘要和不安全包。 |
| 3 访问受限 | test_public_transport 覆盖限流、权限及连接失败，隔离请求不使用成员账号。 |
| 4 没有 main 推送 | test_public_chain 不提供推送运行、临时引用或私有附件给成员，删去公开 PR 关联则失败。 |
| 5 资格漂移 | test_anonymous_evidence、test_late_git_drift_stops_before_switch 检查混用尝试、错误作业和切换前引用漂移。 |
| 6 两来源直升与恢复 | test_evidence_must_cover_every_origin_and_batch、test_resume_same_rollback、test_resume_unknown_environment 核对两来源批次、同清单离线恢复、环境三态及业务数据。 |
| 7 历史规则越界 | test_exact_matrix、test_anonymous_evidence 固定 v0.1.0 的 schema 2 四件和 v0.1.1 的 schema 3 五件，拒绝互换和目标降级。 |

## 执行与复核

- 在独立目录复制项目元数据、锁及 src，执行 `uv sync --locked --offline --managed-python`、ci_branch.toolchain()、项目入口 --version 和模块 protocol_probe。退出 0，uv 0.12.9、CPython 3.12.14、project_env 和 managed_base 均为 true，入口 0.1.2，协议 2025-11-25、26 tools、local=ok。查找基础解释器时加入 --system 排除项目虚拟环境。
- 使用 `UV_OFFLINE=1` 和 `uv run --frozen pytest -q --tb=short -p no:cacheprovider`，每批单独指定 --basetemp。最终门禁组为 tests/test_ci*.py（PowerShell 展开）及 tests/test_release_control.py，199 passed，退出 0，55.50 秒。
- 过程中修正了模拟 PR 缺少分页标识、手册夹具未分别模拟 git show 与文件清单、冻结目录混入测试目录的问题。手册组单独复跑 20 passed。旧维护测试 tests/test_maintenance.py 的 21 项在组合测试中通过，该批因手册夹具退出 1，不作整批通过记录。
- 组合测试在门禁最后一轮补强前启动，tests/test_ci*.py、test_release_control.py、test_standalone_maintenance.py、test_manual_gate.py 和 test_protocol_probe.py 共 365 passed，退出 0，223.38 秒。随后补强的路径核对、缺失范围、报告和上传失败等由上列 199 项覆盖，两批重叠，不累加。
- `uv run --frozen ruff check .`、`uv run --frozen ruff format --check .`（289 文件）、`uv run --frozen pyright`（0 错误、0 警告）、`uv run --frozen python scripts/check_manual.py MANUAL.md`、ci_release.documents 与新增文件链接、秘密检查、`openspec validate align-four-tier-ci-gates --type change --strict` 和 `git diff --check` 均退出 0。

## 放行边界

本地合格不产生发布资格。尚未验证远端保护及可信来源、实际候选的 Git 对象可查性、队列成员映射、真实 Actions 报告与匿名访问。无法确认时停止。后续按第 8 组先核实基线，通过过渡工作流保留旧输入，禁止直接以最终文件替换仍在约束合入的旧检查。未执行正式第四层、完整业务回归、真实冻结包直升、实际 Host 或供应商验收。

测试结束后核对 .cache/align-gates 根路径，单独解除 1254 个测试符号链接，再清理安装副本、临时库、样例及日志。复扫确认目录不存在，只有原工作树。见[资源清单](test-resource-register.json)。

## Verification Report — align-four-tier-ci-gates（2026-12-17 归档前复核）

**当前判定以本节为准。** 前述 365、199 项为此前的重叠批次，本轮没有重跑。原场景表是测试映射，不能据此认定所有分支都已验收。

| 维度 | 结论 |
| --- | --- |
| 完整性 | spec-driven，proposal、两份 specs、design 和 tasks 齐备。复核前 30/34，按 AGENTS.md 重开 5 项后 25/34。本地 25/30，远端 0/4。 |
| 正确性 | 新增 5 项、修改 1 项，无删除或重命名。6/6 有实现映射，22 个场景均逐项对照，4 项需求存在下述缺口。远端实效未验证。 |
| 一致性 | 分层、候选与落地 SHA 分离、独立发行和旧版矩阵符合设计方向。裁剪、晋级证据、两端判定及切换存在偏差。脚本、测试、维护包布局沿用项目惯例。 |

### CRITICAL — 本地重开 5 项

1. **3.4 文档裁剪**。`scripts/ci_docs.py:92–123` 仅比较代码等片段。在当前两份手册各自末尾模拟追加普通正文 `Install: uv sync --upgrade` 或新的安装下载链接，四次 safe_text_diff 都返回 True。该结果指裁剪判定，后续校验器仍可能阻断。应把正文安装命令及不明下载目标纳入常规范围，保留已核定的发行链接与固定值回填正例。
2. **4.3 晋级证据**。`scripts/ci_branch.py:101–120,167` 在执行期核实 dev 并写 integration，但 `scripts/ci_platform.py:207–247,314–419` 未检查该字段。用 test_ci_gates.landing 模拟非空来源，缺字段、空列表和无效摘要列表均获 verified_merge 接受。生产端实际执行过晋级检查与事后能证明其覆盖范围是两个问题。应绑定本轮 dev 合入范围、批次和有序摘要，验证完整性，覆盖缺失、拼接及队列组合。无需重跑第二层。
3. **6.1 两端判定不一致**。同一组合成候选分别置 managed_base 或 project_env 为 false，或加入已执行的 unit 类别。发布侧 validate_report 三次拒绝，`maintenance/src/seedance_maintenance/bootstrap.py:117–156` 的 check_candidate 三次接受。独立摘要仍防止外部替换文件，此例只证明校验逻辑不同。统一共享字段约束并对同一反例同时断言两端拒绝。
4. **7.2 撤旧和回退**。`scripts/ci_transition.py:22–55` 仅检查被撤项是否在 waiting。双绑定且历史均通过，替代项仍等待时，main 正向建议 retire-quality，反向建议 retire-main-contract-integration，dev 正向建议 retire-integration-dev。应等待有关候选刷新并确认当前结果，检查不明时保留绑定。该函数仅提供建议，本轮没有执行任何撤销。
5. **7.3 串联证据**。`tests/test_ci_flow.py:71–72` 替换成员与晋级核对，`tests/test_ci_gates.py:347–385` 从独立第三层样例构造发行输入。两段各自有效，但没有把第二层报告送进第三层再经 qualify 和匿名核验。补一条共享同一提交图及批次的隔离用例，断开任何一条 dev 证据时须在准入之前停止。

### CRITICAL — 另行授权的四项未完成任务

- 8.1 未回读远端基线。获授权后核对保护、来源、队列、在途候选及发布冻结。
- 8.2 未运行过渡 PR。获授权后收录新旧并行及阻断实测。
- 8.3 未变更或验收绑定。先加新绑定并回读，确认等待清零、旧输入依赖解除后才撤旧。
- 8.4 未核对远端实际合入及资格迁移。切换后只读确认晋级和推送零重复，发布保持关闭。

### 本轮实际证据和限制

- 通过 OpenSpec status、instructions apply 和本地文件逐项复核。使用 .venv Python -B 在内存加载旧版、过渡、最终和发布 YAML，事件依次为 push + PR + 队列、PR + 队列 + push、PR + 队列、仅 workflow_dispatch。前两层路由见 `pr-checks.yml:3–43` 与 `ci_branch.py:14–98`。回填仍须分别经过两层。
- `scripts/release_control.py:65–157,160–230,346–365` 分离调度和目标，拒绝旧 main_run_id，资格 schema 4 将回归作业、矩阵及四个非资格附件与候选关联，候选包验收和两次审批独立。未发现新发布入口要求旧 push。
- 读取本地 Git 标签并对原始 uv.lock 字节求 SHA-256。v0.1.0、v0.1.1 的提交与锁均匹配 matrix.json，分别为 schema 2 四件和 schema 3 五件。`maintenance_release.py:134–210` 区分历史来源与新版目标。未下载或改写历史资产，未新做实包升级与离线回滚。
- 两轮内存反例探针均退出 0，表示成功复现上述偏差。只使用本地夹具和内存替身，无新增临时安装、文件、worktree 或资源登记项。未执行远端 CI、正式第四层、供应商或实际 Host 验收。因本轮范围限制未同步主规范或归档。
- **9 项未完成，暂不具备归档条件。** 其中 5 项应先在本地修复，另 4 项按要求暂缓。没有另列警告或建议。

复核收尾执行 `openspec validate align-four-tier-ci-gates --type change --strict`、文档链接与秘密扫描、`git diff --check` 均退出 0。apply 重新计数为 25/34，暂存区为空，复扫无 align-gates 目录或额外工作树。

## 2026-12-17 五项复核修复与复验

本节接续上次复核。上次发现及失败样例作为历史记录保留。本轮继续使用 Windows、离线 uv 及本地平台替身，未启动远端流程。

| 任务 | 修复及新增检查 |
| --- | --- |
| 3.4 | ci_docs 追踪正文命令、网址、HTML、图片和引用链接目标，ci_check 在降回常规范围前保留文档安全检查。test_prose_requires_regular 覆盖两个文件，原有固定值回填和双 PR 用例继续执行。 |
| 4.3 | ci_branch 与 ci_platform 共用批次核对。生产端从 Git 得到第一父链，消费端从官方比较记录按总数和分页还原范围，重查第二层报告与实际合入，核对完整有序摘要。test_dev_graph_order_and_incomplete、test_dev_queue_batch、test_no_promotion_with_bad_dev_report 检查顺序、队列、缺页、缺字段和伪造摘要。 |
| 6.1 | bootstrap 与发布端同步核对 project_env、managed_base、层内计数及层外零执行。test_same_candidate_decision 对同一组数据断言两端一致；test_anonymous_evidence 覆盖缺失、重复和非法 dev 摘要。历史矩阵未更改。 |
| 7.2 | ci_transition 对两个目标的正向、回退和仅替代项等待均返回保留双绑定。无关检查不能证明在用门禁有效。test_no_gap_or_untrusted_transition 覆盖两方向。 |
| 7.3 | test_public_chain 对 PR 和队列分别执行两层候选生产、上传替身、合入核对、qualify、proof_for、公开响应替身及匿名 audit。检查原始报告字节摘要，dev 附件过期或仅增加一个空格均阻断，恢复原件后通过。模拟平台、受管环境和层内测试结果，未替换晋级和资格判定。test_manual_backfill_through_two_pr_checks 另用临时 Git 库和子进程真实执行两层手册选例。 |

过程记录：首次输出重定向因隔离根目录尚未创建而未启动测试。补建目录后修正引用链接夹具的换行，修复合入记录夹具遗漏同源开放 PR 及已合入 PR 并存的情况。Windows 原始报告换行与重序列化不同，改为直接封装落盘文件并验证字节级漂移。修正测试类型标注后 Pyright 为 0 错误、0 警告。定向复跑分别为 28、93 和 103 项通过，均与后续组合有重叠。

最终组合回归退出 0，**295 passed, 98 deselected**，91.51 秒。命令在仓库根运行，使用本任务独立临时目录。

```powershell
$env:UV_OFFLINE='1'
$env:PYTHONDONTWRITEBYTECODE='1'
uv run --frozen pytest -q --tb=short -p no:cacheprovider --basetemp=.cache/align-gates/regression $(Get-ChildItem tests/test_ci*.py | ForEach-Object FullName) tests/test_release_control.py tests/test_manual_gate.py tests/test_standalone_maintenance.py -k 'not test_standalone_maintenance or anonymous_evidence or exact_matrix or evidence_must_cover or public_transport or bootstrap_rejects'
```

Ruff check、format --check、Pyright、check_manual.py、OpenSpec strict 和 git diff --check 均退出 0。本轮为定向隔离回归，未执行全量业务回归、真实历史包往返、托管 CI、分支保护变更、正式第四层或发布。

收尾已验证根路径，解除 652 个临时符号链接，清理隔离目录并复扫，未遗留本次资源或新增工作树。文档链接和秘密扫描通过。五项已重新勾选，第 1–7 组 30/30，整体 30/34。第 8 组 8.1–8.4 保持暂缓，远端生效及归档结论均不在本轮范围。

## Verification Report — align-four-tier-ci-gates 再次复核（2026-12-17）

本节取代上轮完成度结论。按 openspec-verify-change 对照 proposal、两份规格、design、tasks 和工作区实现。原五项回归通过，扩展检查发现 3.4 仍有误分类，已重开。暂不具备归档条件。

| 维度 | 结论 |
| --- | --- |
| 完整性 | 本地 29/30，整体 29/34。6 条需求均有实现落点（新增 5、修改 1），沿用上文 22 个场景映射。 |
| 正确性 | 4.3、6.1、7.2、7.3 的修复成立。文档语义无法确认时回到常规检查的场景仍有反例。 |
| 一致性 | 隔离证据链与分层、历史兼容和过渡设计一致。轻量分类比设计允许的范围宽。远端切换仍待验收。 |

### CRITICAL — 3.4 文档命令识别不完整

在独立 Git 仓库用原文作基线，每次只向 README.md 或 MANUAL.md 追加一个段落。分别向 scripts/ci_check.py 的 branch_check 传 dev、main 与前后提交，仅替换 run_suite 捕获范围。普通 `Install: uv sync --upgrade` 四次均选常规，新增下载链接在 safe_text_diff 被拒绝，普通说明文字可裁剪。下面两行分开测试，两个文件、两层共 8 次均误选 docs=True。

```text
Install: winget install Python.Python.3.12
安装时运行 **uv** sync
```

scripts/ci_docs.py:92–146 对单个 text 节点匹配固定命令集，遗漏 winget，强调标记又将命令与参数分开。影响是少跑本层常规检查，文档校验仍执行。建议按完整可见文本识别安装语义，不确定时回退，并将上述分层反例与纯事实正例一起固化。

### 资格链与回归结果

- 4.3 与 7.3。tests/test_ci_gates.py:437–560、616–690 使用真实分层入口和持久化报告，模拟托管平台及合并关系。第二层 dev 批次经第三层 PR 或队列候选，核对实际合入及首父范围、批次顺序、来源和附件原始摘要，再由 release_control.qualify 准入。缺失、空、非法和错误的等长摘要均拒绝，第二层附件过期或字节被改动也拒绝。模拟第四层通过 proof_for 生成 schema 4，继续核对候选和匿名 bootstrap.audit。草稿与公开审批、单手册回填分别由 test_release_control.py 和 test_ci_flow.py 补充覆盖，未执行真实发布。
- 6.1。ci_platform 和 bootstrap 对缺少 managed_base、project_env 为假及混入其他层计数均拒绝。匿名侧通过独立固定值和公开证据核对候选、合入、四个作业、标签及五附件，无需读取私有附件或 main 推送报告。本地 v0.1.0（schema 2、四附件）及 v0.1.1（schema 3、五附件）标签提交和 uv.lock 摘要均匹配兼容矩阵，未重装历史包。
- 7.2。ci_transition 对 dev/main、正向/回退、旧/新/双方等待共 12 种组合均返回 retain-transition。
- 复跑上节同一离线命令，仅将临时路径末段改为 verify。295 passed，98 deselected，67.28 秒。定向回归未覆盖上述新增反例，未运行全仓业务测试。

### CRITICAL — 延后项与归档条件

8.1 待获授权后回读保护与审批基线。8.2 待受保护过渡 PR 和真实阻断证据。8.3 待逐分支绑定、刷新和回读。8.4 待实际合入、触发记录及真实候选只读准入核对。四项继续暂缓，隔离结论不替代远端验收。未更改远端、触发 CI 或执行发布。

OpenSpec strict、文档与本地链接检查、秘密扫描和 git diff --check 通过。核对路径后解除 236 个夹具符号链接，删除 .cache/align-gates（含独立 Git 夹具）并复扫确认不存在，资源清单已记录 removed。工作树列表无新增项，暂存区为空。

## 3.4 再次修复与隔离回归（2026-12-17，v0.1.2 候选）

上节 3.4 已解决。scripts/ci_docs.py 保留逐节点及链接检查，新增大小写不敏感的 winget 匹配，合并同一段内的正文与行内代码，换行按空格处理。命中命令时比较整段可见内容，参数或安装目标单独变化也会回到本层常规范围。命令识别仍基于规则，未验证任意 Shell 语法。

在仓库根运行以下离线命令，第一条 pytest 在修改分类器之前执行，第二条在修复后执行。

```powershell
$env:UV_OFFLINE='1'
$env:PYTHONDONTWRITEBYTECODE='1'
uv run --frozen pytest -q -p no:cacheprovider --tb=line --basetemp=.cache/align-3-4/red tests/test_ci_manual_only.py -k 'install_prose_scope or prose_requires_regular'
uv run --frozen pytest -q -p no:cacheprovider --tb=line --basetemp=.cache/align-3-4/green tests/test_ci_manual_only.py tests/test_ci_flow.py tests/test_ci_gates.py tests/test_manual_gate.py
```

- 修复前退出 1，16 failed、12 passed、7 deselected。修复后退出 0，124 passed，94.50 秒。
- test_install_prose_scope 用独立 Git 历史，替换套件执行器捕获范围。两种命令分别加入 README.md 或 MANUAL.md，dev 和 main 共 8 次均选择常规范围。test_prose_requires_regular 另覆盖大小写、强调、换行和只修改参数。
- test_manual_backfill_through_two_pr_checks 隔离运行两层检查并读取报告，单手册事实回填均为 documentation。另对当前 MANUAL.md 在内存中仅替换 2 处提交、3 处摘要及 3 处大小，safe_text_diff 返回 True。该模拟不核实实际发行事实。
- 全仓 Ruff 检查及格式检查、Pyright、手册校验均退出 0。第 1–7 组完成 30/30，整体 30/34。第 8 组继续暂缓。未执行全仓业务测试、托管 CI、远端变更或发布。
- 清理前核实隔离根目录，解除 90 个夹具符号链接并删除 .cache/align-3-4，复扫无残留或新增工作树。OpenSpec 严格校验、文档链接与秘密检查、资源清单解析和 git diff --check 通过。

## Verification Report — align-four-tier-ci-gates（2026-12-17，3.4 修复后复核）

本节更新上次复核的结论。基线为 64cdd0f 加本地工作区变更，v0.1.2 候选。按 openspec-verify-change 对照 proposal、两份规格、design 和任务清单，实际远端配置与运行未核验。

| 维度 | 复核结果 |
| --- | --- |
| 完整性 | 第 1–7 组 30/30，整体 30/34。5 项新增、1 项修改均有实现，无删除或重命名。 |
| 正确性 | 6/6 项需求可映射实现。按文首 15 个 CI 场景和 7 个维护场景核对代码与测试，3.4 原反例已关闭。 |
| 一致性 | 五项设计决策与本地实现一致，沿用分层入口、独立核验和 pytest 标记。未发现新的本地阻断、警告或模式偏差。 |

### 重点证据

- 第 1–3 组。最终 pr-checks.yml:3–25 仅订阅 PR 和队列，ci_branch.py:14–164 绑定候选、环境和晋级，ci_suite.py:20–75 核对分类与执行数量。ci_docs.py:92–157 合并段内可见内容，ci_check.py:65–137 在选例前决定范围。test_ci_manual_only.py:74 的两个文件、两类命令和两层共 8 次选择均回到常规。test_ci_flow.py:17 的独立 Git 历史中，单手册事实回填分别得到 dev、main 的 documentation 报告，错误示例仍阻断。test_manual_gate.py:104–161 覆盖本层所需示例、校验器、契约及隔离调用。
- 独立补验仅替换 git show 读入内容。对当前 MANUAL.md 模拟回填发行文字与标签链接、2 处提交 SHA、3 处摘要及 3 处大小，safe_text_diff 返回 True。随后在回填版手册及原 README 各追加六种命令，覆盖 winget、强调的 uv、混合大小写、换行、参数强调及 .exe，12 次均返回 False。未写入手册。此结果仅证明分类，实际发布事实仍须独立核对。
- 第 4–6 组。ci_platform.py:207–255、352–470 核对报告、合入与有序 dev 摘要。test_ci_gates.py:500–560 分别串联 PR 和队列、附件过期与原始字节变化拒绝、release_control.py:108–158 准入及 schema 4、ci_candidate.py:29 的模拟响应与 bootstrap.py:337 的匿名核验。release.yml 的独立回归、冻结和两次审批按隔离测试核对。本地标签和锁摘要再次匹配 v0.1.0 的 schema 2 四件及 v0.1.1 的 schema 3 五件。两来源离线恢复和受管 Python 独立安装沿用文首隔离证据，未重跑实包往返。
- 第 7 组。ci_transition.py:22–54 与 test_ci_transition.py 覆盖过渡、等待保留及回退。过渡文件与最终文件用途不同，远端仍须按顺序核实绑定。

### 隔离执行

在仓库根设置 UV_OFFLINE=1、PYTHONDONTWRITEBYTECODE=1 后运行下列命令。退出 0，311 passed，98 deselected，129.42 秒。全仓 Ruff 检查及格式检查、手册校验和 OpenSpec strict 均退出 0。未运行全仓业务回归或正式第四层。

```powershell
uv run --frozen pytest -q --tb=short -p no:cacheprovider --basetemp=.cache/align-verify34 $(Get-ChildItem tests/test_ci*.py | ForEach-Object FullName) tests/test_release_control.py tests/test_manual_gate.py tests/test_standalone_maintenance.py -k 'not test_standalone_maintenance or anonymous_evidence or exact_matrix or evidence_must_cover or public_transport or bootstrap_rejects'
```

### CRITICAL — 仅剩四项暂缓任务

| 任务 | 另行授权后所需证据 |
| --- | --- |
| 8.1 | 回读保护、队列和审批基线，确认暂停与授权边界。 |
| 8.2 | 过渡 PR 及适用队列的真实通过与阻断记录。 |
| 8.3 | 逐分支核对新旧绑定、刷新候选、验证旧依赖退出和回退条件。 |
| 8.4 | 核对实际合入、触发次数、保护与真实候选只读准入。 |

本地 3.4 保持完成。四项远端任务未执行，整体暂不具备归档条件。

核对隔离目录后解除 238 个夹具符号链接，删除 .cache/align-verify34。复扫无本轮残留或新增工作树，资源清单已登记 removed。

## 8.1 远端只读基线与待审切换方案（2026-12-17）

本节更新前文的远端状态。18:28–18:29（UTC+8）对 origin 对应的公开仓库 tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp 使用 gh api GET。仅获准读取与记录，管理员权限不代表修改授权。未执行写请求、工作流调度、故障注入或合入。8.1 完成后为 31/34，8.2–8.4 尚未执行。

### 可复查的基线

以下路径相对仓库 REST 根。核对 branches/{branch}、branches/{branch}/protection、rules/branches/{branch}、rulesets（含父级）、rulesets/29681703 和 commits/{branch}/check-runs。两条传统保护接口均返回 Branch not protected（404），实际生效规则另由 Rulesets 确认。

| 项目 | 只读结果 |
| --- | --- |
| dev | 97da608745695ff1598c97e43ca65d545a123f80，未保护，有效规则为空。当前提交的 integration-dev 和 quality 均成功，来源 GitHub Actions（15368），均非 dev 必需项。 |
| main | 3abe8f0433e16db9ea16d6fd836b563ecf0b4185，默认分支。唯一活动规则集 main-release-protection（29681703）只含 refs/heads/main，无排除或绕过者。必须经 PR，审批人数 0，禁止删除和非快进更新。仅要求 quality，integration_id 15368，当前提交同来源成功。strict_required_status_checks_policy 为 false。 |
| 队列与合入 | 两分支均无生效的 merge_queue 规则，CI_QUEUE_TARGETS 未设置，未实测队列。两次 pulls?state=open 均为空，分支 SHA 未变。允许 merge、squash 和 rebase，自动合并关闭。没有普通合入冻结的证据，尤其 dev 仍可直推。 |
| 工作流与发布 | actions/workflows 下 pr-checks.yml（418125227）、release.yml（419727928）均 active。actions/variables 共 0 项。按远端 main 对应提交的 release.yml 及 release_control.py，FOUR_TIER_RELEASE_ENABLED 未设，准入关闭。release.yml 的 waiting、in_progress、queued、requested、pending 各为 0。未禁用工作流。 |
| 环境 | environments 及各自 deployment-branch-policies 显示 release-draft、release-publish 各仅允许 main 分支，各由同一仓库所有者审批，允许自审，管理员不可绕过。保持两次独立审批，不需更改环境。 |

按远端 SHA 使用本地已有 Git 对象复核。两端树均为 c4969047368fbc6f7c166e8073d0c24905e89788，main 独有 20 个提交且全是合并提交，dev 独有 0 个。文件相同不能满足严格基线的祖先要求。旧 main 的 quality 依赖 dev 推送的 integration-dev，后者虽无规则绑定，过渡期仍须保留。现有成功记录不能替代新检查。当前功能分支另有未入 dev 的维护工具提交，切换前须明确交付范围，避免夹带。

### 最小切换顺序（仅供审阅）

1. **准备与冻结。** 获授权后重读快照，维护者确认暂停普通合入、直推和发布，只推进迁移 PR。保持开关未设、审批环境与队列不动。为 dev 首次建立仅限该分支的 PR 保护，禁止强推及删除，无绕过，不要求额外人员批准。保留 main 原规则。不能限制并发写入或无法确认来源即停止。
2. **过渡 PR。** 从当前 dev 分出独立 feature 分支，在该分支合入当前 main 的祖先历史并核对树无意外差异，再加入经审阅的迁移内容。按 ci_transition.py 生成过渡工作流，保留旧检查及推送输入，按门禁说明保存最终版本。经 feature → dev、dev → main 两次 PR，均只用双父 merge commit。这样可满足 main 最新基线，无需直接快进 dev 或额外同步 PR。若有实际内容分叉，改走受审同步 PR 并重新验收。
3. **逐支验收与绑定。** 在各自 PR 合入前，先观察 dev-unit-component（单元、组件），再观察 main-contract-integration（契约、集成）。逐项核对 GitHub Actions 应用 15368、工作流 ID 和受审定义、最新候选、实际计数和附件。应用 ID 单独不能证明工作流身份。取得有效证据后逐支添加对应必需项及严格最新基线，回读规则，刷新候选再核对。main 保留 quality 并行。缺失或失败必须阻断，正式仓库只观察自然发生的阻断，不人为注入。没有实证就保留过渡状态，另行申请隔离演练授权，模拟不替代正式证据。
4. **退出与验收。** 两支新绑定和实际合入证据均可靠、无在途等待、新 main 已独立验证 dev 证据后，只撤 main 的 quality 必需项。dev 无旧绑定可撤。再走一轮受保护的双 PR 移除旧推送路径，每轮 feature 均先包含最新 main 历史。核对新 PR 运行、实际合并父链及树、推送不重跑、审批仍生效，以真实第三层候选只读核对准入，分别记录真实与隔离结论。保持发布关闭。
5. **停止与回退。** 任一 SHA、保护、来源、等待状态或证据不符即冻结，不撤现有保护。需恢复时另按授权先恢复旧推送输入、核验旧 quality，再恢复旧绑定并回读，最后才考虑撤替代项。不得以关闭保护或空检查解锁。

授权拆分为准备与过渡 PR（含 dev 初始保护、切换范围、提交推送和 Actions）、新增严格绑定、撤旧与收尾 PR。隔离故障注入、回退写入、第四层和公开发布均不在本次授权内。

## 8.2 过渡准备（2026-12-17）

获准将维护提交 64cdd0f 与 CI 迁移一并交付，合入 dev 后只开 main PR。dev 旧矩阵没有 sources，缺少 bootstrap.py，维护提交提供两来源及匿名核验基础。复读两分支 SHA 与 8.1 相同，无在途 PR，发布开关未设置。已建立并回读 dev 规则集 29795011，仅限 dev，要求 PR，禁止强推、删除，无绕过者，不要求额外人员批准。main 规则集 29681703 和 quality 保留。合并 main 历史后 47db09e 与维护提交树一致。

保留最终文件 scripts/ci_final.yml，实际使用 ci_transition.py 生成的过渡定义。沿用上文组合命令，临时目录改为 .cache/align82，311 passed、98 deselected，84.54 秒，退出 0。Ruff 检查及格式、Pyright、手册校验和 OpenSpec strict 均退出 0。未执行故障注入或发布。远端结果须另行回读。

## 8.2 正式仓库过渡验收（2026-12-17）

相对原 dev 的 69 个文件经敏感信息扫描和差异检查，保留相关规范片段，未纳入现场报告及无关工作区变更。清理前核对 .cache/align82，解除 238 个夹具链接并移除目录，复扫无新增工作树。远端报告只在内存中校验和解析。工作流 ID 418125227，检查来源 GitHub Actions 15368，以下均为首次尝试，未人为注入故障。

### dev 过渡 PR 与合入

- [PR #46](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/pull/46) 的基线为 97da608745695ff1598c97e43ca65d545a123f80，源为 28e1f2f700464a0a545d9b522b9f60ca3674c45c，候选为 db39c4a38ffa0dec8c892b6fc7bc2a6d2a1d43fd。[第二层运行](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50033498032) 的 dev-unit-component 作业 154237036733 成功，常规范围 223 单元、445 组件，均全选全通过。旧作业在 dev PR 不适用。schema 3 报告 SHA-256 为 1f7ee6bbf2152265287f85a5d3ddcca2bc2408c1b9e12d835006895f984a19a0。
- 按源 SHA 限定合并，dev 合入提交 4d0a9072fadae8ca064a1508cf32fffe23ae0442 与候选父链一致，树均为 d4528a6039763f269c759beeca51eced9e920a17。单独核对 landed、构建输入及工作流引用通过。[旧推送运行](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50033782925) 的 integration-dev 作业 154238022872 成功，223 单元、445 组件通过。该运行只保留旧门禁输入。
- 完整只读命令 `python scripts/ci_platform.py dev 4d0a9072fadae8ca064a1508cf32fffe23ae0442` 退出 1。合入后按源提交查询只有上述 PR 运行，但运行列表、单次运行、尝试和检查套件的 pull_requests 均为空。源和合入提交的关联 PR 端点都返回 #46。ci_platform.find_run 无法建立关联，报告 Missing correlated run。独立核对不能替代完整核验。

### 历史关联反例与修复验收条件

旧运行 49976024885 创建于 04:29:08 UTC，head_sha 为 97da6087。开 #47 前，运行列表中的关联为空。#47 创建于 10:42:00 UTC。随后同一旧运行在详情及按原 SHA 筛选的运行列表中均返回 #47，嵌套源已变为 4d0a9072，与运行的 head_sha 不一致。该现象证明关联字段不稳定，不能将其当作历史快照，也不能仅因字段为空就接受同 SHA 的任意成功结果。

应复核 ci_platform.py 的 find_run、verified_merge 及 bootstrap.py 的 workflow。建议以平台可核实的合入关系、受审工作流及候选记录联合证明唯一归属，保留对同源多 PR、错误基线、混批、旧尝试、伪造报告和队列歧义的拒绝。补测空关联与后续 PR 污染历史两种响应，发布端和匿名端分别核实。该方案未实施，匿名端风险来自静态核对，未发布实测。

### main 并行检查与停止点

[PR #47](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/pull/47) 仅供验收。基线 3abe8f0433e16db9ea16d6fd836b563ecf0b4185，源为 #46 合入提交，候选 0e56145daea7d7a3b5ad7fbae2d00e046b534f09。父链与树已核对。[运行 50034100570](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50034100570) 两个作业同时启动，常规范围各执行并通过 213 项契约和 164 项集成测试，无跳过。两份附件的归属和 ZIP 摘要已核对，手册校验均退出 0。

| 作业 | 报告 SHA-256 | 判定 |
| --- | --- | --- |
| quality 154239110534 | 4d2f5efa1c90e07046ac610ee38f246712ba3c97a16a8a29f1950cab44740d81 | schema 2，测试及旧晋级均通过 |
| main-contract-integration 154239110947 | 0ef179e6398390a421b4f840575da78317adc787bd10e894cb5901d2164b27fe | schema 3，identity 与 layer 成功，promotion 退出 1。作业日志确认 find_run 抛出 Missing correlated run |

整次运行失败。#47 保持 open、未合入，状态 unstable。main 仍只强制 quality；新门禁失败不等同于保护规则已强制阻止合并。不得手动合入。dev 新保护只要求 PR 并禁止删除及强推，尚无新必需项。保留全部旧输入和原审批，发布开关未设。未启用队列，未取得 dev 自然阻断或 main 新门禁完整通过证据。4.2、6.1 重开，8.2 部分完成，8.3、8.4 不推进。验收后的记录为本地修改，未直接写入受保护分支。

## 2026-12-17 · 4.2、6.1 历史 PR 关联修复（本地）

基于 28e1f2f 的工作区，目标 v0.1.2。以上 8.2 记录是修复前的远端事实。本次仅重放字段和合成响应，没有重跑 #47。

- #46 的运行 50033498032 在合入后丢失关联。运行列表先按工作流、事件、源 SHA、源分支和原 PR 时间窗口定位。空数组仅在源提交能唯一对应原 PR、基线及合入父链一致、报告引用精确指向原 PR 且运行和尝试均可核对时接受。字段缺失仍拒绝。
- 49976024885 的关联后来指向 #47，不能作为 #47 的证据。只有单独核实后来 PR 在原 PR 合入后创建、同仓同分支且源 SHA 不同、关联的源与基线都与后来 PR 一致时，才允许按原候选继续核验。较新失败不得回退，保留仅元数据作业例外。队列不使用此规则。
- schema 4 冻结原候选工作流引用。发布控制端和独立匿名引导端用同一组响应核对接受与拒绝结果。测试覆盖同源多 PR、无法证明的后来关联、错误基线或父序、混用尝试、作业失败和记录漂移。实际编号及 SHA 的精简用例使用模拟的 PR 打开边界和尝试启动时间，未将其当作平台实测。匿名端未在正式发行中实测。

### 隔离验证

使用 uv run --frozen pytest、禁用缓存插件及独立 basetemp。以下通过项退出码均为 0，范围重叠，不合计。

- 初轮定向 96 项通过。扩充后 113 通过、1 失败，模拟较新失败运行缺少详情路由，补齐后含元数据和清单尝试校验共 116 项通过。
- tests/test_ci*.py、test_release_control.py、test_manual_gate.py 和 test_standalone_maintenance.py 的 anonymous_evidence、exact_matrix、evidence_must_cover、public_transport、bootstrap_rejects 选择集共 331 通过、98 未选，89.88 秒。
- 随后仅增补现场编号精简用例。首次收集因测试说明引号缺失失败。修正后重新运行 test_ci_gates.py 与 test_standalone_maintenance.py 的 anonymous_evidence 选择集，117 通过、121 未选。Ruff 全仓检查及格式检查（290 文件）、Pyright（0 错误及警告）、手册检查及 OpenSpec 严格校验通过。
- 8.2 仍需受保护候选实测。未修改远端、合入 main、撤销旧保护、故障注入或发布。未执行第四层全量验收。
- 已核对并清理 .cache/align-history 下的夹具链接与测试目录。复扫路径不存在，未新增 worktree。资源清单已标记 removed。

## 2026-12-17 · 8.2 过渡修复前只读复核

在 dev 仍指向 #46 合入点时，`uv run --frozen python scripts/ci_platform.py dev 4d0a9072fadae8ca064a1508cf32fffe23ae0442` 退出 0。关联原 PR #46、候选 db39c4a38ffa0dec8c892b6fc7bc2a6d2a1d43fd、运行 50033498032 第 1 次尝试及作业 154237036733。报告 SHA-256 与上文一致。dev 规则集 29795011 要求 PR，禁止删除和强推。main 29681703 仍绑定 quality（15368）。#47 仍需新候选实测。

## 2026-12-17 · 8.2 合入 dev 后的双门禁实测

[修复 PR #48](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/pull/48) 以 #46 合入点为基线，源 14c59bb5b4fd452c0896d53fe8c4668e13722b76。候选 f91e3c33bbc52cd7eafe76a85528219c73072e44 与实际 dev 合入 c4af5be92237c93e1befb1378a59f2af677fb56b 的树均为 b8ab8da0c632314e3688e97dffb40c75a7f0c408。实际双亲依次为基线与修复源。合入后 ci_platform.py dev 对新头完整核验退出 0。

[PR #47](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/pull/47) 自动刷新，main 基线 3abe8f0433e16db9ea16d6fd836b563ecf0b4185、新 dev 头依次为候选 ef357a0b99f25ec0d34b2c42d4bd52e0688eb467 双亲，树同上。以下均为 GitHub Actions（15368）首次尝试，常规范围通过。已在内存核对附件归属、ZIP 摘要和报告，无本地下载遗留。

| 运行及作业 | 通过范围及晋级输入 | 报告 SHA-256 |
| --- | --- | --- |
| [#48 dev-unit-component](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50037890721/job/154252156705) | 223 单元、466 组件 | 3b4314425fdc990853d949365ed47d7e68ae24fd78768d9541d274114ed1fcf4 |
| [dev 推送 integration-dev](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50038247973/job/154253373484) | 223 单元、466 组件，旧链输入 | f5e11a76e8f003a51c038477ca92c9752e974e7ac21920ddc9afd24fba28a8a1 |
| [#47 quality](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50038257519/job/154253406555) | 213 契约、164 集成，promotion 退出 0，绑定 50038247973 | 571c104e2e6a2bf566f741d6a7cf5d98a7e085563cf51fed3b959e62066ac0bd |
| [#47 main-contract-integration](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50038257519/job/154253405850) | 213 契约、164 集成，identity、layer、promotion 均退出 0，integration 按序精确匹配 #46、#48 报告摘要 | 5b56691af47c48c3514eef23942ca517e65fd45528628c5a0dc6b52eb3f05b22 |

较早读取时 #47 附件尚未生成，以上使用完成后的结果。Actions 提示三个固定 Action 从 Node 20 转到 Node 24 执行，本次未阻断。#47 回读 OPEN、CLEAN，未合并。main 仍只要求 quality，dev 未绑定新检查。此前 #47 的晋级失败证明作业失败，不能证明保护强制阻断。8.2 仍缺 dev 自然失败样本，队列未启用。未变更保护、注入故障或发布。合入后记录仅保存在本地，避免再次改变候选。

## 2026-12-17 · 8.2 例外与 8.3 阶段 A

维护者接受 dev 自然失败尚无样本，后续首次出现时补录，未注入故障。#47 首轮晋级失败早于规则绑定，不能作为平台强制阻断证明。过渡记录按 8.2 收口，阶段 B 单独观察等待与成功。隔离运行 test_ci_gates.py 中 no_promotion_with_bad_dev_report 和 same_candidate_decision，12 通过、77 未选。手册、文档链接、敏感信息、严格 OpenSpec 和差异检查通过。

以 #47 源 c4af5be、基线 3abe8f0 为前提逐项读回规则集及生效分支规则。dev 29795011 从无必需项增加 dev-unit-component（19:18:04 +08），main 29681703 保留 quality 并增加 main-contract-integration（19:18:14 +08）。来源均为 GitHub Actions 15368，strict_required_status_checks_policy 均为 true。原分支范围、PR 要求、删除和非快进限制、空绕过列表不变。#47 刷新前已列两项必需检查。未开启队列或发布。阶段 B 将核对新候选与合并状态。

## 2026-12-17 · 8.3 阶段 B 实际候选观察（UTC+08）

[PR #49](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/pull/49) 基线 c4af5be92237c93e1befb1378a59f2af677fb56b、源 743369b5b3f6a86ee3a8955cd68c606636503e4e、候选 cc54d51887c21a6f54fe725c547b98dc47bf5b11。非草稿、无冲突。19:18:56 必需 dev-unit-component 排队、19:19:07 运行中均为 BLOCKED，19:20:44 同候选成功且 CLEAN。按源 SHA 限定正常合入 dev，实际 c452d93dac379c11aa3b0cc2e09a5f533e354355 父序匹配。合入后 ci_platform.py dev 只读核验退出 0。

- [第二层 50040667221](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50040667221/job/154261690416) 作业 154261690416，来源 15368，223 单元和 466 组件通过，报告 SHA-256 e4d4074d866ae2be3247b57a05d4fb6dc19e24ff322e90454c2539a37a7759d2。
- [旧 dev 推送 50041043915](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50041043915/job/154262979911) 同范围通过，verified_push 核实成功。报告 SHA-256 4ba048095002c525df383ef583198c0817f680908310974d98f3a5fea6a240a0。
- #47 在 19:21:04 刷新时暂为 UNKNOWN，不能认定缺失检查已阻断。19:21:11 候选 8d3dfbb0983fc938dcf68d41c09fde7fa094c217 已生成，两项必需检查运行中，非草稿且可无冲突合并，状态 BLOCKED。父提交依次为 3abe8f0433e16db9ea16d6fd836b563ecf0b4185 和本次 dev 合入，候选树与 #49 候选及实际 dev 树均为 7db93ad65f714898789dc26e586e0aade638a052。19:22:26 旧 dev 推送已通过，#47 仍受阻。

19:28:22 同一 #47 候选的 quality 成功，唯一未完成的必需项为 main-contract-integration，合并状态仍为 BLOCKED。19:28:26 连续读数跨越新检查完成时刻；19:28:39 再读两者成功，状态 CLEAN、OPEN。两作业来源均为 15368，分别通过 213 契约、164 集成。核验第 1 次尝试附件归属、ZIP 摘要、候选 SHA 及晋级输入，均匹配。

- [旧 quality](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50041052562/job/154263010222) 报告 SHA-256 724f2919d70e2d0c5cdb920e3e94b4fc982d4e5489610a9a962260fa74ebbbcd，晋级绑定 50041043915。
- [新 main-contract-integration](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50041052562/job/154263009647) 报告 SHA-256 694ace7fc877aa55f8b7474ef57714e3c786e7d82f083b4ec12da169c0a6294b，晋级按序匹配 #46、#48、#49 的第二层摘要。

结论：两分支均实测等待阻断和通过后放行。最终回读严格基线启用、必需项与阶段 A 相同。未制造缺失、失败、基线落后或队列场景，不据此宣称已实测上述情形。保留旧保护和推送路径，未合并 main、未发布，开关未设。阶段 B 结果本地留档，避免再次刷新 #47。观察进程已结束，附件仅在内存核验，.cache/align-bind8 已清理并复扫。

## 2026-12-17 · 8.3 C1 解除旧晋级依赖

保留旧 layer 测试和双 push。旧 quality 的 promotion 改用第二层候选链，仍在验证前后比对平台候选。test_ci_tier、test_ci_transition、test_ci_gates 共 120 项通过，覆盖缺证、超时、混批、过期尝试及拒绝推送依赖。Ruff 检查与格式检查、Pyright 通过。

### C1 远端与 C2 规则回读

[PR #50](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/pull/50) 源 b19c91099949ee18090c9fd76e60c98b50df949d，第二层 50043171540（154270326519）226 单元、466 组件通过，报告 6b163997515503afa074a5b3cde1db1f607ac4a0bd88bdbf0fb1316d7977c4e0。dev 合入 b01579d0d2262aab75113f65a79f07f700381a00 和候选 110b6275e05cb77d4822ee8c9d330e8b56f82db6 树均为 afb90fa0e8695f386917aa040bf765545237e716。旧推送 50043462847 仍成功，但已不再用作晋级输入。

[#47 双门禁 50043471515](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50043471515) 候选 c2f6a4fd9c139e6a3b917649821a4434090f184b 同树，两作业都通过 213 契约、164 集成。已核对第 1 次尝试的 ZIP、作业、候选和晋级摘要，quality（154271345457，1877459cc25ba646cf4364114d99b0c24906fa585728699aff144ae6cf6da62a）和 main-contract-integration（154271345102，d42f3c2ecf1268260b0ba12093981c54148535a1ddcc31d4a47590aee574d085）都精确引用 #46、#48、#49、#50 第二层报告，顺序一致。Actions 提示三项固定 Action 从 Node 20 转由 24 执行，未阻断。

仅有 #47，CLEAN，无排队、等待或执行中运行。19:43:34 +08 更新规则集 29681703，仅删除 quality（15368）绑定。回读规则集及实际生效规则，两分支均保留强制 PR、禁止强推和删除、严格基线及各自新必需项（15368）。19:43:39 #47 仅要求 main-contract-integration，成功。回退时先恢复可运行的过渡文件和旧检查，再经授权重新绑定，保留新保护。

### C3 隔离验证

活动 pr-checks.yml 与原最终模板 Git 对象同为 dbcbf8d0184b89570d988daa6c3605734ee4f3b2，仅含 pull_request 和 merge_group。移除冗余模板，保留过渡生成器和历史测试。恢复过渡阶段时同步恢复 C1 版本的模板和测试选择逻辑。三组门禁测试 120 项、手册及回填测试 49 项通过。Ruff 和 Pyright 通过。C1、C3 分别使用同一隔离根，分轮清理。

### C3 远端最终单门禁（2026-12-17 UTC+08）

[PR #51](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/pull/51) 源 4ad6e7f8ece582b7ec3f51b8d7298b72d514128f、候选 ccdfe5d8b75dd81cdfe4b770bd4bea10fee715aa。[第二层](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50045302969/job/154277669475) 仅 dev-unit-component，226 单元及 466 组件全部通过。报告 SHA-256 1e8fbec33066b97d11e635092d6847ca8478a532a0973a9d9915c1371c00aa5d。按源 SHA 合入 dev，实际 4e193ebcb57c91ebfdbd3c17ec606526258c257f 父序为 #50 合入及 #51 源，树与候选均为 21a6dd0a40ede38b039b5c2e507ac3db39d862dd。

[PR #47 最终检查](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50045633779/job/154278808968) 的 df4e2f25ebb16fadf1a4e07576866381de4d6672 父序为 3abe8f0433e16db9ea16d6fd836b563ecf0b4185 及上述 dev 头，树与 #51 相同。19:47:41 必需项排队时 BLOCKED，19:55:55 回读 OPEN / CLEAN。仅 main-contract-integration，213 契约及 164 集成全部通过。已比对作业、ZIP 摘要与 schema 3 报告（SHA-256 80fd7f7ed6eeea56a97210b2e6268b2e8c9541762b3d1bf0a8b8bde54327acb7），晋级按序精确引用 #46、#48、#49、#50、#51 报告。

按 #51 源及 dev 实际合入 SHA 分别复查运行，各只有上述一次 PR，无 push 运行。两分支各仅要求本层检查（15368），严格基线、PR、禁止删除及强推仍有效。两审批环境仍有审核和分支限制，发布开关未设。未回退、未注入故障。Node 运行时提示仍在。测试缓存已复扫清理，远端附件在内存核验。最终验收记录留在本地。main 未合入，不能据此宣称 main 推送与实际发布准入实测通过，留待 8.4。

## 2026-12-17 · 8.4 合入完成，正式资格只读核验阻断

- 合入前 #47 为 OPEN / CLEAN，非草稿、无冲突。唯一必需项 [main-contract-integration](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50045633779/job/154278808968) 来自 15368，首次尝试成功。重新核对候选报告归属、ZIP 和上节摘要、377 项测试及五批晋级摘要均匹配。按完整源 SHA 限定，以普通 merge 合入 [#47](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/pull/47)。
- GitHub merged_at 为 11:58:02 UTC。main 实际提交 018b6864a90665a27b0cf1ecbc3a11c980b47bbe，双亲依次为 3abe8f0433e16db9ea16d6fd836b563ecf0b4185 和 4e193ebcb57c91ebfdbd3c17ec606526258c257f。与候选 df4e2f25ebb16fadf1a4e07576866381de4d6672 的树均为 21a6dd0a40ede38b039b5c2e507ac3db39d862dd。main 与 dev 树差异为空，不同步。逐项核对八项构建输入对象、项目与锁版本 0.1.2 一致；报告为 Python 3.12.14、uv 0.12.9。
- 19:58:11、19:59:21、20:00:25（UTC+08）按合入 SHA 查询 Actions 运行及检查均为 0，按 main 分支、push 事件和合入时间再查为 0。dev 及 main 严格基线分别要求 dev-unit-component 和 main-contract-integration，来源 15368。两审批环境仍要求审核并仅限 main，仓库开关未设。未执行 workflow_dispatch、第四层、标签或发布。
- **真实资格不通过**。用本地与 main 一致的核验代码，仅调用 release_control.qualify 的只读函数，传官方仓库及实际 SHA，未伪造发布运行。两次均退出 1，ci_platform.verified_merge 抛出 Wrong PR。源 4e193eb 的 commits/{sha}/pulls 只列 #51（其合入点正是 dev 源），没有 head 为源的 #47；运行关联为空。实际合入 018b686 的同一查询返回 #47，按 closed、base main、同仓 dev 查询再精确筛选源也仅得 #47，landed 独立核验通过。精确工作流引用正确，_historical_pr 对源关联返回 false。
- **匿名端诊断**。内存使用真实报告和合入字段组装候选，直接沿用原报告的字段类型时先报 EVIDENCE_MISMATCH；按资格格式使用平台整数运行、尝试和作业 ID 后，bootstrap.check_candidate 通过公开 HTTPS 在历史归属检查报 UNRELATED_RUN。没有生成或消费真实新 Release 资格文件。
- **隔离样例**。test_ci_gates、test_release_control 和 test_standalone_maintenance 中 public_chain、historical_link_parity、same_candidate_decision、release_pipeline、anonymous_evidence、evidence_must_cover_every_origin_and_batch 选择集 84 通过、197 未选，退出 0。既有模拟成功不能抵销真实失败。
- **后续修复条件**。两端须区分源本身是上一条 PR 合入点和源指向目标 PR 的情形。增加 #51 → #47 真实形态回归，结合实际落地关联、唯一同源 PR、双亲与受审运行交叉证明，保留歧义、缺证及混批拒绝；受保护合入后再核验。8.4 保持未完成，发布继续关闭。

本轮 .cache/align-qualification 已清理并复扫，未新增 worktree，远端报告仅在内存读取。结论及资源清单留在本地。

## 2026-12-17 · 8.4 #51 → #47 本地修复与真实只读复验

上一节为 main 原代码的失败记录。本节只用工作区修复后的核验器读取同一远端提交，未改写 PR、报告、标签、分支或发布设置。

- 现场复读 dev 源 4e193eb 仅关联 #51，而 main 合入 018b686 仅关联 #47。直接关联路径保留。仅当唯一源记录证明同仓 dev 合入、上游 PR 身份与目标不同、时间及父序匹配时，交叉比对 main 合入关联和同仓 dev → main 完整分页列表中的唯一精确源。两端采用相同十页限制，每页 100 条，最后一页仍满时拒绝。原有受审运行、尝试、工作流、报告和父链校验继续适用。
- **真实远端数据、本地核验器**。最终版本确认 main HEAD 为 018b6864a90665a27b0cf1ecbc3a11c980b47bbe。调用 release_control.qualify 只传仓库与提交，返回 0.1.2 和预期标签 v0.1.2。核对候选 df4e2f25ebb16fadf1a4e07576866381de4d6672、运行 50045633779、作业 154278808968、上节报告摘要、#46/#48/#49/#50/#51 五批有序摘要及八项 Git 输入对象全部匹配。树 21a6dd0a40ede38b039b5c2e507ac3db39d862dd，报告工具链 Python 3.12.14、uv 0.12.9。将实际返回的 main 证据直接传给独立 bootstrap.check_candidate，匿名 HTTPS 查询通过，整个进程退出 0。首轮及补强时间、身份和分页边界后的最终复跑均通过。
- **隔离回归**。新增 20 组双端样例，含第二页命中、历史截断、缺失或重复关联、同源歧义、伪造身份、错误基线及双亲、混用尝试等。初次未创建临时父目录导致 107 项 setup 错误；建目录后 105 通过、2 失败，原因是夹具为同一 dev PR 的两个端点提供不同合入时间。统一夹具后 107 通过，补强后 test_ci_gates.py 109 通过。
- **扩展回归**。uv run --frozen pytest 覆盖 test_ci*.py、test_release_control.py、test_manual_gate.py，及 test_standalone_maintenance.py 中 anonymous_evidence、exact_matrix、evidence_must_cover、public_transport、bootstrap_rejects 子集。355 通过、98 未选，80.12 秒，退出 0，含上述定向用例。全仓 Ruff 检查及格式检查（290 文件）、Pyright 零诊断、手册、文档链接及秘密扫描、OpenSpec 严格校验和差异检查通过。
- **边界**。8.4 的本地修复和只读准入复核完成。main 仍是修复前代码，不能据此直接发布。后续须经受保护 PR 交付修复，并重新核验新的合入 SHA。未执行第四层、未生成正式资格文件、未实测新 Release 的全套匿名验收。发布开关未设置，dev 自然失败等已知限制保留。

本轮复用 .cache/align-qualification 路径，已清理并复扫，清单为 removed，未新增 worktree。

## 2026-12-17 · 8.4 修复交付及新 main 只读复验通过

原 main 仅比 dev 多一个等树合并提交。本地 feature/verify-dev-merge-source 从 dev 分出，先在功能分支快进至原 main。仅提交 7 个修复及记录文件，未包含其他工作区改动。提交前重跑 test_ci_gates.py 109 项通过，Ruff、格式检查、Pyright、手册、OpenSpec、暂存差异与敏感信息检查均通过。复用的 .cache/align-qualification 已清理并复扫，无新增 worktree。

- [PR #52](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/pull/52) 源 c8e474f6a128f37b299155e23326201a09a46da0，基线 4e193ebcb57c91ebfdbd3c17ec606526258c257f，候选 7a952fc8efb3147c5c82566d1de148ea6e11ae4b。[第二层运行](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50049485691/job/154291948260) 第一次尝试通过 226 单元及 486 组件，报告 SHA-256 7f6cc26874ab60714077e0b909340b355de8bf3528011c54ed6d17f19626f325。合入 dev 为 102b384de3af93f37950ab4fc56d00e639ce5bc4，父序、树和 ci_platform.py dev 只读复核通过。
- [PR #53](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/pull/53) 基线 018b6864a90665a27b0cf1ecbc3a11c980b47bbe，源为 #52 的合入提交，候选 88889c2de46b9021b0e79b82738bc652da16382f。[第三层运行](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50049990645/job/154293669112) 第一次尝试通过 213 契约及 164 集成，报告 SHA-256 082071605269215620de17d635d80a868f73c218d6e0fc78fd95f82d31da8a9e。两层均按候选核实作业、附件摘要和报告。此次第一父链仅新增 #52，晋级摘要与该报告完全一致。
- 20:19:47 UTC+08 正常合入 main，实际提交 3a33775d5e290478237ef7ea5c89eaeb015b526d。双亲依次为原 main 和新 dev。两次合入与对应候选的树均为 6a3788e5685fc42d440eaf427db3707f11d7769c。按功能源、dev、main 三个 SHA 分别查询，仅前两者各有一次上述 PR 运行，main 零次，未出现 push 重跑。
- 真实反查 dev 源仅返回 #52，main 合入仅返回 #53。核验代码与新 main 一致，release_control.qualify 只读核实当前 main，命中 #53 的候选、运行、作业、报告和 #52 晋级证据，八项 Git 输入匹配，Python 3.12.14、uv 0.12.9，版本 0.1.2，预期标签 v0.1.2。将返回的同一候选直接交给 bootstrap.check_candidate，经匿名 HTTPS 通过，进程退出 0。此前修复未交付的限制已解除。
- 仅证明该 SHA 的第三层准入，未执行第四层、创建标签、发布或验证新发行附件。两次 Actions 仍提示三个固定 Action 从 Node 20 转由 24 执行，未阻断。此合入后记录留在本地，不改变已验收的远端提交。

## 2026-12-17 · align-four-tier-ci-gates 归档前复核

按 openspec-verify-change 核对 proposal、设计、两个增量规范、任务、实现和验收证据。本轮只读查询 GitHub，复用上节已执行的隔离测试与两次候选运行，未重新执行全仓测试。

| 维度 | 结果 |
| --- | --- |
| 完整性 | 34/34 项完成，新增 5 项需求、修改 1 项，无删除或改名。 |
| 正确性 | 23/23 个场景均有实现及测试或切换证据，覆盖范围见下表。 |
| 一致性 | 工作流、两端核验逻辑、现行保护和实际合入链一致。未发现阻断或规范偏差。 |

| 需求及场景数 | 实现与复核依据 |
| --- | --- |
| 唯一层级 4 | `.github/workflows/pr-checks.yml:3`、`scripts/ci_branch.py:13`、`tests/test_ci_gates.py:42` 及 :100。核对本地开发、两个目标分支、同步与队列来源，工作流无 push 入口。 |
| 必需检查和裁剪 3 | `scripts/ci_docs.py:14` 及 :92、`tests/test_ci_manual_only.py:74` 及 :89、`tests/test_ci_gates.py:842` 及 :890。手册纯事实可裁剪，命令或不明确变更走常规检查，无效结果不得晋级。 |
| 合入与资格 3 | `scripts/ci_platform.py:272`、:329、:430、:514 和 `tests/test_ci_gates.py:605`、:721、:904。允许合并 SHA 变化，核实父序、树、输入及来源，拒绝缺证、歧义和混批。 |
| 第四层与公开证据 2 | `.github/workflows/release.yml:4`、:125、:155、:188 和 `tests/test_release_control.py:60`、:323、:401。检查显式入口、独立回归、同批冻结、安装失败阻断及两次审批。 |
| 切换及回退 4 | `scripts/ci_transition.py:1`、`tests/test_ci_transition.py:17`、:89、:103 及上文阶段 A 至 C。检查首次绑定、已批准例外、移除旧检查和回退条件。 |
| 匿名完整性 7 | `maintenance/src/seedance_maintenance/bootstrap.py:242`、:346、:512，`tests/test_ci_gates.py:509`、`tests/test_standalone_maintenance.py:118`、:698、:1145。核对无 push 资格、运行尝试及同批资产，拒绝篡改、限流缺证和历史规则越界。v0.1.0、v0.1.1 的直升及恢复依据隔离证据。 |

**远端复查。** dev 规则集 29795011 和 main 规则集 29681703 均生效，要求 PR 和最新基线，禁强推、删除，无绕过主体。各自仅绑定 GitHub Actions（15368）的 dev-unit-component 和 main-contract-integration。两个发布环境均限 main 且要求审批，发布开关未开启。#52 和 #53 均已合并，必需检查分别对应上述运行 50049485691、50049990645，首次尝试通过。三个 SHA 对应运行数仍为 1、1、0，未发现重复推送检查。

**只读准入。** 再次对 main `3a33775d5e290478237ef7ea5c89eaeb015b526d` 执行 release_control.qualify，匹配 #53 作业 154293669112、上节候选树、8 项输入和唯一的 #52 晋级摘要。匿名 bootstrap.check_candidate 对同一候选通过，退出 0。该结论仅对应此 SHA 的 v0.1.2 预期版本。

**结论。** 0 项阻断，0 项警告，1 项建议。可归档，归档时新增 ci-release-evidence 并同步 standalone-maintenance-cli 的“匿名核验发布完整性”。建议单独升级 `.github/workflows/pr-checks.yml:29` 起的三个固定 Action 至支持 Node 24 的固定提交，并核对两层运行及附件。dev 自然失败样本仍按已批准限制保留，未启用的队列仅有隔离证据。8.4 不包含真实第四层、打标签、公开发行或对新发行资产的实测，均留待单独授权。本轮未同步主规范或归档。

## 2026-12-17 · 归档完成

已将 [变更](../openspec/changes/archive/2026-12-17-align-four-tier-ci-gates/proposal.md) 按 spec-driven 归档，保留四项规划产物和 34/34 项已完成任务。归档前变更严格校验通过。新增 [CI 发布证据](../openspec/specs/ci-release-evidence/spec.md) 5 项需求、16 个场景，更新 [独立维护工具](../openspec/specs/standalone-maintenance-cli/spec.md) 的匿名核验要求，保留 3 个场景并新增 4 个。逐块比对 6 项需求和 23 个场景一致，主规范严格校验 16/16 通过。

归档沿用 #52、#53 的合入证据与 main `3a33775d5e290478237ef7ea5c89eaeb015b526d` 的只读准入结果。dev 自然失败样本仍缺失，合并队列未启用，队列行为仅经隔离验证。保留固定 Action 的 Node 24 迁移建议。**第四层正式发布待验证**，全量发布回归、冻结包验收、草稿与公开审批及新发行附件实测均未在本轮执行。未创建标签或发布。
