# 完整应用包本地验证

2026-12-21 · Windows x64 · [任务清单](../openspec/changes/archive/2026-12-22-introduce-complete-application-distribution/tasks.md)

## 个人工作站的交付边界

成员只搬运一个 ZIP。可信发送端从同批材料调用 `scripts/build_application.py` 的 `transfer_kit(materials, destination, tag, commit, notice_sha256)`。固定正式标签与完整提交，从受信渠道另取核验块的原始字节摘要。工具只收录核验块、资格证明、摘要清单、维护 ZIP 和受信代码库中的引导文本。外包由发送端组装，不增加第六件正式资产。收件人独立核对外包与核验块的 SHA-256，两个短摘要均可通过可信消息传递。不要使用包内自报摘要，缺证重新取材。

以下仅为本地演练顺序。样包未发布，无需成员安装 Visual Studio、Git、Python、uv 或 PowerShell 7。正式版继续用现有 Git 渠道。修改全局执行策略、将维护 ZIP 解压覆盖旧安装、未验证就运行包内代码均不在演练范围内。

1. 在系统 PowerShell 5.1 使用 Get-FileHash 比较收到的完整 ZIP 与独立摘要，匹配后用 .NET ZipFile 的 ExtractToDirectory 展开到个人目录中新建的空目录。指定不存在的独立工具目录，均用带盘符的绝对路径和反斜杠。
2. 通过已核验的 bootstrap.txt 依次传入材料目录、核验块摘要、固定标签、完整提交、工具目录。只在 TOOL_VERIFIED 后使用工具目录中的 python.exe，以 -I -B -m seedance_maintenance.cli 运行 install，参数为 --project-dir、--materials、--tag、--expected-commit、--trusted-sha256。保留工具目录与材料，安装根外保管。
3. INSTALL_OK 后用安装根下 app/python.exe 以 -I -B -m zhenzhen_seedance_video.protocol_probe 验证。local=ok 仅表示本地协议可用。配置位于安装根 .env，使用 UTF-8，已有文件不覆盖。实际 Host 仍未接入。
4. 旧实例必须单独匹配迁移矩阵。先用 package-doctor 只读检查。停用所有 Host 后才能显式 package-upgrade，保留备份 ID 和原目录。中断用原工具和原清单 package-resume，明确恢复用 package-rollback。未查明的写入者、数据增量或材料冲突应停止。保留双方至恢复窗口结束且已独立确认无需回滚，禁止自动删除用户旧安装。

## 取材、体积及启动

- [输入登记](application-inputs-probe.json) 记录 python-build-standalone 20260929 的 CPython 3.12.14、原生组件与两套锁对应的 Windows wheel。两次清点一致，服务 30、维护 31，合计 37 个不同依赖包。维护者更新锁和运行时后应重做取材与启动。两件 VC 运行库的公开再分发依据仍待确认，9.1 放行前处理。
- 本地工程基线 3b623d7550f3d87889c3ed91071af9945b974eaf，含未提交修改。版本沿用 0.1.3，仅为演练。证明及审批使用合成夹具，源码包摘要使用模拟值。最终转交包 57,029,663 字节，维护 ZIP 57,016,135 字节，39 项展开 58,257,845 字节。运行时 32,790,613，服务 41,553,328，工具 41,869,509 字节。双目录共 149,004,063 字节（另计回执、材料和用户数据）。每个内部载荷最多 3,000 文件、单件 24 MB、累计 100 MB。安装预留两份应用及临时协议副本，迁移另计根内副本和备份。测试备份每份 751,724 字节，实际按数据大小估算。
- Windows Sandbox 的 System 会话中无系统 Python、Git、uv、gh、pwsh。初测 pywin32 缺少 DLL，调整 pywintypes312.dll 与 pythoncom312.dll 至解释器旁后，换盘、中文空格路径、OpenSSL 3.5.9 和 SQLite 3.53.1 加载成功。另一个来宾对照 www.microsoft.com 的 443 端口断前可达，禁用来宾网卡后不可达，活动网卡与默认路由均为零，外部控制仍可用。
- 禁网来宾用早期单包样本执行安装，错摘要拒绝，首次成功，重复安装退出 1，协议 2025-11-25、26 工具、local=ok。最终版在工作站隔离目录重建，PowerShell 5.1 拒绝混合分隔符工具路径，改用规范绝对路径后 TOOL_VERIFIED、INSTALL_OK 和同协议自检均成功。未把早期断网试验计作最终冻结件验收。

## 迁移与恢复

- Git 来源为隔离克隆的 v0.1.3（fe4815c3bebcdc9b28a65788905b97d49b9bada1），原锁离线重装及协议通过。目标为 9.9.9 模拟样本，使用本地历史 ca3942eddeeb72b2c5a170cbad2d5d6c47ef34f7 演练祖先关系。两次独立迁移及显式回滚均返回 UPGRADE_OK 和 ROLLBACK_OK。比较占位 .env、合成 SQLite 任务库、根内与外部产物，四项摘要一致。测试进程加载工作区迁移模块，替代写入者枚举与用户环境读取，uv 离线，未切断宿主机网络。
- 旧分支换行检查初次误拒，固定 Git 换行策略后通过。独立临时库覆盖 CRLF 和源码改动拒绝。测试通过阶段日志中断复现两步改名前与就位后续办、恢复中断和重复执行，新增配置保留并拒绝覆盖。该组以替身隔离服务探针和来源，未模拟操作系统断电。

- 无 Git 的本地应用样本 0.1.3 → 模拟 9.9.9 → 原样本。首次夹具使用系统默认编码导致中文路径配置读取失败，改用 UTF-8。随后在改名前因重复写入 DACL 丢失 AI 继承标志，触发 NEW_OR_CHANGED_DATA，原根未换。对相同 DACL 保留原状、暂存根使用私有 ACL 后，以工作区迁移模块复跑，保持完整权限比较。升级成功后重命名目标 python.exe 模拟损坏，独立工具凭原清单恢复原版，ROLLBACK_OK，配置、输出文件、所有者和权限比对成功。使用合成发行材料及写入者替身，未验证真实发行版本对。上文最终样包的尺寸和安装实测在此 ACL 修正前，修正后重新构建了维护 wheel。

## 检查和未覆盖范围

- 中间版相关测试 392 项通过（应用包、输入、配置、协议、独立维护、运行时、Schema 5）。隔离开发环境使用 uv run --frozen，末轮定向运行 test_application_package、test_application_routes、test_application_inputs 和 test_standalone_maintenance 中匹配 test_application 或 test_package_ 的用例，60 通过，157 未选。全仓 Ruff 检查与格式通过，17 个涉及文件 Pyright 零错误（显式指定解释器，工作树无默认 .venv 的路径提示）。未复跑全仓测试。
- 外部开发解释器读到已装版本 0.1.2，未用作候选证据。独立 UV_PROJECT_ENVIRONMENT 入口返回 0.1.3。仅运行时环境缺少手册检查用的 YAML，离线缓存也缺 Ruff，单独安装锁定开发依赖后脚本检查 MANUAL.md 通过。uv build --offline 构建服务 sdist、wheel 和独立维护 wheel，通过包成员检查，未发现本次缓存、配置及探针目录。
- 现阶段仅限本地开发。旧 Git v0.1.0 至 v0.1.2 没有本次直迁验收，不自动中转。正式渠道尚未接入；尚缺双端拒绝矩阵、旧版离线重建、实际停写与多实例、故障续办全矩阵、六主题手册衔接及第四层工作流。未验证真实 Host、供应商、真实断网升级组合或完整进程流量。禁止据此推荐公开应用包。

- 9 份文档检查、OpenSpec 严格验证、git diff --check 通过。已销毁来宾，专属 pack 目录及其运行时、测试克隆、临时备份和缓存已清理，复查路径不存在。保留承载实际变更的开发工作树。见[资源清单](test-resource-register.json)。

## 2026-12-22 · 第二轮个人工作站隔离验证

适用范围为同一开发工作树及本地 0.1.3 版本元数据，使用合成 9.9.9 证明。以下进度取代上一轮未覆盖列表，同名正式发行与实际第四层均未改变。

| 任务 | 证据及限制 |
| --- | --- |
| 2.3、2.4 | 在冻结 ZIP 读取端比对服务 wheel、维护 wheel、矩阵副本、两把锁、版本、提交、两个模块入口、三层载荷和逐件摘要。夹具替换两把锁、服务 wheel、矩阵及附件均被拒，保留 Schema 5 五件，转交 ZIP 仅做本地封装。新测试发现示例配置曾依赖 cwd，已改为按构建脚本目录定位。开发缓存、额外可执行文件、构建路径、真实配置、业务样本和私有手册进入项目载荷时拒绝。仍缺完整的新旧引导器交叉验收。 |
| 3.2、3.4、3.5 | 在无 gh、无 Token、空用户目录和禁用凭据助手环境，以系统 Windows PowerShell 5.1 对同批惰性文件执行真实包外校验。Python 端复验同组材料。重复键、大小写冲突、错误类型、数值溢出、撤回、少审批、跨批、缺件、掉包、矩阵替换拒绝。工具落盘后篡改由第二次核对拒绝。离线引导只读本地，fetch 被禁止。Git 引导模拟获取的两条 URL 均为固定附件；上述应用夹具 REST 0、GraphQL 0。没有采集系统级流量，也不将此结果外推到实际第四层进程树。 |
| 4.1、5.1、5.4 | 空目标、非空、重复、错误平台、空间不足、共享状态冲突、锁占用、权限拒绝及暂存中断。doctor 用文件内容、时间和写操作哨兵验证只读，报告当前、未完成、混合及未知形态。隔离 Git 库覆盖真实改动、未跟踪文件、外置对象、错误来源和缺标签。安装守卫用例替代探针及展开操作，不替代首轮来宾。 |
| 5.5 | Git 0.1.0（Schema 2 四件）、0.1.1（Schema 3 五件）、0.1.2（Schema 4 五件）均保留 Git 原渠道矩阵与原清单。三者均没有经正式验收的包直迁行，空包矩阵逐条拒绝。既有 Git 测试使用隔离历史与合成目标，不表示重新实测线上发行。 |
| 6.1–6.3、6.5–6.7 | 在安装根、启动及所有者锁内重查写入者和发现记录，实际进程身份哨兵、权限不明、剩余 Host、并发维护、占用文件均阻断。只在 SQLite 副本检查初始化标记、完整性、已就绪产物可读性和摘要。远端 unknown 或 running 即使本地 settled 也不放行。按真实路径拒绝不安全重叠，嵌套输出只保存一次。文件快照比较覆盖原配置、任务库、产物及 ACL。任务库整文件比对包括请求键、远端身份、授权、队列、槽位和保护记录，未逐字段生成生产数据。切换前验证应用与回执，切换后重读数据路径。未完成标记阻止当前服务接入，旧版依靠停机与目录切换，旧版不能识别新版标记。Host 建议只输出命令与参数及撤销说明，没有改写配置。 |
| 7.2、7.4 | DPAPI 封存清单及批次检查拒绝跨实例、过期清单、损坏备份；新增配置、任务更新或新增产物时保留双方。隔离新目录后和原版复验期间注入中断，原清单可继续。权限暂时不可核实时不切换。恢复测试中的目录改名和账本真实执行，原版探针及写入者使用替身。独立 Git 环境损坏时从离线材料重建仍待实现。 |

### 本轮本地检查

- 新测试拆入 [工作站用例](../tests/test_application_maintenance.py)。首次构建扫描 4 项因隔离 cwd 缺少 .env.example 失败，修正后重新通过。末轮四份应用测试与 Schema 5 本地引导共 150 项通过，131 项应用用例按标记收集为二层 118、三层 13，无遗漏。各轮有交集，不能累加。
- 独立项目环境与缓存下，uv run --frozen ruff check .、ruff format --check .（353 文件）、check_manual.py MANUAL.md 及 --version（0.1.3）通过。对 21 个相关 Python 文件显式指定隔离解释器执行 Pyright，0 错误，0 警告；配置路径仍提示本工作树没有默认 .venv。离线构建服务 sdist 与 wheel、维护 wheel 成功。实际 wheel 生成服务与工具组件各扫描 49、27 项，源码包未发现测试缓存或 .env。
- 本轮未重新下载 CPython 全套输入或重跑来宾，未生成正式候选。当前树仍是十节手册，前序六主题修改在独立开发树，未覆盖或合并其内容。正式入口继续沿用 Git；新包发布、真实 Host、真实断网回归和公开后 A、B 均无新增证据。

- 九个相关测试文件组合执行 492 项通过（203 秒，退出 0），包含 Git 三来源升级/中断回滚、配置、协议后端与任务库哨兵、运行时和 Schema 5。该轮采集之后补充的冻结锁与匿名环境断言已在上列 150 项中单独复跑。随后新增私有副本启动参数哨兵，单独 1 项通过。最终标记收集 132 项，二层 119、三层 13。未复跑全仓测试。
- 4.2、4.3 的证据由首轮真实包启动、常规入口与后端哨兵、当前私有副本及配置夹具共同提供。跨 cwd 检查绝对私有解释器、-I -B、隔离状态、环境注入过滤和本地占位配置，无 sitecustomize。私有启动参数测试在调用 stdio 前拦截，不声明本轮在新来宾运行完整包。4.4 保留重跑。
- 仍需验证旧引导器交叉拒绝、原 Git 依赖损坏时离线重建及其预演，完成六主题手册衔接、第四层编排与同批全链路复验。版本对矩阵仍以独立声明为准。没有调用真实供应商、修改 Host、触发 CI 或执行发布。
- 清理复查通过。专属 check2 内的运行环境、依赖缓存、测试克隆、模拟交付件、临时状态和备份已清理。test-runs 空目录已移除，来宾列表为空，保留实际开发工作树。资源清单已登记。

## 2026-12-22 · 2.3、6.4、7.3 兼容与离线恢复复验

以下结果更新前两轮关于布局交叉检查和原环境离线重建的待办。Windows x64，Python 3.12.14，开发元数据 0.1.3。个人工作站仍只接收一个转交包。本机生成的恢复材料只用于该安装实例，不打包交付。

- **2.3**　旧式维护 ZIP 含 wheels、matrix.json、LICENSES.txt 和 manifest.json。完整布局以 application-v1 增加 application.json、runtime.zip、service.zip 和 tool.zip，四件必须同时存在。外层检查名称、预算、摘要和工具依赖集合。构建、转交扫描和恢复进一步核对三份载荷与依赖元数据。用本地 v0.1.3 标签原版 bootstrap.py 和匹配脚本、矩阵的合成 wheel 验证旧布局可提取，加入新布局成员即 ARCHIVE_PATH，未生成目标。当前入口用匹配的引导脚本分别验证两种布局，拒绝缺件、未知格式、外加 wheel、依赖缺失及清单漂移。未声明新版脚本可直接代替不同摘要的历史引导脚本。
- **6.4**　先核实原版，再将 .venv 或 app 复制到同卷私有工作区，包版另存收据。预演版本和协议，复核文件树摘要，将摘要及 Git 基础解释器绑定随实例清单封存。安装根内外数据独立保护，含配置、凭据、SQLite 及日志、素材和产物。合成包 9.9.8 → 9.9.9 使用真实目录、文件权限、备份、锁、阶段和回滚，展开与协议启动及 Host 枚举用替身。预演超时、数据备份损坏、环境副本损坏、配置变化或出现写入者均未替换原根。目标入口与旧私有程序同时损坏可隔离目标并恢复原路径，重复回滚不重复运行探针。
- **7.3**　隔离克隆 Git v0.1.3（fe4815c3bebcdc9b28a65788905b97d49b9bada1），预先使用 frozen、no-dev 和 copy 模式创建旧环境。目标为合成 9.9.9，使用本地真实祖先链，目标启动、展开与写入者枚举由夹具代替。迁移、回滚使用 UV_OFFLINE、禁用 pip 索引与 Git 网络协议，不调用 uv 重装。旧版按实际 Git 工作区、标签、锁、依赖版本、基础解释器、版本及 local 协议复验。移走旧 python.exe 并破坏目标入口后恢复成功。另将旧 .venv 整体移出，第一次复原目录改名遇到 WinError 5，原因未定。原 ID a6444de7b9d44cc3a76184aa4ade6edc 的 restoring 阶段续办返回 ROLLBACK_OK。独立重新迁移后再次移出整个环境，直接返回 UPGRADE_OK、ROLLBACK_OK。Git 身份、解释器路径及摘要、占位 .env、任务库、产物和权限基线均一致。
- 首次检查曾因 uv 的基础 Python 小版本目录为链接而安全停止。现在保留别名并复核解析后的实际路径、python.exe 及 python312.dll 摘要。基础 Python 缺失、重定向或变化时停止，不修复全局工具链。此处的离线证据来自受控应用路径和本地副本，未物理切断宿主机网络，不替代 4.4 或第四层实测。

### 检查结果与边界

- 最终使用专属 uv 环境及缓存，uv run --frozen pytest 覆盖 tests/test_application_*.py 四个文件、tests/test_standalone_maintenance.py 与 tests/test_quality_schema5.py，465 项通过，183.76 秒，退出 0。未运行全仓测试。首轮类型检查的七项标注问题已修正。
- 全仓 Ruff 检查和格式检查（354 文件）、手册检查、命令行版本检查通过。显式指定独立环境解释器检查 22 个相关 Python 文件，Pyright 0 错误 0 警告，仍提示工作树没有默认 .venv。离线构建服务源码包、服务 wheel 和维护 wheel 成功。uv 提醒缓存位于源码树内，复查源码包 107 条无测试缓存或真实 .env，服务及工具项目组件各扫描 49、28 项，维护 wheel 含 offline_source.py。
- 本轮未改正式版本、主规范、Host 配置及全局工具链。未调用供应商、调度远端 CI 或发布。保留干净断网实例复验、手册衔接、再分发依据、第四层及同批完整验收待办。合成版本对不进入正式支持矩阵。
- OpenSpec 严格校验、三份变更及验证文档检查、资源 JSON 解析和 git diff --check 通过。清理前已复核专属绝对路径、进程及链接目标，清理 restore3 全部测试资源后复查路径不存在，工作树内 .cache 为空。保留开发工作树和验证文档。

## 2026-12-22 · 4.4 与第 8 组 · Windows 单包断网复验

本地 spec-driven 工作树基线 3b623d7550f3d87889c3ed91071af9945b974eaf 含未提交实现。前序六主题手册尚在同基线的独立工作树，本地 origin/main 快照 ca3942e 仍为十节。本轮选择性复用六主题正文、README 导航、校验器、私有目录排除与写入保护及相关测试。未改前序工作树，未向远端核实新提交，未同步前序主规范或变更 CI。正式 Git v0.1.3 引导长度取自该标签原件（14,804 字节），不用开发版脚本长度替换已发布的参数。

### 4.4 · 实际断网与启动

- 构建端在专属目录核对两份运行时输入和 37 个锁定 wheel 摘要，离线构建源码包、服务及工具 wheel，按现有布局生成一个自用转交 ZIP。首次构建因 uv 生成的 .gitignore 被白名单拒绝，移除该专属构建目录的占位文件后成功。软件元数据 0.1.3，证明、审批及核验块为本地模拟，无正式迁移版本对。ZIP 共 57,044,149 字节，SHA-256 为 `ac75646741074e33e725a290dee55340057863a75b2f64269fe0092568996f4e`，核验块 SHA-256 为 `e53b2bc973e24b27866f8b0078c1afd0e24e80b117c8c643952223b39757e0e4`。仅为本次测试证据，不能作为公开发行参数。
- 新 Windows Sandbox x64，System 会话。只读输入目录仅含 kit.zip，单独空目录写回脱敏结果。来宾查找 python、uv、git、gh、pwsh 均为空。www.microsoft.com TCP 443 断前可达，禁用来宾活动网卡后不可达，活动网卡和默认路由均为零。未修改宿主机网络。控制端独立传入测试标签、提交、两个摘要和含中文空格的绝对路径。
- 系统 PowerShell 按手册准备材料、独立工具、首次安装和跨目录自检，得到 TOOL_VERIFIED、INSTALL_OK、0.1.3、协议 2025-11-25、26 工具、local=ok。首次负例的错误输出被 PowerShell 转成异常，单独重新捕获重复安装退出码为 1。模板无覆盖复制后写入占位 local 配置，再执行缺失才创建的分支验证保留，不启动编辑器。package-doctor 报 already-current，host 和 provider 未核验。重复安装及复验前后比较应用树文件路径、摘要和用户及机器 PATH 共 2,325 项相同，结束仍无全局开发命令和默认路由。未做系统级请求审计。
- 实际私有 app/python.exe 以 -I -B -m zhenzhen_seedance_video stdio 从安装根外启动。来宾内独立工具的 Python 用换行 JSON 完成 initialize、tools/list 和 get_service_status，协议 2025-11-25、26 工具、running、local、dispatch_allowed=false、storage_fault=false，关闭输入后退出 0。另写的 PowerShell Process.ReadLineAsync 测试客户端多次读取超时，显式 UTF-8 等尝试未定位原因。该夹具不是手册中的安装或自检命令，不能据此宣称该客户端兼容。销毁前来宾 Python 进程数为零。
- 此处仅证明个人工作站本地演练，未操作实际 Host、修改全局工具链、调用供应商或生成视频。无新增真实第四层、外部分发或公开后 A、B 证据。再分发依据仍按 9.1 处理。

### 第 8 组 · 手册及校验

- 分开 Git 正式路径和完整包演练。下载、安装、配置、升级、维护、使用六主题保留正式历史附录。Codex、Claude、DSH 两组配置仅解析，不写入实际配置。独立工具真实解析 install、package-doctor、package-upgrade、package-resume、package-rollback 五组参数。仅前三者中的首次安装和只读诊断在本次来宾实跑，升级、续办和恢复沿用前轮隔离样例，未将合成版本对计为正式支持。
- 首轮手册测试 35 通过、1 失败，缺失 cli.py 时诊断过早退出。已恢复文件级提示。新增 13 组负例覆盖错误入口、配置覆盖、摘要和参数、脚本替代、漏停机、错回滚、虚报支持。最终两份手册测试、三份文档及回填 CI 测试和四份应用包测试共 274 项通过，211.83 秒，退出 0。未运行全仓测试。uv run --frozen python scripts/check_manual.py MANUAL.md 通过。全仓 Ruff 和格式检查通过（355 文件），四个手册相关 Python 文件 Pyright 零错误零警告，显式使用隔离解释器，默认 .venv 路径提示仍在。
- 收尾已关闭专属 Sandbox，检查进程和链接归属，删除 manual4 的专属运行时、环境、下载件、转交包、挂载目录、测试库和缓存。复扫专属路径不存在，开发工作树内 .cache 为空，Sandbox 列表为空。任务进度 38/46，余下 9.1–9.7 和 10.1。文档检查、资源 JSON 解析、OpenSpec 严格校验和 git diff --check 通过。

## 2026-12-22 · 第 9 组及 10.1 本地验证

### 同批单包和恢复

- 开发基线 3b623d7 的项目版本仍为 0.1.3。独立副本仅将服务、维护工具版本、两份锁及矩阵目标改为 9.9.9。模拟证明使用本地 origin/main 的 ca3942eddeeb72b2c5a170cbad2d5d6c47ef34f7 提供祖先关系，不证明该提交包含本次开发内容。未创建版本或标签。39 件固定运行时及依赖输入按摘要核对。模拟五件快照摘要 4bfb5ca636a1b6bf58cf38dec93062ff5af74e3b4a3ffef41bd28faf6d7862b9，测试核验块 SHA-256 2d9a6c2d299ab6ba6a6d9b7ef50418ac3153f2547925de62a8ee3d882b07e2ed。
- build_application.transfer_kit 产生 57,046,839 字节单包，SHA-256 3f79ccad7da9ca61e9d0fb7e91fbae130f188c6e65d7a59e653b77b607909526。重复封装外层 ZIP 摘要不同，五个内部文件逐字节一致。目标提交错批、维护 ZIP 首部损坏均拒绝并返回 EVIDENCE_MISMATCH。只演练本地材料取得和转交，未测试公开下载。
- Windows Sandbox 系统 10.0.26100，控制端 wsb 只读输入及独立结果目录，禁用剪贴板，来宾无操作令牌、开发工作区或宿主安装映射。成员操作前在来宾内核对外部 TCP 对照可达，关闭来宾网卡，外部对照失败且无活动网卡或默认路由。操作前后反复检查，宿主保持联网。干净实例 70293282 安装、版本、协议退出 0，重复安装退出 1。首次演练失败没有足够诊断定因，未计入通过。
- 迁入夹具从 v0.1.3 浅克隆，隔离 uv sync --frozen --no-dev，随夹具转交旧 Git 和原环境依赖。直接复制 uv 启动器找不到解释器、ZIP 未保留空 refs 目录、旧探针启动后出现未知文件，分别改用来宾私有 3.12.14 重建旧启动器、恢复空目录、旧入口先查版本并关闭字节码写入。未放宽维护工具保护。实例 0a9574e9 和 4c67c17f 验证配置与外部测试产物；bbdeb80a 增加有一条已结清任务的 SQLite 库。最后一组原版本、package-doctor、package-upgrade、目标版本、目标协议、package-rollback、原协议七步均退出 0，备份 ID 6850dc49af164ea89860cb56593c1fb5，恢复 fe4815c3bebcdc9b28a65788905b97d49b9bada1。切换和恢复后 .env、数据库、外部 MP4 夹具摘要均与之前相同。末次演练后补充来宾入口身份保护、停止复查、命令摘要和未知计数，控制端收尾用模拟测试复核，未重跑完整来宾。
- 控制端的输入准备、联网对照与成员操作分开。未观测全部成员进程、后代及拒绝尝试，三类 REST、GraphQL、离线外部计数保留未知。不得用来宾断网或合成零值补证。无正式前序应用包，合成包间恢复只在隔离测试中通过。

### 检查与发布边界

- 9.2、9.6、9.7、10.1 完成本地范围。regression 构建一次，candidate 保留原安装及 Git 验收并在结束前加包验收，release-quality 复核五件、矩阵和独立实例并绑定审批回执。模拟运行覆盖双审批、公开状态及附件、缺证、重复、混批、错误退出、计数与恢复冲突。未改远端。未取得正式资格或发行核验块。
- 9.1 尚缺运行时中两件 VC 库等再分发依据及实际维护责任确认，scripts/application-review.json 保持空值，下载前即阻断。9.3、9.4、9.5 尚缺合成包间及独立负例的同批来宾编排和完整请求证据。现有控制端只产出两组，不能满足完整矩阵，即使补好再分发依据也不能放行。未确认托管运行器支持 wsb。真实第四层、公开、Host 和 A/B 继续暂缓。
- 相关四份应用测试 158 通过。首轮门禁测试因相对路径失败 1 项、207 通过，修复后扩大至 386 通过（含手册及模拟发布）。首次收集发现 Git 用例同时有 unit 和 component，已拆开标记，包间恢复归集成。仅收集时 Suite 要求实际执行，改用 Suite 的收集钩子全仓核对选择并在相关六文件实际分层跑测，第二层 33 单元和 164 组件通过，第三层 14 契约和 6 集成通过。后加两条控制端测试，单文件最终 15 通过。各轮有重叠，不相加，不代表全仓执行。
- 项目手册检查、入口 0.1.3、Ruff 检查与格式（358 文件）、Pyright（显式隔离解释器，默认 .venv 路径提示，零错误零警告）和 PowerShell 语法检查通过。uv build --offline 构建 0.1.3 源码包、服务和维护 wheel，缓存位于工作树内的提示已核对，107、47、27 个条目均无 .cache 或实际 .env。

- 清理复扫：一次性来宾列表为空，核对无专属进程、链接仅限测试目录后清除 tier9 及空测试目录。开发工作树 .cache 为空，资源登记为 removed。

## 2026-12-22 · 9.3–9.5 单包断网矩阵复验

本地工作树演练，使用同一份 9.9.9 测试包分组调用 ci_application.exercise，串行启停 Windows Sandbox（10.0.26100.0）。来宾先做可达对照，再关闭来宾网络，逐阶段复查。只读输入包含同一离线包、夹具及验证脚本，核验块摘要独立传入。平台准备与连通性对照不计入成员请求。未运行远端工作流。

- 以 v0.1.3（fe4815c3bebcdc9b28a65788905b97d49b9bada1）固定标签制作 Git 来源。临时目录过深时克隆退出 128，缩短夹具目录并仅为克隆启用长路径。来宾并行启动出现占用，改用串行并逐次确认释放。
- 本地离线构建服务源码包、服务与维护 wheel。五件输入前后摘要一致。离线包 SHA-256 为 `38929b882d1f3ebb7fcbfea1a98427e32a67904d4fef332c5f72894231d9b35a`，核验块为 `00b50e94c34da83df677febf0d1da49c158950fe696b0906b3c6f683d9c58f19`。
- 各组共用模拟绑定。源码基线 ca3942eddeeb72b2c5a170cbad2d5d6c47ef34f7，控制器为 40 个 b，运行 20、尝试 1 均为夹具。分组执行后按控制器规则补入相同绑定和观测范围，ci_package_gate.validate 核对 11 个不同实例、41 个阶段，报告摘要 `a5a3168a2b6c80d8e0130f63ec8cc6244764af4e76441839c3caa16028fbecd7`。这些值不能用于正式晋级。

| 用例 | 来宾 / 备份前缀 | 阶段数 | 退出与结果 |
| --- | --- | ---: | --- |
| clean | cef5d05c / 无 | 4 | 安装、版本、协议均 0，重复安装 1 |
| Git v0.1.3 | ceb3e462 / b6ade322 | 7 | 识别、预检、迁入、版本、协议、回滚、恢复协议均 0 |
| synthetic | 64e06a56 / cf3bb1be | 8 | 构造前序包及上述七步均 0 |
| batch、corrupt、unsafe | 47cd841a、61cf8e9c、1ae03273 / 无 | 各 1 | 错批、损坏、危险路径各 1 |
| legacy、lock、space | 1f09aba5、f9892654、3d10daae / 无 | 各 1 | 旧入口、锁占用、模拟空间不足各 1 |
| resume | 0abbc5c7 / ba301337 | 9 | 首次切换中断 1，原备份续办、重复操作核对及显式回滚成功 |
| new-data | 5dedd3b7 / f1547431 | 7 | 新增产物后回滚 1，保留当前实例及新旧数据 |

Git 及合成恢复路径核对 .env、含一条任务的 SQLite 库和测试视频 SHA-256，迁入、回滚后与基线一致。无已发行前序应用包，合成来源复用冻结负载并仅在夹具中模拟旧版身份，不扩展生产支持范围。正式包间升级不适用。

每阶段记录 python.exe 与阶段名、退出码、实例、子进程关联和原生命令数。41 个阶段的成员、子进程、被拒尝试三栏中 REST、GraphQL 和外部请求计数均为 0。仅涵盖 Python 事件与受检原生命令参数，未观测原生程序内部流量，不作整机零联网断言。用合成事件验证拒绝并计数，另测缺子进程、非预期命令、跨组复用、缺备份、断网对照异常和非零计数阻断。未引入 ETW。

相关七文件 pytest 最终 386 通过（44.13 秒）。修正负例阶段索引和测试夹具类型推断后，全仓 Pyright 显式指定隔离环境，默认 .venv 路径提示仍在，0 错误 0 警告。Ruff 检查和格式（360 文件）、来宾 PowerShell 语法、手册静态检查和入口 0.1.3 通过。未执行全仓回归。9.1 再分发与维护责任仍待确认，真实第四层和发布暂缓。

资源复扫。首次确认专属路径为空后复用 tier9。来宾清单已空，无专属运行进程，确认链接范围后清理临时安装、克隆、构建件、来宾共享、隔离环境及缓存。tier9 已不存在，开发工作树的 .cache 为空。资源清单已登记 removed。

## 2026-12-22 · 9.1 个人工作站再分发核对（待发布方确认）

本地复查以 [取材清单](application-inputs-probe.json)、当前构建脚本和现存依赖文件为准。不重新下载、不要求成员安装开发工具。此前的单包断网结果继续有效于原演练范围。

| 对象 | 已核实 | 发行时的处理 |
| --- | --- | --- |
| python-build-standalone 20260929，CPython 3.12.14 x64 | 精简包、完整包的 URL 和固定摘要与登记一致。历史完整包记录 Python-2.0、CNRI-Python 和 19 个声明路径 | 构建保留 LICENSE.txt 和完整包中登记的声明。按 [Python 许可](https://docs.python.org/3.12/license.html) 保留版权及许可，随包说明裁剪了开发组件、Tk 和 ensurepip，新增私有路径配置 |
| vcruntime140.dll、vcruntime140_1.dll | 本地同版本解释器两件库的 SHA-256 与清单逐件一致，文件版本均为 14.44.35211.0 | [微软说明](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files?view=msvc-170)与 [VS 2022 REDIST 清单](https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution)给出有条件的分发范围。尚未确认发布方适用条款及该第三方来源副本的覆盖依据，不从相同文件名推定授权 |
| 服务和维护工具运行依赖 | 使用 uv export 离线、冻结、排除开发依赖，按 Windows CPython 3.12.14 选择。30 与 31 个 wheel 共用 24 个，37 个不同文件的名称、URL、SHA-256 与登记一致，共用记录相同 | 对照 47 条已登记声明路径及摘要，现有环境匹配 38 条，本机只读缓存匹配另 9 条。按原文件保留，不能只复制项目级许可 |

37 个 wheel 按元数据计 MIT 17、BSD-3-Clause 12、Apache-2.0 3，MIT-0、PSF、PSF-2.0、Apache-2.0 OR BSD-3-Clause、Apache-2.0 OR BSD-2-Clause 各 1。核对范围仅为已登记材料。pywin32 312 的 isapi/README.txt 也含版权信息，不在按文件名筛出的 47 条内。其 [adodbapi 源码](https://github.com/mhammond/pywin32/blob/main/adodbapi/adodbapi.py)及本地文件注明 LGPL-2.1-or-later，子目录许可与登记副本摘要一致。当前组件打包路径保留该 Python 源码、许可及 isapi 声明，正式件复查时保留这些文件。以上不代表所有子组件均采用顶层 PSF 条款。

本机同版本 Python 仅 8/55 个上游原生文件与清单同摘要，不能替代固定压缩包。此次未重新解包上游档案或核验正式成品，未对差异原因作推断。当前 reviewed_inputs() 为 `d2446535af926e74ae3747dda8cb1086b83668ca557328e3b65270f5ba244da5`，仅用于定位，改版本或锁后重算。

**仍需确认**发布方对上述两件 VC 库可适用的条款及来源，以及由哪位维护者承担更新、重建、随包声明和恢复复验。建议由仓库维护者一人负责。无需提供序列号、账号凭据或本机安装证明。确认后按[第四层指南](four-tier-ci.md)以实际候选登记。当前四字段维持空值，9.1 未勾选。

用现有解释器隔离运行 test_ci_package_gate.py 和 test_application_inputs.py，36 项通过，退出码 0。另用内存夹具验证现有空登记、四个字段分别为空白及摘要漂移共六种情况，均在子进程或下载目录创建前被拒绝。未改生产门禁，未触发第四层或发布。

脚本目前未单独生成 Python 裁剪说明，正式打包前需随许可附上上述简短改动摘要。复扫确认已清理本次私有 uv 元数据、pytest91 及其内部链接，工作树 .cache 为空。未清理或更改共享依赖环境。

## 2026-12-22 · 9.1 官方 Windows x64 嵌入包可行性

**结论**：个人工作站可以只拿一个文件，在没有预装 Python、Git、uv 的来宾里离线展开并启动服务。原有发布包无法直接改用官方嵌入包。仓库维护者本人已确认承担更新、重建和恢复复验责任，Agent 执行。此前“维护者待确认”已解决。发行登记仍保持未批准，正式取材、版本和门禁均未改动。

### 发行来源及许可边界

[3.12.14 官方说明](https://www.python.org/downloads/release/python-31214/)确认该版只发源码，按官方路径查询 x64 嵌入 ZIP 返回 404。3.12.10 是此分支最后一个提供 Windows 二进制安装包的版本，仅用于比较，不建议以降级换取兼容。另从 [Python Windows 下载页](https://www.python.org/downloads/windows/) 选取两个较新版本。以下是本次获取的原始 ZIP 的 SHA-256。

| 版本 | Python 官方包摘要 | 来宾前缀 | 随包 VC 版本 |
| --- | --- | --- | --- |
| [3.12.10](https://www.python.org/downloads/release/python-31210/) | `4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3` | 820967bb、ea86fc5a | 14.42.34438.0 |
| [3.13.17](https://www.python.org/downloads/release/python-31317/) | `9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38` | eacf435e | 14.51.36247.0 |
| [3.14.11](https://www.python.org/downloads/release/python-31411/) | `52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964` | 13ea730f | 14.51.36247.0 |

3.12.10 与官网列出的 MD5 一致，表内 SHA-256 为本地计算。另两版与官网 SHA-256 一致。本轮未验签，未写入生产固定值。

三份原包均有 LICENSE.txt、vcruntime140.dll、vcruntime140_1.dll。逐份提取 Windows 附加条款，换行归一后内容一致。[CPython 附加条件](https://github.com/python/cpython/blob/v3.12.10/PC/crtlicense.txt)说明解释器二进制再分发的条件，包括保留声明、不暗示微软背书、平台与用途限制、向外部分发者及用户传递保护条款并要求其同意。文中定义的是链接进二进制的微软代码，没有点名两个独立 DLL。[微软分发说明](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files?view=msvc-170)对单独分发运行库另有限制。仅凭 ZIP 内附 DLL 无法确定无 VS 许可的下游可随应用再分发这些单独文件。不能把 PSF 的说明套用于原第三方运行时。

建议向上游确认“在 Windows 应用单包内完整保留官方嵌入 ZIP、安装时展开供私有解释器使用，是否涵盖上述 DLL，须向成员传递哪些条款”。若依据明确，优先保留完整原包与声明并单列路径调整说明，不单独抽取或替换 DLL。未核实前不开放对外分发。

### 依赖和断网验证

- 从当前工作树构建服务和维护 wheel（0.1.3），两者 METADATA 均限定 ==3.12.14。核对原 37 个第三方 wheel 的摘要、URL 及登记信息。3.12.10 可沿用第三方输入。3.13、3.14 分别需替换 cffi、pydantic-core、pywin32 和 rpds-py 的 ABI 专用 wheel。两套锁中的 pydantic-core 版本不同，因此每个新解释器补取 5 个同版本文件，均按 PyPI 文件 SHA-256 核对。新文件不在原锁内。按规范化包名、平台标签、Requires-Python 和生效的 Requires-Dist 复查，三版服务 30、工具 31 个第三方依赖均满足所查声明。此结论排除两个项目自身的版本限制。
- 每版一个临时 ZIP，含原封的官方嵌入 ZIP、服务和工具独立负载。新 ABI 仅在样包内将相应 pywin32 的两件 DLL 放到私有解释器目录。宿主只读映射一个样包，来宾 Windows 10.0.26100.0 在联网对照成功后禁用来宾网卡，外连对照失败，逐阶段确认无活动网卡及默认路由。校验外包摘要，使用系统 .NET 解到含空格和中文的路径。全程不在宿主执行嵌入解释器。
- 原始 ._pth 下两套环境均找不到 mcp。仅在来宾展开副本保留对应 python3xx.zip 和当前目录，追加 Lib/site-packages、win32 及其 lib 路径。三版均加载 SSL、SQLite、pywin32、pythoncom、cffi、rpds、cryptography、pydantic_core 等，进程内两件 VC 库路径均指向各自私有目录。两个版本入口均返回 0.1.3。服务协议探针均退出 0，协议 2025-11-25、26 个工具、local=ok。
- 第一次 3.12.10 doctor 缺参数退出 2，不计作版本验证。补齐参数再测，三个版本的 package-doctor 及 install 均在第 1 步退出 1。使用模拟材料参数，只测解释器前置条件。3.13、3.14 额外记录到 unsupported interpreter。维护 CLI 在读取材料前严格限定 3.12.14。三份官方 ZIP 直接调用现有 scan 均报 PAYLOAD_PATH，布局规则拒绝嵌套标准库 ZIP。样包通过专用夹具展开，未走正式可信安装、升级和回滚，未放宽生产校验。
- 如获许可确认，建议优先评估 3.14.11 独立包渠道，重新锁定两套环境、按明确 ABI 映射 DLL 和私有路径，仅对固定摘要的官方标准库设计专用校验。保留旧 Git 版本恢复环境和旧核验规则。切换需单独评审，再复验实际单包安装、迁入及恢复。本轮仅作可行性验证，9.1 保持未完成。

本轮四个来宾均已停止，Windows Sandbox 列表为空。清理 embed91 下的三份官方 ZIP、临时 wheel、单包、结果和私有缓存后复扫，目录不存在，工作树 .cache 为空。未修改全局工具链、实际 Host 或生产脚本，未调用供应商或执行远端 CI。

## 2026-12-22 成员自用包 application-v2 首次断网安装

范围为任务 1.1、1.3、1.5、2.1、2.2、3.6、3.7、4.4。使用当前工作树源码与 0.1.3 元数据生成本地模拟批次。提交字段取本地基线，来源矩阵为空，仅验首次安装。没有重新发布 v0.1.3，没有验证正式晋级或迁移资格。旧版的 45/46 和仅能启动服务的嵌入版探针不计入本轮结果。

### 输入与构建

- 直接取得 [Python 官方 Windows x64 常规 3.14.11 嵌入 ZIP](https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip)，12,663,205 字节，SHA-256 为 `52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964`。固定补丁版与受支持的 cp314 wheel 匹配。应用清单 original 登记原包 37 件的逐项摘要，标准库 python314.zip 含 563 项，CRC 检查通过。LICENSE.txt 35,407 字节，SHA-256 为 `935cf13e19f8c31b497d20b05d73623431a226b230c3599bc30fa3348979bc68`。保留许可和两件 DLL，仅在私有展开目录派生 python314._pth。项目不代发原包或 VC 库，不据此推论再分发许可。
- 构建机以 3.12.14 和隔离 uv 环境构建 Git 渠道源码包、wheel 与工具。用 [服务锁](../scripts/embedded/service.lock.json) 和 [工具锁](../scripts/embedded/tool.lock.json) 分别核实 30、31 件依赖的标签、元数据、适用条件、摘要和许可文件。替换两端共五个不同的 CPython 专用 wheel，包括两个 pydantic-core 版本。另在临时项目生成包渠道 wheel，实际 Requires-Python 均为 ==3.14.11，与 Git wheel 非 dist-info 内容逐项相同。原项目和 Git 的锁未改。
- 本地调用 build_maintenance.bundle 提供显式原包、依赖目录和模拟证明输入，清单排除自身，Git 矩阵与维护 wheel 一致。维护 ZIP 46,557,280 字节，39 项共 47,669,675 字节。解开服务、工具和 Git wheels 检查未夹带解释器或 VC 库。原运行时派生后 24,545,720 字节，服务负载 1,631 件 41,571,745 字节，工具负载 1,640 件 41,931,510 字节。双环境合计 132,594,695 字节，不含材料、回执和额外恢复空间。恢复预算及逐层极限值仍属 1.2。

### 组装与断网结果

- 系统 Windows PowerShell 5.1 执行 [成员入口](../scripts/application_bootstrap.ps1)。仅在隔离夹具中替代项目下载传输，Python 官网使用真实 HTTPS。按独立 notice 摘要核对模拟发行材料，组装后复读，确认五个成员均与原件逐字节相同。最终自用 ZIP 59,235,058 字节，SHA-256 为 `403d09b0d5cbcdbaac0d97ec3c9be8889d1cfe9cf3f277637ded015d61112fde`。再次准备同版可复用，换目标版复用旧文件返回 KIT_NAMES。模拟错误跳转、下载中断、空间不足、写入竞争、复读中断，均未误报成品或改写既有文件。额外测试截断、同长度改写、重算外层摘要后改架构、两把错锁均被拒绝。
- Windows Sandbox 26100 来宾使用独立可信指令与摘要，仅携带上述一个软件 ZIP。未发现 Git、uv、gh、Python 命令、默认 VS 目录或 System32 同名 VC DLL，仅有 CLR 专用变体。控制端 E 盘转来宾 C 盘，复制后核对摘要。来宾对照连接先成功，禁用来宾网卡后失败，各阶段核对无活动适配器和默认路由。仅在来宾运行，未动宿主网络。以 SYSTEM 身份执行，未覆盖普通账户的全部权限组合。
- 在中文空格目录展开独立工具和材料，从 C 盘 Windows 目录设置无效 PYTHONHOME 与 PYTHONPATH，运行私有解释器 -I -B -m seedance_maintenance.cli install 返回 INSTALL_OK、配置路径及版本。重复安装返回 1，回执摘要与机器 PATH 未变。独立协议探针退出 0，protocol=2025-11-25、tools=26、local=ok。两端均为 3.14.11，OpenSSL 3.5.10、SQLite 3.50.4、默认证书 11 件。检查原生模块位置与两件 VC DLL 均位于各自私有目录。未执行下载或构建步骤，未做系统级审计。真实 Host 与供应商均未验证。
- 五次来宾分别为旧测试脚本误找 original.zip、首轮断网安装成功、subst 别名被拒绝、改用真实路径后通过、最终重建后复验通过。保留拒绝别名的规则，未验证两个独立本地卷间安装。所有来宾均已停止。

### 回归与后续

定向 pytest 首轮 198 通过、7 失败。修正已有夹具目录基线、PowerShell 捕获异常后的退出结果和旧布局缺摘要时的 KeyError 后 205 通过。追加 5 项故障测试，最终以 uv run --frozen pytest -q 运行 test_embedded_distribution、test_application_package、test_application_maintenance、test_application_inputs、test_application_routes 与 test_ci_package_gate 六个模块，210 通过，退出 0。全仓 Ruff check 和 format --check 通过，362 个文件。Pyright 显式指定隔离解释器，提示当前工作树没有默认 .venv，报告 0 错误、0 警告。未运行全仓 pytest。

当前 20/49。项目材料的真实公开下载、可信版本说明、全部容器边界、渠道兼容、旧安装迁移及原版恢复、常规用户环境及正式第四层仍需后续验证。第四层登记和旧版验收编排未切换，不能以本轮结果批准正式发布。

收尾复扫确认本轮 v2run 目录不存在，独立工作树缓存为空，Windows Sandbox 列表为空。[资源清单](test-resource-register.json) 已登记清理结果。OpenSpec 严格校验、文档链接检查及 git diff --check 通过。未同步主规范、归档或暂存。

## 2026-12-22 · application-v2 第 1–4 组兼容、组装与断网复验

本地 0.1.3 工作树夹具，模拟提交字段为 3b623d7550f3d87889c3ed91071af9945b974eaf，未发布。完成 1.2、2.3、2.4、3.1、3.3、3.4、4.1–4.3，累计 29/49。3.5 尚需后续迁移、升级和回滚的完整路径验证。

### 兼容性与信任边界

- 本地构建源码包、wheel、维护 ZIP，模拟 Schema 5 证明、校验和及版本说明，按五件核验。测试增件、替换、锁不符、循环摘要、错误仓库、运行时及私有内容污染、嵌套越界和重解析风险。v0.1.3 原 Git 引导读取 v2 时在建目录前以 ARCHIVE_PATH 停止。当前 Git 提取只含历史清单、许可证、矩阵和 wheels，独立 Git 工具复验通过。实验 v1 只作历史夹具，不取得正式来源资格。
- [成员准备说明](member-assembly.md)两段命令在系统 Windows PowerShell 5.1 检查。准备时不提供 GitHub 身份和开发工具，项目下载仅在传输层提供本地冻结样本，记录三个 Release 下载路径及一次 Python 官方 HTTPS 获取。入口与版本说明采用独立信任输入。入口篡改、内件替换后自报外包摘要、缺件等被拒绝。复用与 VerifyOnly 无需补网。没有实测未来正式版的公开项目附件。

### 实际字节预算

公开维护 ZIP 46,559,429 字节，39 项展开 47,673,390，其中 application.json 522,675。自用 ZIP 59,237,207 字节，SHA-256 为 `97d9b4fd7ad108dc1c164222ac0203df29f868b925890c561baa18bcaf7ce63b`。以下按逻辑字节计，不含文件系统分配开销。

| 输入 | 压缩字节 | 展开文件 | 展开字节 |
|---|---:|---:|---:|
| 官方嵌入版 3.14.11 | 12,663,205 | 37 | 24,545,720 |
| 服务负载 | 15,539,645 | 1,631 | 41,573,432 |
| 工具负载 | 15,638,483 | 1,640 | 41,934,365 |

独立展开服务 1,668 文件共 66,119,152 字节，工具 1,677 文件共 66,480,085 字节，共 132,599,237，另计回执。服务暂存与探针副本各 66,119,152。另实复制服务原件 66,119,152 字节，逐文件摘要相符。恢复预检两卷各须大于实际保留基线加 250,000,000，实际用户数据、旧依赖和备份另计，未据此宣称迁移成功。覆盖公开包 100,000,000 下载、150,000,000 展开、199/200 项、恢复元数据 4,000,000 及超限。自用 ZIP 125,000,000 边界用等比例缩小的阈值和相差一字节的空包测试，负载按缩小限值测试及独占写入。

### 断网与隔离

两次 Windows Sandbox（10.0.26100），来宾内先确认网络可达，再禁用网卡并核对路由和 TCP 对照。仅提供只读自用包、独立依据和测试观察工具。最终样本移除官方 ZIP 或改写说明均退出 1（MATERIALS_INVALID），无安装根。合法安装返回 INSTALL_OK，重复安装拒绝，回执和系统 PATH 保持。私有环境原生库、SSL、SQLite 验证通过，删除 pywintypes314.dll 后拒绝启动。

跨目录、诱饵解释器、环境及站点注入下验证安装根配置优先、隔离前后端及临时探针，协议 2025-11-25，26 工具，local 派发关闭。隔离 RPC 哨兵无接入，任务、事件及凭据哨兵无业务修改。最终来宾安装与探针共 12 条启动记录，其中 10 个子进程。应用观察范围内 REST、GraphQL、其他外部尝试均为 0。未作系统级审计，未接入实际 Host 或供应商。

### 本地回归

扩大到八个模块时 402 通过、4 失败。独立维护夹具重载模块后，预算测试捕获旧异常类。统一导入后保留触发重载的 test_supported 参数组，连同 protocol_probe、embedded_distribution、application_package、application_maintenance、application_inputs、application_routes 和 ci_package_gate 七个模块通过 262 项。新增两例容器边界测试修正夹具已有目录的比较基线，最终同范围 264 项通过（43.71 秒，退出 0）。未全量复跑其余独立维护用例。Ruff 检查通过，格式 363 文件通过，Pyright 指定本轮私有解释器，配置默认 .venv 不存在的提示仍有，诊断为 0 错误、0 警告。真实第四层、正式发行与实际 Host 均待验证。

本轮两台来宾均已停止，核对私有进程与链接后清理 v2run，复扫工作树缓存为空。[资源清单](test-resource-register.json)已更新。未同步主规范或归档。
收尾 OpenSpec 严格校验、上述文档及任务清单的本地链接检查、资源 JSON 解析和 git diff --check 通过。暂存区为空。

## 2026-12-22 · 3.5 与第 5–7 组 · 成员自用包迁移、升级和原版恢复

### 样本和边界

工作树基线 3b623d7550f3d87889c3ed91071af9945b974eaf。目标为隔离副本内的合成 9.9.9，不写项目版本或标签。首次选用工作树 HEAD 作为目标提交时，真实祖先检查以 source not ancestor 阻断。改用已有本地 origin/main 的 ca3942eddeeb72b2c5a170cbad2d5d6c47ef34f7 生成祖先证明，仅作夹具身份，不代表该提交发布过本轮源码。来源分别为本地正式标签 v0.1.3 的独立 Git 克隆和同版本号的合成 v2 前代包，提交字段 fe4815c3bebcdc9b28a65788905b97d49b9bada1。后者以独立包回执摘要绑定，未把 Git 来源资格借给包来源。实际 v0.1.3 没有发行该应用包。

使用 Windows PowerShell 5.1，项目三个 Release 请求由本地冻结材料替代传输，官方 Python 3.14.11 嵌入 ZIP 由官网取得，准备及 VerifyOnly 成功。维护 ZIP SHA-256 为 `3f256242d161e1318acfde10a11704ed602476c8d6a525a98003b364085b0478`，两条路径使用同一个 59,240,891 字节自用 ZIP，SHA-256 为 `fe5341bbb9937afacf65e90f4f2f57d33d9d89b387b666f66ab52f0c588e5d79`。没有使用成员账号、Token、gh、PowerShell 7 或 Git 凭据助手。Git 来源只用本地 Git 读身份，不执行切换、同步依赖或网络取材。准备前构建旧安装夹具使用的工具不计入成员路径。

### L3 保护与回滚

- 版本对增加降级拒绝。Git 依赖标记按原 3.12.14 判断，避免受工具 3.14.11 影响。v2 操作记录按实际格式封存，安装外工具与两套负载、运行时、来源和同实例清单绑定，恢复时重验私有工具。重复完成调用核对数据与实际环境，保留历史 v1 账本兼容性。
- 组件与集成测试覆盖两条任务的请求键、远端 ID、先后顺序、槽位、全局保护及版本、产物可读性和数据 ACL。未知或在途任务、配置漂移、工具或备份损坏、目录身份变化及新数据拒绝切换。向 v2 真实账本路径注入超时、权限错误与重建改名中断，暂不可核验不重建，确认损坏才隔离，原清单续办并重复回滚保持原件。恢复窗口内须保留外置工具、备份目录、原目录和恢复镜像，确认不再需要恢复、没有待续办操作且获准后再清理。测试用隔离实例随演练结束销毁。
- 用本地临时适配的 Sandbox 驱动、仓库来宾观察器和实际维护 CLI 验证。先确认外网可达，再在来宾内禁用网络适配器，复核无可用网卡和默认路由、外部 TCP 对照失败，逐阶段复查。两条来源均在同一来宾内完成各自的诊断、切换、版本检查、协议自检及按备份 ID 恢复。临时夹具初次因 PowerShell 内联 Python 引号及变更后的 ZIP 位置失败，分别改用脚本文件和修正后的隔离路径。未将失败轮次计入通过。

### 最终隔离结果

| 来源 | 备份 ID（前八位） | 七个阶段 | 观察到的 Python 进程 | 原生调用参数检查 | REST / GraphQL / 其他外部尝试 |
|---|---|---|---:|---:|---|
| v0.1.3 Git | 19435702 | 全部退出 0 | 31 | 98 | 0 / 0 / 0 |
| 合成 v2 包 | 21329313 | 全部退出 0 | 31 | 9 | 0 / 0 / 0 |

Windows 10.0.26100 来宾，依次为原版、package-doctor、package-upgrade、目标版本、目标协议、package-rollback、原版协议。每个阶段独立匹配根与子进程观察记录。无下载缓存，回滚前将来宾可见的唯一目标 ZIP 测试副本截为 1 字节，移走材料，禁用目标 python.exe，再破坏保留的来源解释器入口。使用安装外工具与同一备份清单，验证 UPGRADE_OK、ROLLBACK_OK 和原提交。Git 恢复原 HEAD、锁定虚拟环境及原机保留的 3.12.14 基础解释器引用，包恢复原 3.14.11 私有环境。两条路径在升级与回滚后分别比对 .env、SQLite、外置产物摘要，维护程序同时核对凭据绑定、偏好、托管素材及目录权限。初次合成包演练尚可见原 ZIP，以上仅取失效后重做结果。观察限于应用、受测子进程及允许的原生命令参数，未进行整机审计。

最终 uv run --frozen pytest 定向覆盖 test_protocol_probe、test_standalone_maintenance::test_supported、test_embedded_distribution、test_application_package、test_application_maintenance、test_application_inputs、test_application_routes、test_ci_package_gate，共 272 通过，51.06 秒。全仓 Ruff 检查和格式（363 个文件）、指定私有解释器的 Pyright（默认 .venv 提示，0 错误及警告）、MANUAL.md 静态检查通过。此次完成 3.5、5.6、6.2、6.4–6.6、7.3–7.4，共 37/49。剩余第 8–10 组，未验收实际 Host、真实第四层或正式发行。未调用供应商。

五次 Sandbox 实例均已停止。确认私有进程和链接范围后移除本轮克隆、运行时、组装件、下载、隔离环境和观察日志，复扫缓存为空。[资源清单](test-resource-register.json)已更新。未同步主规范或归档。

## 2026-12-22 · 第 8、9 组 · 成员组装与第四层本地演练

### 手册与来源

- 当前功能工作树 MANUAL.md 的上次提交为 2541104。前序六主题变更尚未出现在该基线，沿用其六主题、公开回填与本地副本过渡约束，保留 v0.1.3 Git 路径。新包无正式版本。公开维护 ZIP 不能单独安装，成员本人取材，不发布自用成品。
- Windows PowerShell 5.1 在私有目录读取手册真实命令，输入隔离夹具参数，执行同版准备、独立复验、工具展开，返回 TOOL_VERIFIED。以编辑器替身核对模板首次创建及已有 .env 原值保留。三种 Host 只核对静态绝对路径和参数。安装与协议自检另在断网来宾完成。
- 本地演练用合成版本 9.9.9 和模拟发布记录。目标身份字段借用本地 origin/main 的 ca3942eddeeb72b2c5a170cbad2d5d6c47ef34f7，仅供祖先关系演练，不能表明该提交含当前代码或已发布。发布登记沿用维护者负责、Agent 执行。绑定官方输入、双渠道锁与随包许可材料，项目公开件排除运行时及 VC DLL。

### 隔离路径与证据边界

- 联网 Windows Sandbox 仅替换三件未公开项目附件的发送动作，使用只读冻结件。系统 Windows PowerShell 执行经独立摘要确认的准备指令，取 qualification.json、SHA256SUMS.txt、维护 ZIP，并从 Python 官网下载 3.14.11 Windows x64 嵌入 ZIP（12,663,205 字节，SHA-256 52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964）。未经替换的指令再次复验。核验块 SHA-256 db84a8636bc55494564b4596abf69197db71af9ba363fa9a618121c6709421f8，指令 b323d9eb19e1050372fb7cfad8376d6645f92f03114b74ea2f3944474569c066，自用 ZIP dd6cb5e43733fe406eba4cf4047e3c1435afae6e96c31417186e6bdb838d71b8。
- Git 真实来源为本地 v0.1.3（fe4815c3bebcdc9b28a65788905b97d49b9bada1），旧环境另备在隔离夹具中。没有正式前序应用包，包间升级使用合成前序，未增加正式支持组合。回滚时独占锁住输入 ZIP、移走材料、目标及原解释器，根外工具恢复原版，核对备份身份、.env、任务库、产物和协议。续办复调未重换实例，新增数据阻止覆盖。
- 限于组装入口请求名称和来源规则、隔离前后 TCP 对照、断网成员及子进程应用事件和原生命令审核。无整机网络取证。候选测试不证明实际 GitHub 下载、托管运行器能力、发布作业、审批、正式 A/B 或实际 Host。公开后须用独立确认的真实核验块和对应指令重做。

### 本地结果与复验

- 1 个联网组装来宾、11 个独立断网来宾，身份不复用。逐组使用 ci_application.prepare / exercise，归并本次实际输出，使用 candidate 对应锁路径的隔离控制副本，在外层目录执行无第三方包的 gate.metadata、snapshot 和 validate。另以工作树不同版本锁实测拒绝 wrong Git lock。五件冻结前后一致、组装与断网输入一致，汇总摘要 e03fcc02ddb8b3d93deacebff7ec042819d4d9395f1c94174a800f12d3c5d2b1。41 阶段包括 clean 4、Git 7、synthetic 8、batch/corrupt/unsafe/legacy/lock/space 各 1、resume 9、new-data 7。每组断前可达、断后不可达，逐阶段隔离检查通过；所观测成员、子进程及被拒事件中的 REST、GraphQL 和断网外部请求均为 0。准备阶段只记录前述四项，不含平台和独立对照。
- 第四层汇总按控制副本定位锁，将 packaging 依赖限于构建函数。缺组、重复、混批、错误退出码、组装实例重用、缺子进程计数、非零尝试、回滚缺失及输入漂移等负例均拒绝。发布流程夹具用模拟元数据与真实批次核对，二进制结构由上述真实本地五件单独验证；公开状态、两次审批、标签、作业与附件核对均为模拟。未创建发布事实。
- 使用 uv run --frozen pytest -q，基目录和缓存独立。首轮 309 通过、2 失败，旧手册夹具取错代码块，模拟附件文件名不能当作真实压缩包。修订后 501 通过、5 项新登记测试受临时工作目录影响。改用项目根。文档与分支夹具初跑 194 通过、3 失败，按内容定位 Git 命令后复跑 test_ci_docs、test_ci_backfill、test_ci_manual_only、test_ci_gates、test_ci_flow、test_manual_gate 和 test_manual_deployment 共 230 通过，退出 0。
- 扩展回归包含 test_manual_deployment、test_ci_package_gate、test_embedded_distribution、test_release_control、test_quality_schema5、test_application_routes、test_application_inputs、test_application_maintenance、test_application_package。506 通过，新增三项已按预期拒绝，但误把夹具预设目录当作新增，定向复现 115 通过、3 失败。改为比较前后目录，最终复跑 test_ci_package_gate、test_application_inputs、test_embedded_distribution 共 118 通过，退出 0。批次交叠，不合计，不代表全量。全仓 Ruff 检查及格式检查通过（363 文件），Pyright 显式指定私有解释器，提示默认 .venv 不存在，结果 0 错误、0 警告。手册校验通过，当前 Git v0.1.3；OpenSpec 严格校验、文档检查和 git diff --check 通过。
- 收尾核对 Windows Sandbox 列表为空，专属进程不存在，检查 1,336 个内部符号链接后移除链接和本轮 v2run，临时安装、Git 副本、组装材料、工具及结果均清理，工作树内 .cache 复扫为空。第 10 组保留跨渠道最终复核与全阶段资源核对。

## 2026-12-22 · 10.1–10.2 跨渠道集成复跑

### 基线及第一层检查

- 本轮开始时 change 为 47/49。工作树 feature/introduce-complete-application-distribution，HEAD 3b623d7，含未提交修改。原登记的 12 条任务记录均为 removed，逐路径检查不存在，工作树内缓存和 Windows Sandbox 实例列表为空。复用原功能工作树，不操作其他工作树。
- 本机 uv 0.14.0、CPython 3.12.14、私有项目环境。uv build 构建当前 0.1.3 的服务源码包及 wheel，另构建维护 wheel；三个产物均通过 inspect_source / inspect_zip。uv 提示缓存位于源码根下，实物检查未发现夹带缓存。uv run --frozen zhenzhen-seedance-video --version 返回 0.1.3。未改项目版本、全局工具链或 CI 固定版本。
- uv run --frozen ruff check .、ruff format --check .（363 文件）、python scripts/check_manual.py MANUAL.md 和 pyright --pythonpath 指向专用 verify 解释器均退出 0。Pyright 提示默认 .venv 不存在，显式解释器下 0 错误、0 警告。手册为静态检查。
- 使用 pytest --collect-only 和 ci_suite.Suite 分别对收集列表的副本执行选择，隔离 deselected 统计。共 1,797 项；dev 单元 335、组件 909，main 契约 259、集成 192，两层互斥，余下 102 项为 release_only。仅做本地选择核对，不声称远端 quality 或全仓通过。

### 同批材料

- 在临时项目副本内使用 9.9.9、模拟证明与候选核验块，借用本地 origin/main ca3942eddeeb72b2c5a170cbad2d5d6c47ef34f7 作祖先关系输入。非真实提交对应的发行物。项目锁定轮子与官方 ZIP 共 69 项下载输入逐项核对摘要。冻结五件并检查内层，递归扫描 5,055 项，未发现试验包、用户 .env、任务库、测试路径、媒体、官方嵌入 ZIP、解释器或两件 VC DLL。
- 核验块 SHA-256 63c794a9b2ef1943e27280ac5e52636da85e83d2c605bfb7a13d4a2242996798。无凭据联网来宾读取三件只读项目夹具并从 Python 官网获取固定原包。自用 ZIP 59,240,811 字节，SHA-256 a3774d49e1a5b087f0eff31cdb99e28b3f8b361e8c4db8da3ef8060763ba3dd3。与上一次不同批，未复用旧成品或来宾证据。

### 断网矩阵及异常处理

- 用同一私有项目副本下的 ci_application.prepare / exercise 串联一次联网组装与 11 个断网来宾，汇总调用 ci_package_gate.validate，退出 0。五件前后不变，独立实例与输入对应，报告摘要 247e232c42c4a6117ab5ee289cdaa76a0ed31493eeccb321cf14e00d31ec2fcf。
- 共 41 阶段。首次安装含重复拒绝 4，真实 Git v0.1.3（fe4815c3bebcdc9b28a65788905b97d49b9bada1）迁入与恢复 7，合成前序升级与恢复 8，错批、损坏、危险路径、旧入口、锁和空间拒绝各 1，中断续办与恢复 9，新增数据保护 7。每组 TCP 对照先可达后不可达。三组显式恢复在目标成品不可读、目标材料及应用入口移走、旧解释器不可用的条件下复验原身份、备份、协议和 .env、SQLite、产物摘要，均保留。无正式前序应用包，不据此批准正式版本对。
- 组装请求清单仅有 qualification.json、SHA256SUMS.txt、维护 ZIP 和 Python 官方原包。成员及受观测子进程、被拒事件的 REST、GraphQL 和断网外部请求计数均为 0。控制通信和断网对照另计。未做系统抓包、未请求真实供应商。来宾回收后 wsb --raw list 为空。
- 初次 19 文件回归 885 通过、11 失败。并行补充组 161 通过、1 失败。安装夹具继承 UV_PROJECT_ENVIRONMENT，嵌套 uv sync --no-dev 指向私有测试环境，尝试移除占用中的 pytest.exe，随后出现 pip、coverage 等依赖缺失。测试隔离夹具现移除该变量并增加断言，未更改成员端实现。单独环境复跑 895 通过、旧版 PowerShell 1 失败；补充组深目录下 _cffi_backend 加载失败，移至同盘短路径后 162 通过，长路径兼容性未作承诺。
- 短路径合并验证在本机 uv 0.14.0 下为 1,061 通过、1 失败。历史 scripts/maintenance.py 的第一步严格匹配 uv 0.12.9。保留旧准入逻辑，仅在临时目录安装 0.12.9 并调整测试子进程 PATH，复核两套工具构建结果。上述测试批次重叠，不累计计数。

### 结论

- 私有 uv 0.12.9 下同一轮 uv run --frozen pytest -q 共 **1,062 通过，退出 0，516.66 秒**。范围为 tests 下 test_application_*、test_ci_backfill、test_ci_docs、test_ci_flow、test_ci_gates、test_ci_manual_only、test_ci_package_gate、test_ci_suite、test_embedded_distribution、test_maintenance、test_manual_deployment、test_manual_gate、test_quality_schema5、test_release_control、test_release_regression、test_standalone_maintenance、test_network_acceptance、test_ci_tier、test_installation、test_protocol_probe、test_quality_gate、test_cli、test_isolation。含 Git 旧维护入口升级回滚、干净安装及 stdio、应用渠道和恢复边界。未运行其余全仓测试。
- 本轮候选使用本机 uv 构建，按 CI 固定版本另行构建验证的是当前项目服务双包和维护 wheel，未混入候选五件。本地结果不能替代受保护 main 第四层、正式公开下载、双审批及正式 A/B。未同步主规范或归档。

### 10.2 资源复扫

- 12 个来宾逐个退出，列表为空。逐目录检查边界、占用及内部链接，已移除工作树 .cache/v2run、空 test-runs 和外层 .cache/i10、x10、y10。临时解释器、私有 uv、依赖、旧版克隆、组装结果、状态和测试日志均随目录移除。清单中本 change 16 条历史及本轮记录对应路径全部不存在，功能工作树内 .cache 为空。未新建或删除其他工作树。全局 uv 仍为 0.14.0。OpenSpec 严格校验、文档检查、git diff --check 及暂存区空检查通过。

## 2026-12-22 · 归档前复核（openspec-verify-change）

**结论：暂缓归档。** 复核起点为 spec-driven、49/49、all_done。逐项核对后重开 3.7，当前 48/49。1 项阻断、2 项警告、1 项建议。本轮只读复核实现，更新任务状态和本记录，未重建发行物或重跑上轮回归。

| 维度 | 复核结果 |
|---|---|
| 完整性 | proposal、design、tasks 与 5 份变更规范均可读。7 项新增、7 项修改，无删除或重命名。49 项有对应工作记录，3.7 的返回命令不满足完成条件。 |
| 正确性 | 14 项要求均找到实现，按 62 个场景对照代码、测试及上述记录。首次组装的输出契约和失败诊断有缺口。场景映射不等于 62 次现场实测。 |
| 一致性 | 六项设计决策均有落点。沿用 Git 兼容入口、独立应用锁、根外恢复、五件冻结与双审批。3.7 未延续包外可信入口的作用域。受信脚本、维护模块和隔离测试的组织方式与现有工程一致。 |

### 任务与证据索引

| 范围 | 复核依据 |
|---|---|
| 1.1–1.5、2.1–2.4 | scripts/embedded_build.py:26–239、build_application.py:313–377、application-review.json、测试 test_application_inputs、test_embedded_distribution。项目附件排除运行时，官方原件由成员取材。旧 application-v1 演练不能替代 v2。 |
| 3.1–3.7、4.1–4.4 | scripts/application_bootstrap.ps1:44–387、maintenance/src/seedance_maintenance 下 application.py:60–270、package_install.py:27–190；服务 config.py:121、runtime.py:76、protocol_probe.py:18–154。对照首次断网安装、复验及 test_application_package、test_application_maintenance。 |
| 5.1–5.6、6.1–6.7、7.1–7.4 | application_routes.py:17–37、application_source.py:58–142、package_transfer.py:64–548、offline_source.py:98–134；test_application_routes、test_application_maintenance、test_standalone_maintenance。区分官方 Git v0.1.3、合成前序、历史 Git 维护，不外推未验组合。 |
| 8.1–8.3 | MANUAL.md:3–662、docs/member-assembly.md、scripts/check_manual.py:445–523、test_manual_deployment 和 test_manual_gate。六主题及新旧分流已覆盖，手册单独执行的安装步骤有效，未覆盖直接执行准备结果的 Verify 字段。 |
| 9.1–9.7 | .github/workflows/release.yml:139–237、scripts/ci_application.py:82–244、ci_package_gate.py:89–207、release_control.py:455–472、audit_public_release.py:80–110。test_ci_package_gate、test_release_control、test_quality_schema5 和本地真实五件校验互补。未用模拟批准替代公开证据。 |
| 10.1–10.2 | 见上节单次 1,062 项、同批 12 来宾 41 阶段及分层选择。复扫 16 条本任务记录均为 removed，登记路径均不存在，功能工作树缓存为空。 |

### 问题与归档边界

1. **阻断 3.7**。变更规范 complete-application-distribution/spec.md:21–23 要求报告平台和复验方式。MANUAL.md:24–43 使用 & 调用子作用域，行 40 创建的 TrustedEntry 不会留给调用者。scripts/application_bootstrap.ps1:357 返回 Tag、Path、SHA256、Verify，缺平台，Verify 引用了该临时变量。在 Windows PowerShell 5.1 无配置会话中，取实际返回表达式，以本地文件代替成品并用无副作用入口复现作用域。退出后变量不存在，执行返回命令得到 BadExpression。若外层已有同名变量还可能误用旧入口。此复现仅检查输出和作用域。MANUAL.md:110–134 另行认证和创建入口，既有安装证据仍有效。修复应返回平台、可独立执行且先认证包外指令的复验命令，禁止依赖旧会话或包内未核验脚本。对新建和复用两条路径检验新会话、外层同名变量、指令替换和含空格路径后再勾选。
2. **警告 · 材料诊断**。scripts/application_bootstrap.ps1:47–49 多处共用 FILE_DIGEST，能拒绝损坏，但未区分证明、项目 ZIP 和官方原包。建议保留错误码并携带安全材料名及换新路径重新准备提示，覆盖截断与替换。
3. **警告 · 第四层环境证据**。首次来宾记录（本文件第 204–205 行）核实过默认 VS 目录、系统同名 DLL 和私有加载位置。scripts/ci/application.ps1:36–46 自动基线仅检查部分命令和环境变量。建议在实际第四层记录相同的轻量 VC/VS 基线，不能把命令不存在推断为系统没有预装 VC。联网阶段以限定请求清单为据，断网阶段才有成员、子进程和拒绝计数，不宣称整机观测。
4. **建议 · Windows 路径**。深目录异常来自源码安装夹具，短路径 162 项和最终固定工具链 1,062 项通过，不能据此确认唯一根因，也未证明所有路径都可用。与嵌入式离线安装分开判断，不单独阻断归档。建议手册给出短本地目录示例和 DLL 加载失败时的重试指引，勿移动已有安装或删除用户数据。

真实第四层、正式发布与同版 A/B 是后续启用条件，未执行本身不阻断本地变更归档。真实第四层须另授权并核对运行器隔离能力，缺证停止。公开后须以真实附件和独立依据复验。A 覆盖全部推荐成员路径，B 验证本地实施副本及交付隔离；两项未同时通过前继续必要的公开手册回填。未同步主规范，未归档。

## 2026-12-22 · 3.7 复验命令及平台回归

已修复上节阻断项。scripts/application_bootstrap.ps1 在新建和同版复用时均返回已核实的 Platform（win_amd64）。Verify 携带本批次标签、提交、核验块、包外入口与成品摘要，路径在目标机输入。先核对系统 PowerShell、入口原始字节及成品，再从同一份已验字节创建脚本块执行 VerifyOnly。手册独立输出完整命令，成员说明同步更新。

- Windows PowerShell 5.1、合成 v9.9.9。test_embedded_distribution.py 使用合成上游核验结果，保留实际 ZIP 读写、核验块摘要、结果生成和跨进程复验。新建与复用结果一致，删除准备目录中的 notice.json 后可复用。换路径（空格和单引号）、新会话、同名旧变量均通过。替换 ZIP 或入口分别拒绝为 KIT_DIGEST、ENTRY_DIGEST，替换脚本未执行。
- 首次定向测试因继承模块搜索路径找不到 Get-FileHash，在测试子进程启动前临时移除 PSModulePath，由系统加载默认模块，定向复跑通过。最终使用共享虚拟环境解释器运行 pytest -p no:cacheprovider，覆盖 test_embedded_distribution、test_manual_deployment、test_manual_gate，120 项通过（150.53 秒）。全仓 Ruff check 和 format --check（363 个文件）、手册静态校验、手册准备段模拟输出检查均退出 0。
- 本轮只复验受影响路径，未重跑完整来宾、构建及全量套件。入口字节已变，后续须使用新冻结批次及匹配摘要。材料诊断和第四层环境基线仍为非阻断改进。真实第四层、正式发布及同版 A/B 仍待执行，保留原有过渡条件。

## 2026-12-22 · 3.7 修复后归档前复核（openspec-verify-change）

**可以归档。** 本节取代上次因 3.7 暂缓归档的结论。0 项阻断，2 项非阻断改进。原深目录 DLL 风险及短路径建议沿用，不扩大为全路径兼容声明。

| 维度 | 复核结论 |
|---|---|
| 完整性 | spec-driven，49/49，任务文件完整。五份增量规范共 14 项需求、62 个场景。沿用上节分组索引，核对实现及测试，未发现缺失的需求实现。 |
| 正确性 | 14/14 项可定位，按场景检查代码、测试与既有演练记录。重点复验 tasks.md:38、complete-application-distribution/spec.md:21–23。场景覆盖核对不代表重新执行所有场景。 |
| 一致性 | 与 design 决策 2、6 及原有包外信任方式一致。沿用同一引导入口和既有 PowerShell 测试夹具，未引入第二套准备入口。 |

- scripts/application_bootstrap.ps1:256、340–381 先限定项目和官方运行时平台，再返回清单平台 win_amd64。新建与复用共用结果。复验重新读取本机路径，核对包外入口原始字节和成品摘要，从已验字节创建脚本块，携带原标签、提交和核验块摘要进入 VerifyOnly。
- 共享解释器执行 pytest -q -p no:cacheprovider tests/test_embedded_distribution.py（私有 basetemp），67 项通过，12.82 秒，退出 0。含第 495 行起的跨进程回归和拒绝入口、成品替换。手册静态校验通过。
- 另在系统 Windows PowerShell 5.1 运行 MANUAL.md:24–46 原段，使用上述测试的合成 v9.9.9 材料、模拟交互输入。新建与复用显示结果一致。取控制台实际输出的命令，移除准备目录的 notice.json、移动 ZIP 后在两个新进程运行，空会话及含旧 TrustedEntry 的会话均返回正确平台、新路径和相同命令。临时驱动首轮环境键大小写错误，修正驱动后通过。未替代真实发行材料核验。
- 保留两项改进。scripts/application_bootstrap.ps1:47–49 可为 FILE_DIGEST 补安全材料名及重新准备提示。scripts/ci/application.ps1:36–46 可补记默认 VS 目录及 VC 运行库基线。
- 本地归档不启用正式渠道。未重建候选，未复跑全仓或来宾。真实第四层须另获授权后以新入口及同批冻结材料执行，正式发布、公开附件复核、同版 A（全部推荐路径）和 B（本地实施副本及交付隔离）均待执行。两项未同时通过前继续必要的公开手册回填。未同步主规范或归档。
- 复用已清空的 .cache/v2run 路径。核实并移除 27 个内部测试链接和临时目录，复扫工作树缓存为空。文档检查、OpenSpec 严格校验和 git diff --check 结果见本次复核交付报告。

## 2026-12-22 · 主规范同步与归档

已在独立工作树归档 [introduce-complete-application-distribution](../openspec/changes/archive/2026-12-22-introduce-complete-application-distribution/proposal.md)。spec-driven 四类产物完成，49/49 项任务已勾选。归档前变更严格校验通过，五份主规范合并后逐条回读，14 项需求及 62 个场景与增量一致，未改动其他需求和既有 Purpose。全仓 17 份主规范严格校验通过。归档前后 9 个文件的相对路径及 SHA-256 一致，含 .openspec.yaml，活动变更已移除。

| 主规范 | 新增需求 | 修改需求 |
|---|---:|---:|
| [完整应用交付（新建）](../openspec/specs/complete-application-distribution/spec.md) | 4 | 0 |
| [第四层发行证据](../openspec/specs/ci-release-evidence/spec.md) | 2 | 0 |
| [工程实践](../openspec/specs/engineering-practices/spec.md) | 0 | 1 |
| [手册编写](../openspec/specs/manual-writing/spec.md) | 0 | 4 |
| [独立维护工具](../openspec/specs/standalone-maintenance-cli/spec.md) | 1 | 2 |

两项非阻断改进仍保留。为 FILE_DIGEST 增加安全材料名及重新准备提示，在第四层补充 VC 运行库与 VS 环境基线。Windows 深目录下源码安装夹具的 DLL 加载异常根因未定，短路径通过不代表所有路径兼容。

本次仅归档本地变更，未重新构建或执行发行验收。真实第四层需另行授权，以新入口和同批冻结材料执行。正式发布、公开材料复验、同版 A（全部推荐成员路径）与 B（本地实施副本、复验及交付隔离）均待执行。两项未同时通过前继续必要的公开手册回填。

### 合入前链接复查

移动归档时九件文件摘要一致。随后对全部变更文档执行本地链接检查，发现归档目录增加一层后 design.md 和 tasks.md 中指向本记录的相对路径失效。已为这两处链接补一级父目录，未修改设计决策、任务内容、完成状态或五份规范。

### 第三层 Windows PowerShell 测试进程超时

#80 的第二层 1,245 项通过。#81 在候选 dc22ef7a 上的 [第三层运行](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50980935258) 两次分别为 449 通过、2 超时和 447 通过、4 超时。均为 test_package_system_bootstrap 的独立 powershell.exe 进程超过 25 秒，涉及 ok、duplicate，第二次还包括 case、overflow。未证实耗时发生在哪个内部阶段。原样本机 13 项通过（12.91 秒）。只将该合成契约测试的进程等待上限改为 90 秒，仍需逐项核对成功和拒绝行为，无跳过或自动重试，不改变实际入口、业务超时或生产策略。修改后本地 13 项通过（12.25 秒），全仓 Ruff 两项通过。须以新候选独立验收，不能沿用旧运行。

## v0.1.4 公开后复验与手册校正（2026-12-23）

- [正式发行](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/releases/tag/v0.1.4) 493981957，目标 e99e8bdb89820a2f87c2881dc0e8235a85090b0a。沿用已核实的公开核验块原件与包外指令，摘要及五件附件见[手册](../MANUAL.md#验收记录)。使用正式证明、校验和、维护 ZIP 和 Python 3.14.11 官方嵌入式原包重新组装。工作站联网准备使用已有代理。断网复验、首次安装、拒绝重复安装及本地协议已单独通过。
- 迁入轮自用包 SHA-256 为 7dc15260a3404ced9cd66e937ec14374137f4c17145d988ca61bd47c397528c3，仅标识本次组装。独立 Git v0.1.3 安装来自 fe4815c3bebcdc9b28a65788905b97d49b9bada1，按原锁安装。脚本 scripts/ci_application.py 的 git 场景在 Windows Sandbox 内禁用来宾网卡，无默认路由，外部 TCP 对照为通、断、通。原版检查、诊断、迁入、目标版本、协议、回滚与原版协议七步均在断网阶段退出 0。
- 回滚前锁住自用包、移走材料目录并使新旧解释器入口失效。保留的工具与同一备份清单恢复至上述 v0.1.3 原提交。迁入后、回滚后均与初始合成数据逐件比对，.env、含一条任务的 tasks.sqlite3、输出文件及托管素材的 SHA-256、所有者、组、DACL 全部一致。应用观测范围内 REST、GraphQL、外联尝试均为 0，未做整机审计。未验证实际 Host 或调用真实供应商。正式包间升级与其回滚仍待验证，合成演练不计为正式验收，手册 A/B 切换条件未同时满足。
- 本轮依据以上实测记录修订手册、组装说明和校验器，未重复运行 Sandbox。校验器限定来源与恢复版本、当版验收记录及包间升级边界。隔离运行 test_manual_deployment、test_manual_gate、test_ci_docs、test_ci_manual_only、test_ci_backfill 五组，128 项通过（163.03 秒）。手册静态校验、全仓 Ruff 检查与格式检查通过。未运行全仓测试、构建或远端 CI。

### v0.1.4 路径模板与手册回归

完整包首次安装和 Git v0.1.3 迁入共用离线目录及安装根模板。系统 Windows PowerShell 5.1 用合成指令实跑带空格的路径、同窗口组装传值与重新设置目录后复用摘要两种情况。核对工具及材料路径、复验先于准备工具、应用目录不被提前创建。另用正式原件对照核验块和包外指令摘要，执行校验段到创建可信脚本块为止，未调用实际下载、安装、Host 或供应商。未重跑 Sandbox。

初测修正合成摘要大小写和跨 PowerShell 版本模块路径继承。首轮五组 135 通过、2 失败，旧 Git 夹具从已移除的交互提示中间接取得独立渠道说明，现显式提供示例正文。最终以隔离环境复跑上述五组，137 项通过（174.70 秒）。手册校验、全仓 Ruff 两项（371 文件格式通过）、Markdown 链接、敏感信息和 git diff --check 均通过。未运行全仓测试或远端 CI。

### v0.1.4 统一维护根目录（2026-12-23）

手册 A 用 $McpHome 派生应用目录与 `D:\MCP\.maintenance\zhenzhen-seedancevideo-mcp\v0.1.4`。自用包、包外指令和核验块共用版本目录，完整包与 Git 工具分别使用 recovery 和 git 子目录。旧备份按原路径使用，未搬移任务库、产物或既有工具。

隔离环境中用带空格的根目录运行 Windows PowerShell 5.1 合成组装、摘要复用与 PowerShell 7 Git 核验块读取，三项通过。校验器回归覆盖项目隔离、工具及核验块错放、二次赋值等错误。上述五组 143 项通过（166.13 秒）。手册静态校验、全仓 Ruff 检查、格式检查（371 文件）、本地链接、敏感信息及差异检查通过。未执行真实下载、安装迁移、Sandbox、Host 配置、供应商调用、全仓测试或远端 CI。

## 2026-12-23 · v0.1.4 发布后手册默认目录实测

基线为 main `f049c9b892dedba7f5cc2d1795b793890c16faa3`，手册 blob `daa86067dc11ce9c99a7798a7c434f9440ef8085`。从该提交直接提取 PowerShell 代码块，使用 Windows Sandbox 内的 Windows PowerShell 5.1（SYSTEM）。来宾只有 C 盘，测试前在来宾内挂载临时 NTFS D 盘。保留原文 `$McpHome = 'D:\MCP'`，应用为 `D:\MCP\zhenzhen-seedancevideo-mcp`，维护目录为 `D:\MCP\.maintenance\zhenzhen-seedancevideo-mcp\v0.1.4`。

- 联网准备有环境限制。首个来宾运行原文组装时传输停滞，Python 官方 ZIP 对照请求返回 HTTP 200 但未下载完整，停止该来宾。改在宿主机隔离目录用已有代理执行组装，调整 A 的根目录，核验及组装代码块不变。复用正式核验块和包外指令，复核发布 493981957、提交 `e99e8bdb89820a2f87c2881dc0e8235a85090b0a`、发行证明、附件及官方 Python 3.14.11 摘要。自用 ZIP 共 59,245,773 字节，SHA-256 为 `a0032288aa9976d6ba40728b33078480e90d31165b90e43a98d299c295e31863`。
- 两个新来宾分别使用同一 ZIP。按手册放置材料，自动向 Read-Host 提供组装摘要、操作返回的备份 ID，未手填 ZIP 绝对路径。仅切换来宾网卡，断网阶段检查无活动网卡、无默认路由、外部 HTTPS 连接对照失败。
- 首次安装在无 Git、uv、gh、Python 命令的环境执行。复验、引导、安装和自检命令原文通过，返回 TOOL_VERIFIED、INSTALL_OK，核对安装路径、版本、提交及 `0.1.4 local=ok`，恢复来宾联网后对照成功。
- 迁入夹具使用 Git v0.1.3 原提交 `fe4815c3bebcdc9b28a65788905b97d49b9bada1`、锁定依赖、Python 3.12.14 和合成数据。首次准备发现换行差异，仅对来宾夹具设置本库 core.autocrlf=true 匹配 CRLF 签出，确认工作区干净后执行手册。两次 package-doctor 均无阻断且指向该 Git 原版，package-upgrade 返回 UPGRADE_OK 和目标提交，`0.1.4 local=ok`。
- 在同一断网来宾移开自用 ZIP 和 recovery 下的 materials，保留恢复工具与备份。清除路径变量后重跑 A，按备份 ID 定位原清单，package-rollback 返回 ROLLBACK_OK、相同备份 ID 和 Git 原提交，复核 HEAD 及 `0.1.3 local=ok`。迁入及回滚后分别比对 .env、含一条已结算任务的 SQLite 库、模拟视频及素材的 SHA-256、所有者、组和 DACL，四项均与操作前一致。恢复联网后对照成功。
- 上述断网命令块可按顺序直接执行。使用代码块自动化，未测人工剪贴板操作、普通用户权限、实际 Host、供应商或正式完整包之间的升级。来宾内默认路径联网组装未确认通过。

## 2026-12-23 · v0.1.4 单独交付手册与 Git 升级指引

基于 main 764fce526d7dce2525ee33160ca30d3b0561ab07 修订。Git v0.1.0–v0.1.2 从第 4 节独立开始，先向手册提供者取得 notice.json 原件并独立确认摘要。完整包另给固定提交的包外指令。20 处文档引用对应 10 份文件，已比对固定提交的 Git 对象和锚点。未改发行资产。

- 临时深目录首次检出受 Windows 路径长度限制，单次启用 Git 长路径后完成夹具准备。使用带空格的父目录、Git v0.1.0 真实检出及发布核验块跑新版查版与参数段，原提交 7b1535a2，目标 e99e8bdb。包外脚本标签原件摘要匹配。不执行实际升级或回滚。
- 隔离测试覆盖缺件、损坏或混版、独立链接、升级顺序、进程可见性与 CIM 查询失败。初次缺件夹具漏设模拟摘要，修正后两项定向通过，最终手册部署、手册门禁、单手册分类、CI 文档及回填五组共 144 项通过（133.51 秒）。另以 Windows PowerShell 5.1 验证模拟后端被拦截。无真实 Host、供应商或远端 CI 操作。
- 手册校验、全仓 Ruff 与格式检查（371 文件）、两个修改文件 Pyright、差异检查通过。未复跑全仓测试或构建。手册仍需配套交付核验块，单份 Markdown 无法替代原件。
