# Windows x64 成员自用包准备说明（候选）

本页是可信版本说明的命令模板。v0.1.4 为 application-v2 候选，正式支持待验收。不得把旧版或模拟核验值填入正式指令。v0.1.3 及此前的 Git 安装继续使用原版维护入口。实验 application-v1 不支持正式迁移。

## 联网准备一次

在 Windows x64 内置 Windows PowerShell 5.1 中执行。先从维护者独立可信的版本说明取得以下值。缺少其中任何一项或已知发行撤回时停止。不要从待验 ZIP 自取摘要或执行包内脚本。

- `$PackageTag`、`$PackageCommit` 分别为项目的正式标签和完整提交 SHA。
- `$Materials` 是已存在的个人本机目录绝对路径，内含发布者核验块原件 notice.json。保留原始字节。其独立 SHA-256 为 `$NoticeHash`。
- `$EntryPath` 指向从可信说明另存的[包外 PowerShell 指令](../scripts/application_bootstrap.ps1)原件，使用绝对路径。`$EntryHash` 为维护者在说明中独立核实的指令 SHA-256。两个摘要均使用 64 位小写十六进制。
- `$Kit` 为个人可写目录下的绝对 ZIP 文件名。目录须已存在，每版使用单独文件名。准备至少预留 125 MB，另留安装、探针副本和恢复空间。

在系统 Windows PowerShell 中整段复制[手册的联网准备命令](../MANUAL.md#1-下载)，按提示填写上述值。指令在运行前核对系统进程及文件摘要。保留系统代理、证书和执行策略，策略不允许时停止。

项目固定仓库为 `tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp`。取该版本的 qualification.json、SHA256SUMS.txt、维护 ZIP，另从 Python 官网取得固定嵌入式 ZIP。无需 GitHub 登录、Token、gh、Git、Python 或 uv。公开维护 ZIP 单独不能离线安装。

核对返回的标签、平台 win_amd64、成品路径和 SHA-256，另存这些值及完整 Verify 命令后才可断网。换机后可在新的系统 Windows PowerShell 5.1 会话粘贴该命令，依次输入包外指令和自用 ZIP 的本机绝对路径。摘要不符时停止。有效同版可复用，同名异版或损坏时保留原件并换新路径重新准备。只携带本人组装的自用 ZIP，不上传、不集中转发。另行保留可信指令及独立参数。

## 断网核验与首次安装

按[安装第一段](../MANUAL.md#2-安装)重填独立参数、成品摘要及本机绝对路径。使用尚不存在的材料目录，应用目录与材料目录互不嵌套。不要从自用包提取并执行引导指令。该段先复验再准备工具，须看到 TOOL_VERIFIED。仅首次安装继续执行 install 并确认 INSTALL_OK、回执、版本与协议自检。保留根外工具和恢复材料。已有安装请按[升级](../MANUAL.md#4-升级)选择来源，需恢复时查阅[维护](../MANUAL.md#5-维护)。

断网复验只覆盖留存材料声明时点。公开后由发布方按[第四层指南](four-tier-ci.md)核对实际发行、五件和审批记录，使用真实核验块原件及独立摘要重新组装并断网复验。有矛盾时暂停推荐，保留原安装及备份。候选演练不能替代上述结果。
