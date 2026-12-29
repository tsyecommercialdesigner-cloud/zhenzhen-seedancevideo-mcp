# 本地验证记录

基线为 dev 3b623d7，与 main ca3942e 同树。v0.1.3 是演练基线，不改写正式标签及既有验收事实。模板、独立维护源与旧清单按原版本处理。

## 1.1–1.2 基线与入口

| 原入口 | 新位置 |
|---|---|
| 1 环境、2 固定安装与初始化 | 下载、安装、配置 |
| 3 本地可用性、4 客户端 | 配置，保留三 Host、代理和隔离探针 |
| 5 排障、升级与回滚 | 使用、升级、维护。v0.1.0–2 分流，v0.1.1 旧工具仍需认证，旧清单按原工具 |
| 6 文件、7 资源、8 功能、9 注意、10 FAQ | 维护、使用、附录 |
| 验收记录、README、指南、脚本及测试 | 保留验收记录锚点，README 导航，更新手册指南、check_manual、提醒与对应测试 |

独立工作树初查无本任务缓存及环境。全局 uv 0.14.0 的原缓存缺 Ruff，改用项目隔离缓存及锁定依赖；维护演练另用经摘要验证的 uv 0.12.8。沿用 ci_simulation、ci_candidate 和 tests 中合成发行与实例夹具，分开目标、历史和错误批次。

## 2–3、6.1–6.2 · 公开路径候选演练 A

Windows PowerShell 7、Python 3.12.14、隔离 uv/uvx 0.12.8。目标为既有 v0.1.3 的 fe4815c3bebcdc9b28a65788905b97d49b9bada1，使用当前工作树的候选说明、合成 Schema 5 核验块与单独注入的测试摘要。没有把未提交手册冒充该标签原文。`git cat-file -s HEAD:maintenance/src/seedance_maintenance/bootstrap.py` 和同版标签均为 14804 字节，工作区 CRLF 不作发行长度。核验块未扩字段。

- 在新 pwsh 窗口移除账号变量、gh、全局 Git 配置及交互凭据，按手册文本提取准备、固定 clone、安装和协议块，仅替换测试安装路径和提示输入。Git 仅允许本地镜像，公开 GitHub 接口不可用。首次强制 uv 离线因缺 pywin32 缓存停在同步，保留目录，换新目录允许锁定包源后成功。命中上述 HEAD，`git diff --exit-code -- uv.lock` 为 0，入口 0.1.3，协议 2025-11-25、26 tools、resources/templates/prompts 均 0、local=ok；再执行拒绝已有目录。
- `ci_simulation.simulated_proof`、`ci_acceptance.notice` 和 `ci_candidate._exercise` 配合 `ci_network.observe`、Launches，模拟公开附件和 Git 传输，隔离用户配置，执行实际维护 ZIP 的 doctor、upgrade 和显式 rollback。采用同一演练 ZIP SHA-256 `932e9dde433c32145a124d7b28230bd97fa7aa6f713c170fc4aa9e7718022ee3`。安装按锁同步、CLI 十步含环境与协议复验，核对原提交、清单、备份 ID 及目标。使用夹具调用等价 CLI 参数，未用成员身份或真实发布证明。

| 原标签与提交 | 直升与回原版 | 注入切换中断、原版环境重建、拒绝覆盖新增产物及重复恢复 | 夹具 REST / GraphQL / offline |
| --- | --- | --- | --- |
| v0.1.0 `7b1535a2e2ab4898ec70b93b4f7b3dd49b782b16` | 通过 | 通过 | 0 / 0 / 0 |
| v0.1.1 `bcf986a5bccbaec911de29421358c7f9abbe1086` | 新实例全流程复跑通过 | 原实例恢复见下 | 0 / 0 / 0（完整复跑） |
| v0.1.2 `fdcedaf7bcb8658d5b64b8e0d1b1b4cd48ffaeeb` | 通过 | 通过 | 0 / 0 / 0 |

每组比对 .env、凭据绑定、库及初始化标记、SQLite（含历史任务，待执行队列为空，未演练带活跃任务切换）、托管素材和历史及当前产物的字节、权限和 ACL。新增文件保留并拒绝回滚。观察限应用请求、Python 子进程事件、本地 Git 适配和受控代理，含拒绝尝试。初装 Git 限 file，uv 访问依赖源，未对原生出站逐请求计数。未测整机、未做物理断网或 ETW，不将未观测范围计零。正式切换按风险规则另验。

v0.1.1 首次中断后的恢复进程返回非预期状态，未拿到具体根因。原提交已恢复。保留实例和原清单，按正文用本地核验块、离线工具及清单执行，首次 uv 写入临时 PE 资源拒绝访问。未放宽策略，使用相同材料和原清单重新准备独立启动目录，十步完成、ROLLBACK_OK 指向原 SHA 与同一 ID。不能据此认定两次原因相同，保留 Windows 偶发失败风险。

## 4–5、6.3 · 合成副本演练 B

- `tests/test_manual_deployment.py` 在临时 Git 对象库创建隔离标签，使用合成授权和固定提交。验证独占创建、原文摘要、重复准备保留追加记录、实际路径及固定提交链接、当前根锁变坏不污染版本依据、版本锁不符拒绝。无授权、缺失/冲突 owner、损坏、跨版、并发变化、路径越界、硬链接、真实 Windows 目录联接、模拟符号链接属性、错误链接及片段均拒绝。模拟 Write、Edit、MultiEdit、补丁、写前后和无关路径。无 Hook、手工或再次编辑均须显式复检。未改实际宿主。
- 隔离索引以 `git check-ignore` 和强制收录、改名标记反例验证。按实际跟踪输入白名单演练模板复制，前后合成记录不变，未运行外部模板同步。另建含合成私有目录的构建副本，按 Hatch 白名单执行 `uv build`，重建维护 wheel 并用 `build_maintenance.bundle` 复核锁定依赖与 ZIP。`uv run --frozen python scripts/check_manual.py MANUAL.md --assets .cache/buildcase/release` 退出 0。实际源码包、wheel、维护 ZIP 及内部 wheel、模拟校验清单和资格文件共五件无私有路径及标记。缺件及注入夹带拒绝。该独立构建批次不与 A 混用，无上传。
- 26 个场景已对照。手册 17 项中参数 2 项对应准备与拒绝，结构及成员操作 5 项对应六主题、Host 与工具示例，发布和切换其余 10 项按下表演练。工程 9 项中副本 4 项对应路径、归属、版本和分发，提醒及检查 5 项对应模拟事件、显式复核与本地 CI 分层。安装命令、三种配置、优化及收费提示、任务找回与复制示例按工具契约复核，未执行生成。

## 6.4 · 当版判定

| 输入及状态 | 去向与回退 |
| --- | --- |
| 本轮候选、仅 A、仅 B、跨版、证据过期或输入变化 | 保留原记录，暂停使用未核实内容。发行核实后执行必要的根手册回填，暂缓 dev 新功能，feature → dev → main 两轮独立核差，混入其他变更退出裁剪 |
| 同正式标签及完整提交、A 和 B 证据均有效 | 仅授权副本补事实并复验，不冻结 dev、不单独产生 Git 或 CI 动作。下版比对标签原文、副本及当前手册后脱敏复验 |
| 副本不可读、重组或校验有误 | 按可信材料重建已知事实并标缺口，必要时正常 PR 恢复匹配的公开说明和校验器 |
| 发行冲突、严重越权或数据风险 | 暂停推荐，按授权通知、独立纠错，不改标签或资产，必要时另发新版 |

正式 A 与 B 均待发布后验证，未切换。分别登记正式标签与完整提交、同批五附件和独立材料、环境及命令、逐来源结果、实际断网证据、授权副本与隔离复验结果、证据位置及未覆盖项。旧 v0.1.3 标签占位不补写。真实 Host、供应商及远端 CI 没有执行。

## 6.5 · 本地检查

- 原始 231 项中 230 通过，首次获取小节移除未被拒绝。补入口和包路径校验后相关 84 项通过。扩展后 98/100，上传目录夹带 pytest 自动夹具文件、Windows Git 长路径分别失败。改为独立上传目录、缩短专用 basetemp，保持拒绝规则。
- `uv run --frozen python -m pytest -q --tb=short tests/test_manual_deployment.py tests/test_manual_gate.py tests/test_ci_flow.py tests/test_ci_docs.py tests/test_ci_manual_only.py tests/test_ci_backfill.py --basetemp=.cache/t` 101 通过。新增回环传输用例 `uv run --frozen pytest tests/test_manual_deployment.py -k download_and_cache -q --tb=short --basetemp=.cache/dl` 1 通过，验证拒绝重定向、长度、内容与缓存变化。首轮包含的 `tests/test_standalone_maintenance.py` 无失败，覆盖混批、来源和恢复；未复跑全量业务回归。
- 第二层 unit/component，第三层 contract/integration，文档用例带 documentation。检查器及规范变更走常规层，缺失校验或异常阻断。公开检查仅合成副本。`uv run --frozen python scripts/check_manual.py MANUAL.md`、Ruff check、Ruff format --check（340 文件）、Pyright（0 错误与警告）、入口版本 0.1.3 和构建均退出 0。仅本地验证。

OpenSpec 严格校验及 git diff --check 通过。移除本任务隔离克隆、演练备份、临时工具与依赖、合成副本、测试输出和缓存。复扫未见残留，资源清单已更新。保留 feature/simplify-manual-and-local-deployment 开发工作树和未提交变更。

## 归档前复核 · 2026-12-21

**暂不归档。** spec-driven，复核前 24/24 勾选。两份差异规范共新增 2、修改 4，无删除或改名。逐项检查 26 个场景，6 项要求均有对应实现，4 项在当前阶段符合，2 项存在下列可复现缺口。按 AGENTS 重新打开 3.4 和 4.3，当前 22/24。未修改实现。

| 范围 | 对应证据与判定 |
| --- | --- |
| 公开参数、六主题（2+5 场景） | MANUAL.md:3–93、94–225、226–401、402–458，README 导航与配置、求助、历史入口一致。按原始字节先验独立摘要，固定仓库和引导长度，后续由引导器验证同批材料。当前示例正确，执行缺证的静态检查见 3.4。 |
| 真实发布结果、切换条件（2+8） | 手册差异规范:44–55、指南:17–34、410–444、上文 6.4。保留公开过渡与独立纠错，禁止跨版拼接。切换后记录内容缺口见 4.3。 |
| 副本隔离及版本、提醒与 CI（4+5） | scripts/check_manual.py:116–294、scripts/hooks/guard_manual_write.py、scripts/ci_check.py:94–145、tests/test_manual_deployment.py。归属、真实路径、固定提交引用、验证前后快照及拒绝夹带有实现与测试。提醒只覆盖模拟事件。共用校验器的命令语义缺口见 3.4。 |

### 归档前须修复

1. **3.4 · 校验器误放行错误操作。** 对原文只做内存替换，实际调用 validate，每项独立复现返回空错误列表。把 doctor 和 upgrade 的目标改成 `--expected-commit 待确认`、将 v0.1.2 回滚目标写成 v0.1.0、移除回滚停写确认均能通过。scripts/check_manual.py:462–473、504–525、537–558 只核对部分来源、关键字或参数名。补齐矩阵和必要实参绑定检查，允许正文保留待确认说明，拒绝执行块以占位值代替可信参数。另测摘要比较反向、允许自动重定向，也能单独通过静态检查，这两项沿用现有行为测试兜底，无需通用脚本解释器。
2. **4.3 · 副本无法按规范回填发行事实。** 手册差异规范:50–53 要求在适用记录填写 Release、完整 SHA、摘要及范围。scripts/check_manual.py:253–294 和指南:435 只允许固定项目、结论和日期。合成标签创建通过，追加“发布核对 通过 日期”通过，加入公开发行编号、标签、完整 SHA、摘要和范围被拒。owner.json 只有归属依据，另记详情无法满足副本内回填。保留原文与隐私限制，增加最小结构化公开事实区，检查与对应标签、提交、可信材料的一致性。用未回填的候选原文分别测试正常追加、复用、错版和敏感值拒绝。

**非阻断提醒**：tests/test_manual_deployment.py:21–32、111 和 tests/test_manual_gate.py:59 固定了当前版本、长度或替换值。下版更新时同步调整，或由版本元数据构造正例并独立生成反例。

### 风险及验证边界

- v0.1.1 不单独阻断归档。上轮保留原清单恢复成功且新实例全流程复跑通过；未把首次异常归因于后续 PE 拒绝访问。本轮没有复跑安装矩阵。若后续无法按原清单恢复或数据不一致，应停止推荐并复查。
- 正式 A、B 在 tasks 的 Workflow follow-up，未执行本身不阻断本阶段归档，但阻止切换到仅本地回填。须待同一正式标签、完整提交和有效输入下两项均通过；此前按公开过渡路径处理。
- 借用既有 Python 3.12.14 环境，显式指向本工作树 src 和 scripts，禁用字节码与 pytest 缓存。`python -B -m pytest -q -p no:cacheprovider --basetemp=.verify-six --tb=short tests/test_manual_deployment.py tests/test_manual_gate.py` 退出 0，34 passed。原始根手册 validate 无错误。额外反例为独立检查，不包含在 34 项中。未执行远端、发布、实际 Host 或供应商验证。
- OpenSpec 严格校验与 git diff --check 通过。已删除 .verify-six，复扫无本轮残留。未归档、同步主规范或改动项目索引。

## 3.4、4.3 修复及隔离复验（2026-12-21）

以上复核保留为修复前记录。两项已重新完成，本地 24/24。以 v0.1.3 为合成基线，不改写正式版本。

- 3.4。scripts/check_manual.py 按同版 matrix.json 核对目标、来源完整性、唯一性与逐来源回滚。检查准备变量、固定 clone、引导、离线启动、doctor / upgrade / rollback 的实参和顺序。tests/test_manual_deployment.py 的 test_reject_unsafe_execution_and_mapping 覆盖错配摘要、占位 SHA、缺停机确认、错误清单、反向比较、自动重定向及 v0.1.2 行错配、缺失、重复。采用当前模板的命令匹配，不推断任意脚本行为。tests/test_manual_gate.py 保留正文待确认正例。
- 4.3。指南第 7 节及 design 补充授权回填边界。test_release_copy 使用临时 Git 对象、独立摘要输入和合成发布者核验块。验证固定提交原文与既有脱敏行不变，追加 Release、完整提交、运行审批、引导与五附件长度和摘要、声明范围后可复验，重复运行字节不变。缺证、混版、额外字段、篡改、重复和并发变化均拒绝。合成摘要按夹具生成，不证明真实材料来源；正式操作必须另取可信摘要。
- 共用现有开发环境，只读借用依赖，uv run --offline --frozen --no-sync python -B -m pytest -p no:cacheprovider -q --tb=short tests/test_manual_gate.py tests/test_manual_deployment.py tests/test_ci_flow.py tests/test_ci_manual_only.py tests/test_ci_docs.py tests/test_ci_backfill.py --basetemp=.fix34/final 退出 0，104 passed（177.01s）。随后仅调整新测试调用方式解决 Pyright 参数展开诊断，并将首次写入改走命令行解析，定向 -k release_copy 退出 0，1 passed。未重跑全仓业务或安装矩阵。
- 根手册校验、指南两段 PowerShell 语法及 Pyright --venvpath ../.. 均通过（0 错误、0 警告）。离线缓存缺 hatchling 1.33.0，改用本次独立缓存从包源获取构建依赖，uv build 成功。源码包 105 项、wheel 47 项均未见 .fix34、buildcache 或私有副本路径。首次全仓 Ruff 扫到临时夹具及新增长行，已整理源码并在清理后复查。
- 此次不改变 v0.1.1 偶发恢复异常的既有判断。正式同版 A、B 仍待发布后验证，继续公开回填过渡流程。未访问真实供应商、修改 Host、触发远端 CI、归档或提交推送。
- 收尾。移除 98 个测试符号链接及专用夹具、构建包、缓存，复扫 .fix34 和本工作树 .cache 均不存在。资源清单已更新。全仓 Ruff check 通过，format --check 340 文件通过。OpenSpec 严格校验、四份文档结构与本地链接、清单 JSON 及 git diff --check 通过。

## 再次归档前复核（2026-12-21，修复后）

本节取代前次复核的两项阻断结论。按 spec-driven 检查 proposal、两份差异规范、design、tasks、当前实现与前述演练证据。仅判断本地交付范围。

| 维度 | 复核结论 |
| --- | --- |
| 完整性 | OpenSpec apply 为 all_done，24/24。新增 2 项、修改 4 项，无移除或改名。 |
| 正确性 | 6/6 项需求均有实现或操作规则。沿用上文场景映射逐组复核 26 个场景（手册 17、工程 9），覆盖本地测试、既有演练与判定表。正式环境结果不计入。 |
| 一致性 | README 导航、MANUAL.md 六主题和附录、同版 Git 取证、指南第 7 节、副本隔离与既有分层检查一致。无新增 CI 或发布入口。 |

- **3.4 已解决**。scripts/check_manual.py:397–409、575–584、649–699 和 tests/test_manual_deployment.py:414。兼容矩阵逐来源匹配、原版本回滚、实参及独立命令次序均有约束。额外内存检查分别错改三行回滚目标、doctor 和 upgrade 的完整提交、rollback 的停机确认，6 项均拒绝，正文待确认允许。检查范围是本项目模板，不承诺识别任意 PowerShell 语义。
- **4.3 已解决**。scripts/check_manual.py:225–395、703 起与 tests/test_manual_deployment.py:449 起。先验证独立摘要，再按同版提交、引导摘要、五件附件和发布者声明重建固定发行区。实测 CLI 追加、保留原文及已有行、只读复验、再次执行不重复、错版缺证和并发修改拒绝。另用不同长度和摘要逐件对照五附件，均匹配。初次夹具误把标签前缀带入文件名，按预期被拒。纠正夹具后另测缺审批、布尔发行编号、错仓库、全零工作流 SHA、缺运行结果、多余附件和错来源范围，7 项均拒绝。未访问实际发行或读取实际私有资料。
- **本次执行**。借用现有环境，显式指定工作树 src 和 scripts。uv run --offline --frozen --no-sync python -B -m pytest -p no:cacheprovider -q --tb=short tests/test_manual_deployment.py tests/test_manual_gate.py --basetemp=.verify-six 退出 0，36 passed，107.88 秒。额外内存检查未计入 pytest。根手册校验通过。构建、升级恢复及本地 CI 模拟沿用上文记录，未重复执行。
- **归档建议**。0 项阻断、0 项警告、1 项非阻断建议。下次更新矩阵时同步核对 tests/test_manual_deployment.py:21–48、106–116 及 tests/test_manual_gate.py:55–69 的固定版本、引导长度和替换样例。v0.1.1 既有偶发异常保留，原清单恢复和新实例复跑已有成功证据，未判定根因。可归档本次本地变更。
- **仍未切换**。正式 A（公开步骤安装、各来源升级与离线恢复）及 B（授权实际副本与交付隔离）均待同版发布后执行。仅同标签、同完整提交且相关输入证据有效时可转为仅本地回填。此前保留必要的公开回填。本轮未操作实际 Host、供应商、远端 CI、主规范同步、归档、提交或推送。
- **收尾**。OpenSpec 严格校验及 git diff --check 通过。已移除 25 个测试符号链接与 .verify-six，复扫无本轮遗留。验证记录另用 check_document 核对。

## 归档（2026-12-21）

spec-driven 四项产物完成，任务 24/24。按授权先同步 engineering-practices（新增 1、修改 1）和 manual-writing（新增 1、修改 3）。对照原主规范和差异规范，6 项需求、26 个场景一致，无待同步项；标题、Purpose、无关需求及原有场景均保留。16 份主规范校验和归档前变更严格校验均通过。移动前后逐文件核对摘要，保留 .openspec.yaml。

归档仅结束本地变更。正式 A、B 待同版发布后执行，未切换为仅本地回填。沿用上节 v0.1.1 风险及测试夹具维护建议。
