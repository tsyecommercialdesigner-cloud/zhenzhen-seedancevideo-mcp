# 成员安装与维护手册

## 1. 下载

**v0.1.5 已发布。v0.1.4 用户暂不升级。**

本页已填入正式版的完整提交和摘要。请通过维护者提供的独立渠道核对。

**Windows x64**　已有 Git v0.1.0–v0.1.2 请直接到第 4 节。完整包用系统自带的 64 位 Windows PowerShell 5.1，Git 源码安装或原目录升级用 PowerShell 7。正在恢复中断的升级？直接看[维护](#5-维护)，不要重新安装。

| 你的情况 | 操作顺序 |
| --- | --- |
| 第一次安装（推荐完整包） | [A](#a-设置目录) → [校验](#校验包外指令) → [B](#b-联网制作自用包) → [准备工具](#完整包准备工具) → [首次安装](#仅首次安装完整包) → [配置](#3-配置) |
| 已安装 Git v0.1.3 | [A](#a-设置目录) → [校验](#校验包外指令) → [B](#b-联网制作自用包) → [准备工具](#完整包准备工具) → [迁入原目录](#完整包路径选择)。跳过首次安装 |
| 已有本版自用 ZIP 和独立摘要 | 跳过 B，执行 [A](#a-设置目录) → [校验](#校验包外指令) → [准备工具](#完整包准备工具)，再按安装来源继续 |
| Git v0.1.0、v0.1.1 或 v0.1.2 | 直接执行[Git 原目录升级](#git-原目录升级)，无需先做 A 或 B |
| 想从源码新装 | [A](#a-设置目录) → [Git 参数准备](#共用参数准备) → [Git 首次安装](#git-首次安装) |
| 已是 v0.1.5 或来源不明 | 不覆盖安装。版本不明先[核对来源](#完整包路径选择) |

新安装默认 provider，配置密钥后提交生成任务可能收费。安装自检不需要密钥。已有 local 配置升级后仍保留。

### A 设置目录

**只改第一行 `$McpHome`**，例如改为 'E:\MCP'。在同一窗口分段执行，报错就停。重开窗口先重跑 A。

| 用途 | 默认位置 |
| --- | --- |
| 应用目录 | `D:\MCP\zhenzhen-seedancevideo-mcp` |
| 本版维护目录 | `D:\MCP\.maintenance\zhenzhen-seedancevideo-mcp\v0.1.5` |

A 自动创建维护目录，不会移动任务库或视频输出。自用 ZIP 和核验材料放在这里，完整包恢复工具在 recovery 子目录，Git 维护工具在 git 子目录。不要把维护目录放进应用目录。请选择本地可写磁盘，避开链接和同步盘。离线包预留 125 MB，安装和自检另留 1 GB，升级还要留出备份空间。

**已有安装**　把 $McpHome 设为原安装的父目录。若原文件夹名不同，只把下方 $RootDir 的赋值改成原安装绝对路径，保留项目名。核对输出后再继续，不要创建第二套安装。已有恢复材料不随模板迁移。

```powershell
$McpHome = 'D:\MCP'
$ErrorActionPreference = 'Stop'
if ($McpHome -notmatch '^[A-Za-z]:\\') { throw '请使用本地磁盘绝对路径' }
$ProjectName = 'zhenzhen-seedancevideo-mcp'
$PackageTag = 'v0.1.5'
$RootDir = Join-Path $McpHome $ProjectName
$ProjectDir = $RootDir
$KitDir = Join-Path $McpHome ".maintenance\$ProjectName\$PackageTag"
$KitHash = $TrustedEntry = $null
$Kit = Join-Path $KitDir 'Seedance-v0.1.5-win_amd64.zip'
$EntryPath = Join-Path $KitDir 'application_bootstrap.ps1'
$BaseDir = Join-Path $KitDir 'recovery'
$ToolDir = Join-Path $BaseDir 'tool'
$ToolExe = Join-Path $ToolDir 'python.exe'
$null = [IO.Directory]::CreateDirectory($KitDir)
"应用目录：$RootDir"
"维护目录：$KitDir"
```

Git 源码安装请跳至[共用参数准备](#共用参数准备)，旧版 Git 原目录升级请跳至[Git 原目录升级](#git-原目录升级)。以下完整包步骤无需预装 Git、Python、uv 或登录 GitHub。

### 校验包外指令

**制作新包需要两份原件。** 它们均不在 GitHub Release 的五个附件中。将文件原样保存到 A 输出的维护目录，显示扩展名，避免多出 .txt。

1. **notice.json**　向发给你本手册的维护者索取“v0.1.5 发布核验块原件 notice.json”。请对方以文件发送，勿复制聊天正文或另存 JSON。缺件请先停止，不能用 qualification.json 替代。
2. **application_bootstrap.ps1**　右键[下载固定提交的包外指令](https://raw.githubusercontent.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/ac53b902e6850a93aae55798b98c6c6038d4cd1d/scripts/application_bootstrap.ps1)，选择“链接另存为”。无法访问时向同一维护者索取原件。不要直接运行下载的脚本。

**已有自用 ZIP**　仅需 ZIP、独立保存的 ZIP 摘要和上述包外指令，跳过 B。

**新包和已有包都要执行下面的校验段。** 先通过独立可信渠道核对完整提交和两个摘要（见[验收记录](#验收记录)），不从 ZIP 取值。缺证、撤回或策略禁止时停止，不放宽执行策略。

```powershell
$PackageCommit = 'ac53b902e6850a93aae55798b98c6c6038d4cd1d'
$NoticeHash = '3022cb71c14b271fc7e78316952dd38d80488f1479658feb129b68353b975753'
$EntryHash = 'a499c9012a2afc2e58490132d698ed9c16250d6bd1297471ac1dd79ef2f3bb5e'
$TrustedEntry = $null
$system = Join-Path ([Environment]::SystemDirectory) 'WindowsPowerShell\v1.0\powershell.exe'
if ([Diagnostics.Process]::GetCurrentProcess().MainModule.FileName -ne $system) { throw 'SYSTEM_POWERSHELL_REQUIRED' }
if ($NoticeHash -cnotmatch '^[0-9a-f]{64}$' -or $PackageTag -cnotmatch '^v\d+\.\d+\.\d+$' -or $PackageCommit -cnotmatch '^[0-9a-f]{40}$') { throw '缺少可信参数' }
if (!(Test-Path -LiteralPath $EntryPath -PathType Leaf)) { throw '请先下载 application_bootstrap.ps1 到维护目录' }
$bytes = [IO.File]::ReadAllBytes($EntryPath)
$sha = [Security.Cryptography.SHA256]::Create()
try { $actual = [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-', '').ToLowerInvariant() }
finally { $sha.Dispose() }
if ($EntryHash -cne $actual) { throw 'ENTRY_DIGEST' }
$TrustedEntry = [scriptblock]::Create([Text.UTF8Encoding]::new($false,$true).GetString($bytes))
```

### B 联网制作自用包

**只有新包执行下面这段。** 命令从正式发行页获取维护材料，从 Python 官网取得运行时。已有自用包直接跳至[准备工具](#完整包准备工具)。

```powershell
if (Test-Path -LiteralPath $Kit) { throw '同名文件已存在，请保留原件' }
$Materials = $KitDir
$result = & $TrustedEntry -Materials $Materials -TrustedSha256 $NoticeHash -Tag $PackageTag -Commit $PackageCommit -Kit $Kit -Prepare
$KitHash = $result.SHA256
$result | Select-Object Tag, Platform, Path, SHA256 | Format-List
$result.Verify
```

核对 v0.1.5、win_amd64 和成品路径，**将 SHA256 和复验命令另存到可信位置**，然后可以断网。继续用同一窗口，无需手填路径或摘要。换版重新准备。公开维护 ZIP 不能单独离线安装。自用包仅限本人使用，不得转发或上传。详见[成员组装说明](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/764fce526d7dce2525ee33160ca30d3b0561ab07/docs/member-assembly.md)。

**完整包用户到此跳到[准备工具](#完整包准备工具)，无需运行下面的 Git 命令。**

## 2. 安装

### 完整包准备工具

沿用下载窗口。换机或重开窗口时，先执行 [A 设置目录](#a-设置目录)和[包外指令校验](#校验包外指令)，再粘贴联网时单独保存的 SHA256。不要用当前 ZIP 自算的摘要代替。

```powershell
if (!$KitHash) { $KitHash = (Read-Host '粘贴联网时保存的 SHA256').Trim() }
if ($KitHash -notmatch '^[0-9a-f]{64}$' -or (Get-FileHash -LiteralPath $Kit -Algorithm SHA256).Hash -ne $KitHash) { throw '自用包摘要不符' }
if ($BaseDir -notmatch '^[A-Za-z]:\\' -or $RootDir -notmatch '^[A-Za-z]:\\' -or (Test-Path -LiteralPath $BaseDir)) { throw '请核对绝对路径和材料目录' }
$Materials = Join-Path $BaseDir 'materials'
$null = New-Item -ItemType Directory -Path $BaseDir -ErrorAction Stop
& $TrustedEntry -Materials $Materials -TrustedSha256 $NoticeHash -Tag $PackageTag -Commit $PackageCommit -Kit $Kit -VerifyOnly
& $TrustedEntry -Materials $Materials -TrustedSha256 $NoticeHash -Tag $PackageTag -Commit $PackageCommit -Kit $Kit -Tool $ToolDir
$AppExe = Join-Path $RootDir 'app\python.exe'
$TargetArgs = @('--project-dir',$RootDir,'--materials',$Materials,'--tag',$PackageTag,'--expected-commit',$PackageCommit,'--trusted-sha256',$NoticeHash)
```

看到 TOOL_VERIFIED 后，**已有 Git v0.1.3 的用户直接去[迁入原目录](#完整包路径选择)**。工具和恢复材料位于离线包目录的 recovery 子目录，恢复期结束前不要删除。该目录已存在时不要覆盖，先确认上一次操作的状态。

### 仅首次安装完整包

确认应用目录不存在或为空。

```powershell
& $ToolExe -I -B -m seedance_maintenance.cli install @TargetArgs
if ($LASTEXITCODE -ne 0) { throw '安装未完成，请保留现场' }
```

看到 INSTALL_OK，核对版本、提交和目录。失败请保留现场。

### 完整包自检

首次安装或迁入成功后，在应用目录外执行。

```powershell
& $AppExe -I -B -m zhenzhen_seedance_video --version
if ($LASTEXITCODE -ne 0) { throw '版本检查失败' }
& $AppExe -I -B -m zhenzhen_seedance_video.protocol_probe
if ($LASTEXITCODE -ne 0) { throw '协议检查失败' }
```

确认版本与目标一致、退出码为零且出现 local=ok。协议自检使用隔离状态和占位配置，不生成视频，无需真实密钥。日常启动复用私有环境，不下载或更新。首次安装继续[完整包初始化](#完整包初始化)，迁入后核对原数据再更新客户端入口。

### Git 首次安装

在同一窗口完成[共用参数准备](#共用参数准备)。确认 A 输出的应用目录尚不存在。已有安装请走[升级](#4-升级)。

```powershell
$ErrorActionPreference = 'Stop'
if (!$ExpectedCommit -or $ExpectedCommit -notmatch '^[0-9a-fA-F]{40}$') { throw '需要完整的 40 位提交 SHA。' }
if (Test-Path -LiteralPath $ProjectDir) { throw '目标已存在，请按升级步骤处理。' }
New-Item -ItemType Directory -Path (Split-Path -Parent $ProjectDir) -Force | Out-Null
git clone --branch v0.1.5 --single-branch https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp.git $ProjectDir
if ($LASTEXITCODE -ne 0) { throw 'clone 失败，请检查仓库权限和网络。' }
$ActualCommit = (git -C $ProjectDir rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $ActualCommit -ne $ExpectedCommit) { throw '标签提交不匹配。' }
uv --directory $ProjectDir sync --frozen --no-dev
if ($LASTEXITCODE -ne 0) { throw '锁定安装失败。' }
uv --directory $ProjectDir run --no-sync zhenzhen-seedance-video --version
if ($LASTEXITCODE -ne 0) { throw '入口检查失败。' }
if (-not (Test-Path -LiteralPath (Join-Path $ProjectDir '.env'))) {
    [IO.File]::Copy((Join-Path $ProjectDir '.env.example'), (Join-Path $ProjectDir '.env'), $false)
}
```

版本预期输出 `0.1.5`；标签 checkout 为 detached HEAD 是正常的。安装后用本地编辑器填写安装目录 `.env`。文件是明文，应限制 NTFS ACL，仅授权实际运行账户和必要管理账户读取。安装不依赖维护者 `.venv`、测试文件或用户 HOME 中的 `.env`。

## 3. 配置

**想要生成视频？** 本版本新安装默认 `provider`；填写密钥后，正式提交新任务可能产生费用。旧安装显式配置的 `local` 不会因升级自动改变，详见[启用供应商生成](#启用供应商生成)。

### 完整包初始化

沿用实际安装根。下列命令仅在缺少文件时从应用模板复制到根目录。已有配置不会被覆盖。只在编辑器中填写 ZHENZHEN_SEEDANCE_API_KEY，隔离验收时只用占位值和显式 local。真实生成需要联网，可能收费。

```powershell
$Config = Join-Path $RootDir '.env'
if (-not (Test-Path -LiteralPath $Config)) {
    [IO.File]::Copy((Join-Path $RootDir 'app\.env.example'), $Config, $false)
}
notepad.exe $Config
```

### 完整包的客户端配置

只在自检通过后手动配置。将示例中的安装根替换为实际绝对路径。每个 Host 只保留一份同名服务，先备份再合并，恢复旧版时撤回本次改动。DSH 的两个旁路值须同时保留原有直连规则。

Codex Desktop

```toml
[mcp_servers.zhenzhen-seedancevideo-mcp]
command = 'D:\MCP\zhenzhen-seedancevideo-mcp\app\python.exe'
args = ["-I", "-B", "-m", "zhenzhen_seedance_video", "stdio"]
```

Claude Desktop

```json
{
  "mcpServers": {
    "zhenzhen-seedancevideo-mcp": {
      "command": "D:\\MCP\\zhenzhen-seedancevideo-mcp\\app\\python.exe",
      "args": ["-I", "-B", "-m", "zhenzhen_seedance_video", "stdio"]
    }
  }
}
```

DeepSeek Harness Desktop（desktop profile 的 cordis.patch.yml）

```yaml
- insert:
    - id: zhenzhen-seedancevideo-mcp
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: zhenzhen-seedancevideo-mcp
        transport: stdio
        command: 'D:\MCP\zhenzhen-seedancevideo-mcp\app\python.exe'
        args: ['-I', '-B', '-m', 'zhenzhen_seedance_video', 'stdio']
        env:
          NO_PROXY: 'localhost,127.0.0.1,::1'
          no_proxy: 'localhost,127.0.0.1,::1'
```

### 配置与初始化

以下初始化、日常启动、协议及客户端示例专供 Git 安装使用。

用编辑器填写实际安装目录 `.env` 的 `ZHENZHEN_SEEDANCE_API_KEY`，不填通用 API_KEY。示例密钥为空，未填写会明确失败；如要使用环境变量，删除该字段再配置进程／Windows 当前用户环境变量。文件优先，仅缺失字段回退；空、重复或非法值不回退。不要把密钥写进 Host JSON、命令行、截图或版本库。代理、CA、输出目录等见 [配置说明](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/764fce526d7dce2525ee33160ca30d3b0561ab07/docs/configuration.md)。

在 PowerShell 中运行以下命令；先执行 [A 设置目录](#a-设置目录)并核对应用目录。命令保留已有 `.env`，缺失时从空密钥模板创建，然后用 Notepad 打开：

```powershell
$ErrorActionPreference = 'Stop'
$EnvPath = Join-Path $ProjectDir '.env'
$EnvExamplePath = Join-Path $ProjectDir '.env.example'
if (Test-Path -LiteralPath $EnvPath) {
    Write-Host '保留已有 .env，请检查需要更新的字段。'
} else {
    if (-not (Test-Path -LiteralPath $EnvExamplePath -PathType Leaf)) {
        throw '缺少 .env.example，请核对安装目录。'
    }
    [IO.File]::Copy($EnvExamplePath, $EnvPath, $false)
}
notepad $EnvPath
if ($LASTEXITCODE -ne 0) { throw '无法打开 .env，请使用本地文本编辑器编辑。' }
```

在编辑器中填写并以 UTF-8 保存；不要把密钥写入 PowerShell 命令或历史。`.env` 是明文，限制 NTFS ACL，只允许运行账户和必要管理账户读取；修改后重启 Host 管理的服务。

### 启用供应商生成

1. 在实际安装目录 `.env` 填写 `ZHENZHEN_SEEDANCE_API_KEY`；本版本模板默认 `provider`，v0.1.0.dev2 模板默认 `local`。配置主题的本地检查可选；隔离探针不要求更改用户配置，不调用供应商。其他版本按其标签中的手册操作。
2. 若有效模式为 `local`，需要生成时将安装目录 `.env` 中的模式行改为 `ZHENZHEN_SEEDANCE_EXECUTION_MODE=provider`；该行缺失但旧版本仍默认为 local 时，添加该行。保存为 UTF-8，不要重复添加同名字段。有效模式只有 `local` 和 `provider`。使用进程／用户环境变量时须先删除或注释 `.env` 中对应字段，因为文件优先且空值不回退。
3. 正常退出同一 Windows 用户下连接此服务的**所有 Host**，等待并确认共享后端退出，然后重新启动 Host。不能确认旧后端退出时先停止排查；不要强杀后端或删除任务库。不同 Host 显式配置冲突时，新接入方会被拒绝。
4. 在 Host 中调用 `get_service_status({})`。期望 `execution_mode=provider`、`generation_execution=adapter_installed`；在 Host 已连接且后端正常调度时 `dispatch_allowed=true`。若仍显示 `local` 或 `not_implemented`，检查正在使用的安装目录 `.env`、配置优先级和旧后端是否退出；若显示配置冲突，统一各 Host 设置后重新启动。`provider=unverified` 表示未通过启动健康探测验证上游，并不证明供应商连接成功。
5. 检查模型能力并可选运行无生成副作用的预检。确认用户已授权费用后，正式提交**新任务**，使用该新任务独有且稳定的 `request_key`；后端自动提交、查询和下载。正式提交可能产生费用，预检通过或任务 `accepted` 不代表上游已经接收或生成成功。

`local` 模式已接收的旧任务不会因切换到 `provider` 自动获得供应商执行授权；启动时仍处于自动执行状态、未结束且未在本地取消的未授权任务会转为待处理，标记 `PROVIDER_EXECUTION_NOT_AUTHORIZED`。重复原 `request_key` 只会找回原任务，不会补授权。先查询并核对旧任务；对于结果不明的远端提交，不要更换请求标识盲目重新生成。具体边界见[配置说明](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/764fce526d7dce2525ee33160ca30d3b0561ab07/docs/configuration.md#发行入口执行保护)。

任务库与默认输出位于 `%LOCALAPPDATA%\ZhenzhenSeedanceVideo`，独立于安装目录；显式输出目录按任务接收时固定。删除／切换安装目录不会自动删除状态或产物。若自行把输出指定到安装目录内，则不享有此物理分离保证，删除前必须另行保存。

### 日常启动

沿用 A 中的 $ProjectDir。日常启动复用已安装环境，不同步依赖。

```powershell
uv --directory $ProjectDir run --no-sync zhenzhen-seedance-video stdio
```

等待协议输入时无普通输出是正常行为，不要向 stdout 写日志。仅版本命令成功不代表业务闭环。客户端先发现 Tools，然后调用 get_service_status 和 get_capabilities；execution_mode=local／generation_execution=not_implemented表示当前未启用；provider模式下为adapter_installed。provider=unverified表示没有通过启动健康探测验证上游。Resources、Prompts 当前为空。

### 本地可用性检查

本版本协议检查使用独立 local 配置和状态，不要求切换用户的 provider 配置。v0.1.0.dev2 检查行为见该标签的手册；v0.1.0.dev0 不包含此模块。

v0.1.0.dev2 的受控发布准备在 Windows CI 中分别安装源码包与 wheel，并运行版本及 local 协议检查；依赖通过锁文件获取，不代表空缓存离线安装通过。v0.1.0.dev4 的 Codex Desktop 验收覆盖新增只读操作，范围见下方验收记录。

```powershell
uv --directory $ProjectDir run --no-sync python -m zhenzhen_seedance_video.protocol_probe
if ($LASTEXITCODE -ne 0) { throw '本地协议检查失败，请查看脱敏错误。' }
```

预期退出码 0，输出协商协议版本、工具数、`resources=0 templates=0 prompts=0 local=ok`；检查使用独立临时配置和状态、占位密钥、120 秒异步超时及只读查询，不提交任务、不调用供应商。超时后的进程收尾可能额外耗时；失败时仅报告错误类别和隔离目录路径，隔离目录可能保留。成功信息仅在清理成功后输出。此脚本仅覆盖 SDK stdio，不代表实际 Host 或供应商验收。Host 可另外调用以下只读工具：

1. 发现 `get_service_status` 与 `get_capabilities`；缺失即连接或发现失败。
2. 调用 `get_service_status({})`，检查 `execution_mode` 和 `storage_fault`。provider 模式下正常调度为 `adapter_installed`；`provider=unverified` 不表示上游已验证。
3. 调用 `get_capabilities({})`，预期列出 `seedance-video` 26 个模型与独立 `zhenzhen-upscaler`；返回错误或超时均不视为通过。

Host 只读检查自身不提交生成任务，但连接会启动或接入本地后端并访问同用户状态库；provider 模式启动可能恢复此前已授权的任务并访问供应商。要保证隔离检查不触发这些行为，请使用专用隔离 Windows 用户或环境及显式 local 配置。Host 的调用超时和错误按实际客户端显示，不把版本命令当作协议验证。Sandbox 的 SDK stdio 验证及实际 Host 验证范围见[验收记录](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/764fce526d7dce2525ee33160ca30d3b0561ab07/docs/verification-add-local-video-generation-service.md)。

### 本地客户端配置

Host 配置只使用实际应用目录，不能直接填 $McpHome 或维护目录。编辑前私有备份，合并目标服务项，保留其他服务和认证；保存、启用并按 Host 要求重启，再执行上面的检查。当前证据覆盖 Codex Desktop、Claude Desktop 和 DSH Desktop 的工具发现／共享查询；Codex 与 DSH 有跨 Host 主视频交付证据，但不代表所有版本或所有 Host 已验证。Host 配置无需包含 API Key。

Codex Desktop 的 TOML 服务表：

```toml
[mcp_servers.zhenzhen-seedancevideo-mcp]
command = "uv"
args = ["--directory", "D:\\MCP\\zhenzhen-seedancevideo-mcp", "run", "--no-sync", "zhenzhen-seedance-video", "stdio"]
```

Claude Desktop（Claude-3p）的 JSON 服务项；仅合并 `mcpServers` 下的目标项：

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

DeepSeek Harness 的 `cordis.patch.yml` 中合并以下独立 `insert`，先检查现有条目，避免相同 serverName 重复。旧配置可能使用 `seedance-video` 或 `zhenzhen-seedance-video`；核对归属后手动迁移到统一名称，避免同一 Host 重复注册。不会自动修改 Host 配置。新名称在实际 Host 的表现尚未验证。

```yaml
- insert:
    - id: zhenzhen-seedancevideo-mcp
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: zhenzhen-seedancevideo-mcp
        transport: stdio
        command: uv
        args:
          - '--directory'
          - 'D:\MCP\zhenzhen-seedancevideo-mcp'
          - 'run'
          - '--no-sync'
          - 'zhenzhen-seedance-video'
          - 'stdio'
        env:
          NO_PROXY: 'localhost,127.0.0.1,::1'
          no_proxy: 'localhost,127.0.0.1,::1'
```

这两个变量为该 MCP 子进程覆盖代理旁路列表，用于规避部分 DSH 版本注入 `[::1]` 后 Python HTTP 客户端解析失败的问题。合并前先核对原有 `NO_PROXY`／`no_proxy` 和该服务已有 `env`：将仍需直连的域名、内网地址等旁路项加入上述两个值，保留其他环境变量及设置，不要只保留示例中的回环地址；不要加入 `[::1]`。此处不放 API 密钥。本项目的供应商 HTTP 客户端使用独立网络策略，代理及旁路配置见[配置说明](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/764fce526d7dce2525ee33160ca30d3b0561ab07/docs/configuration.md)，不要将这里的 Host 兼容设置当作供应商网络策略。

示例的命令形式及旁路值已在 Windows 隔离 local 环境中通过 DSH 0.2.1-rc.5 MCP 客户端插件及实际 DSH Desktop 检查：Desktop 验收使用临时服务名、隔离安装路径和额外的隔离环境变量，并在入口记录旁路值；子进程通过大小写两种名称均读取到覆盖后的值，状态和能力工具调用成功。保留自定义旁路项仅经隔离插件宿主测试。未复现所述 HTTP 客户端启动错误，不能证明所有版本的问题已修复。配置生效后应重新发现工具并检查本地服务状态。详见[验证记录](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/764fce526d7dce2525ee33160ca30d3b0561ab07/docs/verification-add-local-video-generation-service.md)。

Desktop 使用 desktop profile；文档显示各随附 profile 使用同一 MCP 客户端机制，web 与 multica 可按其各自 profile 合并，但本项目这两个 profile **尚未实测**，不能外推 Desktop 的成功。目标文件为 `[]` 时替换为上述列表；已有条目时追加为同一顶层列表项，已存在相同服务则就地合并；保留注释、其他插件和私有配置。临时补丁与持久 profile 的生效范围以所用版本为准，修改后按客户端要求加载或重启并验证。Claude Code／其他 Host 的具体 schema 和 CLI 注册及 PowerShell、Bash、Zsh 对应组合未单独验收；配置或 Host 版本变更后重新发现工具。

API Key 用于供应商；本地前后端 RPC 使用受当前用户目录权限保护的随机令牌，两者不同。不要手动复制令牌或编辑发现文件。同用户所有 Host 共享任务，不做项目权限隔离。

## 4. 升级

### 完整包路径选择

**v0.1.4 用户暂不升级。** Git 安装和完整包均请保留原版，不要覆盖目录或套用其他版本的命令。

**本版范围**　已有 v0.1.0、v0.1.1 或 v0.1.2 源码安装可走原目录升级。从 Git v0.1.3 迁入 v0.1.5 完整应用包，可在原目录操作。请保留根目录外的维护工具、备份和原清单，供断网回滚使用。已安装完整包的用户请保留原安装，等待对应版本组合验证后再升级。

| 现有安装 | 目标及资格 | 恢复形态 |
|---|---|---|
| Git v0.1.0、v0.1.1、v0.1.2 | 原目录升至 Git v0.1.5，见下方 Git 表 | 原 Git 标签 |
| Git v0.1.3 | 迁入及原版离线回滚待验证 | Git v0.1.3 原提交 |
| 已安装完整包 | 正式包间升级待验证，仅做过合成演练 | 原包版本与原提交（待验证） |
| 其他或不明来源 | 不支持，停止 | 保留原实例 |

**仅 Git v0.1.3 迁入。** 先按[下载](#1-下载)和[准备工具](#完整包准备工具)操作，确认 $RootDir 指向原目录，保留原 Git、Python 和依赖环境。在同一窗口执行只读诊断。

```powershell
& $ToolExe -I -B -m seedance_maintenance.cli package-doctor @TargetArgs
if ($LASTEXITCODE -ne 0) { throw '停止并核对来源' }
```

1. 看到 already-current 就停止。只有发行矩阵允许、action 为 package-upgrade、blockers 为空，且 before 和 restore 对应原提交与原安装形态时才继续。
2. 记录原入口、目录、提交、工具和 paths。核对配置、任务库、素材、历史输出位置及剩余空间。
3. 等任务结清，退出所有相关 Host 和写入程序。在外部窗口只运行[停机检查](#停机检查)中的查询块，跳过 Git 升级命令。回到这里重跑上面的诊断，通过后再迁入。

```powershell
& $ToolExe -I -B -m seedance_maintenance.cli package-upgrade @TargetArgs --hosts-stopped
if ($LASTEXITCODE -ne 0) { throw '保留现场与备份 ID' }
```

确认 UPGRADE_OK、目标提交及 backup，保存备份 ID。执行[完整包自检](#完整包自检)，核对原数据和产物后，按 handoff 经授权调整 Host 入口并重启。原版恢复见[维护](#5-维护)。

### Git 原目录升级

**使用独立的 PowerShell 7 窗口**，不要在待退出的 Host 内运行。以下步骤在应用目录外、同一窗口内按顺序执行，报错即停。使用 Schema 5 维护入口。

从 v0.1.0、v0.1.1、v0.1.2 可直接升级，离线回滚到各自原版。无需 GitHub 账号、gh 或令牌。成员端不查询 GitHub REST 或 GraphQL，固定附件、官方 Git 标签及必要依赖仍需联网。

#### 先查版本，选择一条路径

只改第一行的安装父目录。原文件夹名称不同时，将 $RootDir 设为原安装的绝对路径。确认维护目录在应用目录外。默认使用 `D:\MCP\.maintenance\zhenzhen-seedancevideo-mcp\v0.1.5`。

```powershell
$McpHome = 'D:\MCP'
$ErrorActionPreference = 'Stop'
if ($McpHome -notmatch '^[A-Za-z]:\\') { throw '请使用本地磁盘绝对路径' }
$ProjectName = 'zhenzhen-seedancevideo-mcp'
$PackageTag = 'v0.1.5'
$RootDir = Join-Path $McpHome $ProjectName
$ProjectDir = $RootDir
$KitDir = Join-Path $McpHome ".maintenance\$ProjectName\$PackageTag"
if (!(Test-Path -LiteralPath (Join-Path $ProjectDir '.git'))) { throw '请核对原 Git 目录' }
git -C $ProjectDir rev-parse HEAD
if ($LASTEXITCODE) { throw '原提交不明' }
git -C $ProjectDir describe --tags --exact-match HEAD
if ($LASTEXITCODE) { throw '请先核对原版标签和提交' }
$null = [IO.Directory]::CreateDirectory($KitDir)
"原安装：$ProjectDir"
"维护目录：$KitDir"
```

| 原安装 | 选择 | 本次回滚目标 |
| --- | --- | --- |
| v0.1.0 | 直接升级至 v0.1.5，跳过 v0.1.1 | v0.1.0 |
| v0.1.1 | 直接升级至 v0.1.5 | v0.1.1 |
| v0.1.2 | 直接升级至 v0.1.5 | v0.1.2 |
| 已是 v0.1.5 | 到此结束 | 不适用 |
| 开发版、非 Git 或身份不明 | 停止，见历史说明或人工核对 | 不覆盖安装 |

标签检出的 detached HEAD 正常。找不到标签时，先核对[验收记录](#验收记录)中的完整提交。若是 v0.1.3，请改走[完整包迁入](#完整包路径选择)。

确认支持直升后继续。诊断通过前不要切换，成功后不运行回滚。

#### 共用参数准备

**仅供 Git 渠道，在 PowerShell 7 中执行。** 需要 Git、uv、Python 3.12.14 和 GitHub／包源网络，不需要 GitHub CLI、账号或令牌。缺少 Python 可执行 `uv python install 3.12.14 --no-bin --no-registry` 或看[备用环境](#备用环境)。

**只需 notice.json，无需 application_bootstrap.ps1。** 该文件不在 GitHub Release 的五个附件中。若只收到手册，请向发给你手册的维护者索取“v0.1.5 发布核验块原件 notice.json”。把收到的文件原样放进上一步输出的维护目录，文件名必须是 `notice.json`。默认文件路径为 `D:\MCP\.maintenance\zhenzhen-seedancevideo-mcp\v0.1.5\notice.json`。不要复制 JSON 正文、重新保存或用 qualification.json 替代。

向维护者另行确认核验块 SHA-256，保留原件和独立记录至恢复期结束。执行后应显示目标标签和完整提交。报错即停止，不从下载件补值。

```powershell
$ErrorActionPreference = 'Stop'
$ExpectedCommit = $BootstrapHash = $ProofSize = $ProofHash = $BundleSize = $Digest = $Bundle = $null
$BootstrapSize = 18930
$Python = uv --no-config python find --system --offline --no-python-downloads 3.12.14
if ($LASTEXITCODE -or !$Python) { throw '需要本地 Python 3.12.14' }
$Notice = Join-Path $KitDir 'notice.json'
$TrustedHash = '3022cb71c14b271fc7e78316952dd38d80488f1479658feb129b68353b975753'
if (!(Test-Path -LiteralPath $Notice -PathType Leaf)) { throw "请向维护者索取 v0.1.5 notice.json 原件并放到 $Notice" }
if (![IO.Path]::IsPathFullyQualified($Notice) -or $TrustedHash -cnotmatch '^[0-9a-f]{64}$') { throw '输入无效' }
$Check = @'
import hashlib, json, pathlib, re, sys
def need(ok):
    if not ok: raise SystemExit("Invalid release material")
def unique(items):
    need(len(items) == len(dict(items)))
    return dict(items)
def hexd(s, n=64):
    return type(s) is str and re.fullmatch("[a-f0-9]{%d}" % n, s) and s != "0"*n
def positive(x):
    return type(x) is int and 0 < x < 2**63
raw = pathlib.Path(sys.argv[1]).read_bytes()
need(hashlib.sha256(raw).hexdigest() == sys.argv[2])
p = json.loads(raw.decode("utf8"), object_pairs_hook=unique)
need(set(p) == set("publisher repository tag sha run_id attempt workflow_sha release_id jobs approvals bootstrap bootstrap_sha256 assets status scope".split()))
repo = "tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp"
need(p["publisher"] == repo.split("/")[0] and p["repository"] == repo)
need(p["tag"] == "v0.1.5" and p["status"] == "published")
need(all(positive(p[k]) for k in ("run_id","attempt","release_id")))
need(hexd(p["sha"],40) and hexd(p["workflow_sha"],40) and hexd(p["bootstrap_sha256"]))
need(p["bootstrap"] == f"https://raw.githubusercontent.com/{repo}/{p['sha']}/maintenance/src/seedance_maintenance/bootstrap.py")
need(p["approvals"] == ["release-draft","release-publish"])
need(p["jobs"] == dict.fromkeys("qualify regression candidate release-quality draft publish".split(),"success"))
need(p["scope"] == dict(regression="full", installs=["sdist","wheel"], sources=["v0.1.0","v0.1.1","v0.1.2"], uv=["0.12.9","0.12.8"], rollback="offline", github_api="zero"))
assets = p["assets"]
bundle = "seedance-maintenance-0.1.5-win_amd64.zip"
need(set(assets) == {bundle, "qualification.json", "SHA256SUMS.txt", "zhenzhen_seedancevideo_mcp-0.1.5.tar.gz", "zhenzhen_seedancevideo_mcp-0.1.5-py3-none-any.whl"})
for pin in assets.values():
    need(set(pin) == {"size","sha256"} and positive(pin["size"]) and hexd(pin["sha256"]))
print(p["sha"], p["bootstrap_sha256"], sep=chr(10))
for name in ("qualification.json",bundle):
    print(assets[name]["size"], assets[name]["sha256"], sep=chr(10))
'@
$Values = @($Check | & $Python -I -B - $Notice $TrustedHash)
if ($LASTEXITCODE -or $Values.Count -ne 6) { throw '核验块不符，停止' }
$ExpectedCommit,$BootstrapHash,$ProofSize,$ProofHash,$BundleSize,$Digest = $Values
"v0.1.5 $ExpectedCommit"
```

Git 新装在此返回[Git 首次安装](#git-首次安装)。原目录升级继续向下执行。

#### 1. 确认路径和工具

状态与输出目录必须和实际配置一致，特别是自定义路径。工具目录独立于应用和业务数据。缺少工具、启动失败或版本不兼容时跳到下方备用环境。

```powershell
$StateDir = "$env:LOCALAPPDATA\ZhenzhenSeedanceVideo\state"
$OutputDir = "$env:LOCALAPPDATA\ZhenzhenSeedanceVideo\outputs"
$Base = Join-Path $KitDir 'git'
$Uv = (Get-Command uv.exe -CommandType Application).Source
$Uvx = (Get-Command uvx.exe -CommandType Application).Source
$Python = & $Uv --no-config python find --system --offline --no-python-downloads 3.12.14
if ($LASTEXITCODE -or !$Python) { throw '请使用备用环境' }
```

#### 2. 获取并核验

**首次获取和资格核验**　先确定本地位置。在线升级每次均执行后面的核验，缓存也要核实。离线恢复仅执行这个位置块。

```powershell
if (!$ExpectedCommit -or !$Digest) { throw '请先核验本地材料' }
$Entry = Join-Path $Base 'bootstrap.py'
$Bundle = "$Base\v0.1.5\$Digest\seedance-maintenance-0.1.5-win_amd64.zip"
```

**在线核验**　保留整个独立工具目录。拒绝非预期重定向、长度或摘要不符。引导核对同批资格、清单及维护包，退出码须为零。

```powershell
New-Item -ItemType Directory -Path $Base -Force | Out-Null
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
icacls $Base /inheritance:r /grant:r "*$($sid):(OI)(CI)F"
if ($LASTEXITCODE) { throw '无法限制目录权限' }
$Url = "https://raw.githubusercontent.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/$ExpectedCommit/maintenance/src/seedance_maintenance/bootstrap.py"
$Client = [System.Net.Http.HttpClient]::new([System.Net.Http.HttpClientHandler]@{AllowAutoRedirect=$false;UseCookies=$false;UseDefaultCredentials=$false})
try {
    $Client.Timeout = [TimeSpan]::FromSeconds(35)
    $Client.MaxResponseContentBufferSize = $BootstrapSize
    $Bytes = $Client.GetByteArrayAsync($Url).GetAwaiter().GetResult()
    if ($Bytes.Length -ne $BootstrapSize -or [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($Bytes)) -ne $BootstrapHash) { throw '引导文件不匹配' }
    [IO.File]::WriteAllBytes($Entry,$Bytes)
} finally { $Client.Dispose() }
if ((Get-FileHash $Entry).Hash -ne $BootstrapHash) { throw '引导文件已变化' }
& $Python -I -B $Entry v0.1.5 $ExpectedCommit $ProofSize $ProofHash $BundleSize $Digest $Base --notice $Notice --trusted-sha256 $TrustedHash
if ($LASTEXITCODE) { throw '发布核验失败，停止' }
```

#### 3. 准备本地入口并诊断

**本地启动准备**　每次调用前使用已验证的 ZIP 在新目录准备依赖，断网回滚也可运行。无需为维护工具注册 Host。

```powershell
$PrepareGit = {
if ((Get-Item $Bundle).Length -ne $BundleSize -or (Get-FileHash $Bundle).Hash -ne $Digest) { throw '维护包不匹配' }
$Work = Join-Path $Base ([guid]::NewGuid().ToString('N'))
Expand-Archive -LiteralPath $Bundle -DestinationPath $Work
$env:UV_CACHE_DIR = "$Work\cache"
$Launch = @('--no-config','--offline','--no-python-downloads','--python',$Python,'--no-index','--find-links',"$Work\wheels",'--from',"$Work\wheels\zhenzhen_seedance_maintenance-0.1.5-py3-none-any.whl")
$Common = @('--project-dir',$ProjectDir,'--uvx',$Uvx,'--target-uv',$Uv,'--restore-uv',$Uv)
$Flags = @('--state-dir',$StateDir,'--output-dir',$OutputDir,'--bundle',$Bundle,'--bundle-sha256',$Digest)
}
. $PrepareGit
```

**只读诊断**　核对原版、完整提交和恢复目标。三个工具用途均应为 pass，supported_source 应为 true。锁定同步、发布资格与停机条件在升级时实查。

```powershell
& $Uvx @Launch seedance-maintenance doctor @Common --tag v0.1.5 --expected-commit $ExpectedCommit
if ($LASTEXITCODE) { throw '检查来源和工具能力' }
```

#### 4. 停机并升级

先处理未结束的任务、下载和清理，暂停其他写入及自动拉起。完整退出所有接入此服务的客户端，包括运行当前 Agent 的 Host。保留外部 PowerShell 窗口，等待后端自行退出。确认工作树干净、数据目录正确、备份空间充足。

##### 停机检查

先运行以下检查。若列出 PID，等待后重查，持续存在时联系维护者，不要强杀。此检查只识别可见的服务进程，不能替代维护工具的实例检查。

```powershell
$SeedanceProcesses = $null
$SeedanceProcesses = @(Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object {
    $_.Name -match '^(pythonw?|zhenzhen-seedance-video)\.exe$' -and
    ($_.Name -eq 'zhenzhen-seedance-video.exe' -or
     $_.CommandLine -match '(?:^|\s)-m\s+"?zhenzhen_seedance_video"?(?:\s|$)')
})
if ($SeedanceProcesses.Count) {
    $SeedanceProcesses | Select-Object ProcessId, Name
    throw '仍有前端或共享后端，请等待退出后重查'
}
'未发现可见的服务进程'
```

##### 执行 Git 升级

确认已停机再执行下段。它会重新准备入口，维护工具会检查实例、创建一致性备份并预演离线恢复。保存备份 ID 和清单路径。

```powershell
if ($null -eq $SeedanceProcesses -or $SeedanceProcesses.Count) { throw '请先完成停机检查' }
. $PrepareGit
& $Uvx @Launch seedance-maintenance upgrade @Common @Flags --tag v0.1.5 --expected-commit $ExpectedCommit --proof-size $ProofSize --proof-sha256 $ProofHash --notice $Notice --trusted-sha256 $TrustedHash --hosts-stopped
if ($LASTEXITCODE) { throw '保持停机，核对失败阶段和备份 ID' }
```

#### 5. 验证升级结果

退出码为 0 且只出现一次 UPGRADE_OK，后接 v0.1.5、目标完整 SHA 和本次备份 ID。保持 Host 关闭，运行隔离自检。

```powershell
& "$ProjectDir\.venv\Scripts\python.exe" -I -B -m zhenzhen_seedance_video.protocol_probe
if ($LASTEXITCODE) { throw '协议自检失败，请保持停机并保留备份' }
```

看到 local=ok 再重启 Host，确认版本、工具发现及原任务查询。到此结束。

#### 备用环境

**可选隔离方案**　CI 固定 uv 0.12.9。成员端 uv 与 uvx 候选验证范围为 0.12.8 至 0.12.9，需通过能力检测。第 1 步已填写路径后，仅首次执行以下命令。使用私有 Python 3.12.14，不修改全局工具链和执行策略。若在共用参数准备时缺工具，先执行第 1 步的前三行路径设置。使用私有 Python 时跳过共用参数中查找 Python 及判断退出码的两行，保留其余核验。保留下方的 Uv、Uvx 和 Python，继续第 2 步并重新诊断。

```powershell
$Bin = New-Item -ItemType Directory -Path "$Base\portable"
Invoke-WebRequest 'https://files.pythonhosted.org/packages/d6/f2/3564ae1d1d37b66dc64e6be52f5e5fe00cfce235b6f60d0b708c6caf7588/uv-0.12.8-py3-none-win_amd64.whl' -OutFile "$Bin\uv.zip" -MaximumRedirection 0
if ((Get-FileHash "$Bin\uv.zip").Hash -ne '53984d68cddd227e6433b70b510d4b47fe82e658f22f4a6ca416b4e373406393') { throw 'uv 摘要不匹配' }
Expand-Archive -LiteralPath "$Bin\uv.zip" -DestinationPath "$Bin\verified"
$Uv = "$Bin\verified\uv-0.12.8.data\scripts\uv.exe"
$Uvx = "$Bin\verified\uv-0.12.8.data\scripts\uvx.exe"
& $Uv --no-config python install 3.12.14 --install-dir "$Bin\runtime" --no-bin --no-registry
if ($LASTEXITCODE) { throw '获取私有 Python 失败' }
$Python = "$Bin\runtime\cpython-3.12.14-windows-x86_64-none\python.exe"
```

**重新打开窗口**　若用备用环境，复用第 1 步的路径和下列变量，无须再次下载。

```powershell
$Bin = "$Base\portable"
$Uv = "$Bin\verified\uv-0.12.8.data\scripts\uv.exe"
$Uvx = "$Bin\verified\uv-0.12.8.data\scripts\uvx.exe"
$Python = "$Bin\runtime\cpython-3.12.14-windows-x86_64-none\python.exe"
```

## 5. 维护

### 完整包中断与离线回滚

即使目标 ZIP 丢失或目标程序损坏，也无需重组或联网。保留安装外工具、原目录、备份和清单。切换前校验失败保留原安装，先核实原因。切换后中断保持停机，使用原操作的独立工具、原安装绝对路径与备份 ID。重新打开窗口时只需重跑 [A 设置目录](#a-设置目录)，核对 $RootDir 和 $ToolExe。若旧工具保存在其他位置，先将 A 的 $KitDir 那一行改为当时的维护目录再执行，沿用原版工具，不要重新组装。核对原实例、清单、原形态及完整提交，路径或数据变化、权限不明、备份受损均须保留双方求助，禁止覆盖新增任务或产物。

```powershell
$BackupId = Read-Host '本次操作返回的备份 ID'
if ($BackupId -cnotmatch '^[0-9a-f]{32}$') { throw '核对备份 ID' }
$Manifest = Join-Path $env:LOCALAPPDATA "ZhenzhenMaintenance\$BackupId\manifest.json"
if (-not (Test-Path -LiteralPath $Manifest -PathType Leaf)) { throw '缺少原清单' }
```

仅继续未完成的升级时执行下段。恢复中断时继续使用回滚命令。

```powershell
& $ToolExe -I -B -m seedance_maintenance.cli package-resume --project-dir $RootDir --manifest $Manifest --hosts-stopped
if ($LASTEXITCODE -ne 0) { throw '续办失败' }
```

仅明确决定恢复原版且已停写时执行下段。正常升级不执行回滚。

```powershell
& $ToolExe -I -B -m seedance_maintenance.cli package-rollback --project-dir $RootDir --manifest $Manifest --hosts-stopped
if ($LASTEXITCODE -ne 0) { throw '恢复失败，保留原清单' }
```

确认 ROLLBACK_OK、原提交和备份 ID。Git 来源恢复原工作区与原解释器环境，包来源恢复原私有程序。按原版手册复验版本、协议、数据与产物，撤回入口改动后再启用 Host。恢复期结束且确认不再需要回滚后再清理专属副本。历史 Git 清单继续用相应版本的 Git 维护工具。

### Git 维护

升级失败保持停机。只有本实例的原清单和工具均能核实时才恢复。确认没有新任务或产物，回滚成功以一次 ROLLBACK_OK 和原提交为准，否则保留现场交维护者。

#### 升级失败与排查

**v0.1.4 出现 `step=4 reason=ValueError` 怎么办？** 先按升级步骤核对停机、输出路径、权限及备份空间。旧工具也可能把失联、已放弃或视频已下载但交付集合未确认的任务判为未完成。请保留原库和备份，向维护者提供脱敏的步骤、退出码和备份 ID。不要删库、改表或重提旧任务。

**v0.1.5 维护工具**　诊断中的 `history` 会列出历史占槽数、未决操作数及受影响任务数，三者可能重叠。仅有历史提醒时可继续升级。新版首次启动会暂停未决历史任务并释放本地槽位，原任务仍可查，远端仍可能运行或计费。请用新请求处理新业务。`PENDING_ADMISSION` 表示本地接收尚未结束，先让原服务完成接收再停机。进程占用或锁失败时正常退出相关程序，数据库异常、路径不符或备份空间不足时先解决提示的问题，再重新诊断。

**代理范围**　v0.1.4 仅配置 Git 代理仍可能超时。v0.1.5 工具的 Git 标签查询（`GIT_TAG_QUERY_FAILED`）和拉取（`GIT_FETCH_FAILED`）优先使用会话 `HTTPS_PROXY`、`ALL_PROXY`，缺省时读取官方地址适用的 Git `http.proxy`。发行证明下载（`RELEASE_DOWNLOAD_FAILED`）独立使用会话中的无凭据 HTTP 隧道代理。两者均保留 `NO_PROXY` 旁路。遇到不支持的代理请联系维护者，不要分享带密码的地址。

遇到 NETWORK_FAILURE 或限流，核实固定引导文件、附件及依赖源访问策略。公开下载需要网络，成员无需调用 GitHub API。不要绕过代理或证书策略。

- 仅在确认原提交、环境和数据完整且未切换时重试升级。证据冲突请联系维护者。无需登录或更新全局 uv。
- 切换中断、退出码非零、成功标志缺失或身份不符时保持停机。按本次清单核实能否恢复。身份不明、权限变化、新任务或新增产物均须保留现场人工处理。

#### 仅在需要恢复原版时回滚

离线恢复只使用事先留存的材料。新窗口先执行 [A 设置目录](#a-设置目录)和升级第 1 步。旧布局请将 $Base 设为原 Git 工具目录、$Notice 设为原核验块路径（在共用参数中替换对应行），不要移动旧备份。若用备用环境，按“重新打开窗口”恢复。用保存的原件和独立摘要执行[共用参数准备](#共用参数准备)（私有 Python 用户保留原 `$Python`，跳过查找及其退出码判断），执行第 2 步的本地位置块和第 3 步的本地启动准备。不运行在线核验、升级或下载。确认所有写入者已退出，核实本实例、备份 ID 和原提交。中断后继续同一清单。

```powershell
$Manifest = Read-Host '本次 manifest.json 绝对路径'
& $Uvx @Launch seedance-maintenance rollback @Common @Flags --manifest $Manifest --hosts-stopped
if ($LASTEXITCODE) { throw '停止，保留现场与备份' }
```

如果回滚中断，请保持停机并保留工具、清单和备份。先用 doctor 核对实例、原提交与备份 ID。确认本次清单处于 `restoring`、业务数据未变化且无其他维护进程时，可用同一清单再次显式回滚。原环境完整时工具会继续复验，确认损坏才重建。若返回 `ENVIRONMENT_UNVERIFIED`，请保持停机，保留原环境、清单和备份。排查检查超时、访问权限或工具执行故障后，用同一清单再次显式回滚，不要手动删除虚拟环境。身份不明、引用冲突或出现新数据时停止并人工核对。

退出码为 0 且 ROLLBACK_OK 后的原完整 SHA 与同一备份 ID 一致，复查协议后才重启 Host。回滚不撤销远端任务。

#### 历史版本升级

v0.1.1 旧工具仍需已认证的 gh，见[当时手册](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/641d7df/MANUAL.md)。旧清单须使用对应原工具。开发版另见[历史维护说明](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/764fce526d7dce2525ee33160ca30d3b0561ab07/docs/maintenance-v010.md)。

### 核验依据与恢复材料

下方验收记录列出了正式提交中的引导文件和五个发行附件。引导文件单独从固定提交获取，不计入附件数。

[验收记录](#验收记录)列出正式 Release、提交及附件摘要。维护 ZIP 包含维护 wheel、锁定依赖、许可、矩阵与逐文件清单。恢复期内保留版本工具目录、清单所在目录及清单 materials 指向的同级目录。确认不再需要恢复并检查实例、ID、引用和占用后，仅清理本次工作目录、专用工具和不再需要的备份。关闭专用窗口，不删除共享缓存、任务库、配置或产物。

### 文件清单

维护 ZIP 单独发布，服务源码包和 wheel 均不含维护入口。

### 资源清单

`v0.1.5` 提供 26 个工具，包括 `get_service_status`、`get_capabilities`、`preflight_video_task`、`submit_video`、`upscale_video`、`find_task_by_request_key`、`get_task`、`list_tasks`、`wait_task`、`refresh_task`、`resume_task_tracking`、`retry_unsubmitted_task`、`cancel_task`、`abandon_task`、`repair_task_materials`、`retry_material_cleanup`、`retry_task_download`、`list_artifacts`、`verify_artifact`、`copy_artifact`、`get_prompt_optimization_policy`、`set_prompt_optimization_policy`、`get_diagnostic`、`list_api_protections`、`clear_api_protection` 和 `emergency_clear_api_protections`。Resources、资源模板和 Prompts 当前无业务内容。参数及调用示例见[工具手册](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/764fce526d7dce2525ee33160ca30d3b0561ab07/docs/agent-tools.md)和实际 Host 的工具 schema；历史阶段记录以[最新验证记录](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/764fce526d7dce2525ee33160ca30d3b0561ab07/docs/verification-add-local-video-generation-service.md)为准。

## 6. 使用

先用 `get_service_status({})` 和 `get_capabilities({})` 确认工具可用。预检不产生视频。明确授权费用及提示词优化选择后才提交，保存请求键和任务 ID。提交结果未知时停止重提，先按原键找回，缺证交维护者。

### 从预检到交付

以下是给 Agent 的调用示例。将示例键换成本次唯一值，找回时保持不变。只读检查到预检为止。

1. `preflight_video_task({"request":{"model":"seedance-2.0-mini-t2v","prompt":"一只狐狸在雪地奔跑"}})`。核实参数、音频默认值和优化授权。预检不保证供应商可用，实扣以结算结果为准。
2. **仅经授权才执行** `submit_video({"request_key":"my-stable-request-001","request":{"model":"seedance-2.0-mini-t2v","prompt":"一只狐狸在雪地奔跑"}})`。响应丢失时只用 `find_task_by_request_key({"request_key":"my-stable-request-001"})` 找回。
3. 用 `get_task({"task_id":"实际任务 ID"})` 查看进度，再用 `list_artifacts({"task_id":"实际任务 ID"})` 查找 ready 的主视频。产物集合未知不等于已下载文件不可用。
4. `copy_artifact({"artifact_id":"实际产物 ID","target_path":"D:\\Videos\\result.mp4","overwrite":false})`。确认 copied 为 true 和实际路径。失败保留原件及 ID，请维护者核实，不重新生成。

### 功能说明

先查询服务状态和模型能力，可选预检；正式提交时提供稳定 `request_key` 与模型参数，后端排队、提交、轮询及下载。查询或有界等待观察任务状态；生成成功与本地产物就绪分别报告。按产物复制到显式目标，默认不覆盖。独立超分单独提交，不自动产生额外付费任务；具体流程见[工具手册](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/764fce526d7dce2525ee33160ca30d3b0561ab07/docs/agent-tools.md)。

### 注意事项

同一 Windows 用户下所有 Host 共享任务，不进行项目权限隔离；Host 账号须有安装目录、状态库、输入及输出的必要权限。`.env` 为明文并需限制 ACL。超时、取消、有限重试及结果不明处理应按工具状态操作；`request_key` 仅是本地去重，不能保证上游幂等。产物完整集合仍待核实；Job 生命周期调查已关闭，兼容性限制未修复。

派发保护的操作流程见[保护排障与解除](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/764fce526d7dce2525ee33160ca30d3b0561ab07/docs/agent-tools.md#api-保护排障与解除)。

### 功能与启动排障

按 [工具手册](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/764fce526d7dce2525ee33160ca30d3b0561ab07/docs/agent-tools.md) 查询能力、可选预检、优化授权、提交／找回、等待、恢复与复制。授权询问在提交前；正式提交即授权自动执行。request_key 防止本地重复接收，不代表上游幂等。提交结果不明不能换 key 自动重提。取消工具等待不撤销已接受任务；放弃跟踪可能仍计费且会清理托管输入。

视频以绝对路径和摘要交付，不通过 MCP 返回二进制。相对复制目标须提供 workspace_root，越出工作区需显式绝对路径。默认不覆盖，默认长期保留视频；素材仅清理登记副本。查询与下载预算独立，费用未返回是未知，不是免费。SUCCESS及实扣完整响应已有脱敏证据；其他未明规则见供应商契约台账。

启动报配置冲突时，仅新 Host 被拒绝；统一配置并退出所有 Host 后重启。无法确认旧后端退出、schema 过新或库损坏时停止操作，不强杀生产后端，不删库或标记文件。排障见 [本地运行](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/764fce526d7dce2525ee33160ca30d3b0561ab07/docs/local-rpc.md) 和 [状态维护](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/764fce526d7dce2525ee33160ca30d3b0561ab07/docs/storage-recovery.md)。

### 已提交任务卡在 QUERY_RESPONSE_INVALID

以下用于含嵌套失败回执修复的版本。已发布的 `v0.1.0.dev4` 尚不能解析该回执，升级本身也不会批量重查旧任务。

1. 调用 `list_tasks({"attention_reason":"QUERY_RESPONSE_INVALID"})` 只读筛选，分页时保留筛选条件。记下本地 `task_id`。旧进度可能只是最后一次可信观察。
2. 确认原任务有执行授权、账号绑定一致且有可靠远端 ID，再调用 `refresh_task({"task_id":"本地任务ID"})`。这会查一次原任务并保存结果。不会重新上传或提交。成功可能自动下载，终态释放的槽位可能让其他已授权任务开始执行并计费。
3. `query_succeeded=true` 表示查到了可信结果。若同时为 `remote_state=failed`，查看 `failure_diagnostic` 和 `charge`。图片被拒时请检查图片，换图须明确新建任务。原任务不会自动重试，无需为此解除保护。零金额不证明退款到账。仍在生成的待处理任务需显式恢复跟踪。
4. `query_succeeded=false` 时查看 `query_diagnostic`，用 `get_diagnostic({"diagnostic_id":"返回的诊断ID"})` 反查。按最后观测时间理解进度，核对冲突，勿盲目重提。独立清理失败仍可单独处理。

回滚前停机，保留当前任务库、配置和产物。旧版可能缺少失败详情，不能靠回滚找回已清理的托管素材。勿还原过期库或重放提交。

### FAQ 与验证范围

完整产物集合和部分模型仍待核实。协议探针历史偶发失败原因未定位，Job 生命周期调查已关闭，兼容性限制仍存在。SDK 2.3.0 使用本地 stdio，协议版本以协商结果为准。旧版[Host 验收记录](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/764fce526d7dce2525ee33160ca30d3b0561ab07/docs/verification-add-local-video-generation-service.md)不能推广到本版。

- 为什么安装后不能生成，或看到 `not_implemented`？检查实际安装目录、模式及共享后端。显式 `local` 不派发供应商任务；按[启用供应商生成](#启用供应商生成)设置 `provider` 并重启后，新接收任务才获执行授权；旧 local 任务不会自动获得授权。
- 多个 Host 是否会多开生成额度？同一 Windows 用户共享后端与总额度；已有跨 Host 接续证据，特定 Host 与异常退出兼容性仍须按版本核对。
- 更新 `.env` 是否立即生效？后端统一配置，重启生效；提示词优化授权是可即时修改的独立业务偏好。
- 能否删除任务库修复？不能。未知付费任务仍可能运行，应保留记录并核对。
- 是否经过干净 Windows 验收？Windows Sandbox 中已验证离线冻结安装及 SDK stdio；实际 Host 是在本机另行验收，不将两者合并成全场景通过。
- Git、标签或依赖获取失败？核对仓库地址、权限、网络、包源、代理与 TLS；不要删除锁文件或浮动升级依赖。
- 入口缺失或 stdout 被污染？核对安装目录和 `uv sync --frozen --no-dev`，启动使用 `--no-sync`；stdout 仅用于协议，诊断查看 stderr。
- 超时或结果未知？按原 request_key 找回任务和异常名单，不换 key 盲目重提；回滚前核对 schema 和远端事实。

实际命令与结果见 [实施记录](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/764fce526d7dce2525ee33160ca30d3b0561ab07/docs/implementation-progress.md)。不会由成员启动命令自动安装依赖、修改 Host 或发起收费测试。


## 验收记录

### v0.1.5 正式版

[正式发行](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/releases/tag/v0.1.5) 于 2026-12-24 08:24:58（UTC+8）公开，发行编号 495421254。标签 v0.1.5 指向完整提交 `ac53b902e6850a93aae55798b98c6c6038d4cd1d`。

请从维护者取得 notice.json 原件。包外组装指令为同一提交的 scripts/application_bootstrap.ps1。以下两项不在五件发行附件内。

| 材料 | 字节 | SHA-256 |
| --- | ---: | --- |
| notice.json | 1670 | 3022cb71c14b271fc7e78316952dd38d80488f1479658feb129b68353b975753 |
| 包外组装指令 | 23324 | a499c9012a2afc2e58490132d698ed9c16250d6bd1297471ac1dd79ef2f3bb5e |

**发布前**　第三层 51313530021 通过 454 项。[阶段 A](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/51315600073) 通过 1,840 项测试、源码包及 wheel 安装、两套 uv 下三个来源的六组升级回滚。独立断网演练覆盖 Git v0.1.0–v0.1.2 原版回滚和中断恢复。同批冻结材料的 11 个场景符合预期，Git v0.1.3 迁入场景因控制台中断重测一次，迁入与原版回滚通过，数据保留。包间升级、续办和新增数据保护为合成演练。[阶段 B](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/51472015547) 经草稿和公开两次审批。

**公开后**　五件公开附件与冻结批次一致。使用正式核验块、公开附件和 Python 官方 3.14.11 嵌入式原包重新组装。断网 Windows Sandbox 内首次安装、版本检查和本地协议探针通过，重复安装被拒绝。联网对照在断开前、断网时、恢复后分别为可达、不可达、可达。公开材料的 Git 迁入和回滚尚未复验。正式包间升级及其原版回滚仍待验证。本版未验证实际 Host，未调用真实供应商。

下表前五项为发行附件，最后一项为同提交的引导文件。

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| SHA256SUMS.txt | 329 | 25e1324afddcf68975e8acde42ec0f98eafc09fba7b5175a879fa672536d4844 |
| qualification.json | 3545 | 670ce028b6e89c2d48e905009308e62b03faa2a535e1604830e510bc2c06d5c1 |
| seedance-maintenance-0.1.5-win_amd64.zip | 46577942 | 63755e96b26ce40965606786d840d05688a75f7131ef7b0a802c699ea81aecef |
| zhenzhen_seedancevideo_mcp-0.1.5-py3-none-any.whl | 118437 | 2f94f989608bbb23ddc3bf7f36bc575c01bf00cb401a373899714d4852180daf |
| zhenzhen_seedancevideo_mcp-0.1.5.tar.gz | 533888 | 892b1a3307a1edceb0da3e1627759583f551c7ac70a2c561cde69fb206ff0984 |
| bootstrap.py | 18930 | f5441988cf00b44f8706942c5f439efdd16f6877c857c0f13f005317d0399b71 |

标签内手册保留发布前状态。公开安装升级全路径和本地实施副本隔离两项条件尚未同时通过，继续公开回填。请勿将旧版核验值用于本版。

### v0.1.4 正式版

[正式发行](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/releases/tag/v0.1.4) 于 2026-12-23 12:02:49（UTC+8）公开，发行编号 493981957。标签 v0.1.4 指向完整提交 `e99e8bdb89820a2f87c2881dc0e8235a85090b0a`。

**准备材料时核对以下两项。** 核验块须使用发布者提供的原始字节。包外指令取自上述提交的 scripts 目录。请从独立可信渠道确认摘要，不使用自用包内的值作为信任依据。

| 材料 | 字节 | SHA-256 |
| --- | ---: | --- |
| notice.json | 1670 | e89e067a61868403c16cd386bfb9e68179f351a95e811d224fa259c8d2637839 |
| 包外组装指令 | 23324 | a499c9012a2afc2e58490132d698ed9c16250d6bd1297471ac1dd79ef2f3bb5e |

**发布前**　第三层 51228698069 通过 452 项。第四层阶段 A（51231384822）通过 1,810 项、源码包和 wheel 干净安装，以及两套工具链下三个来源的六组升级回滚。另在断网来宾中分别验证 v0.1.0、v0.1.1、v0.1.2 的原版回滚与中断恢复，数据保留、原版协议通过。冻结批次的 11 个场景符合预期，包括 v0.1.3 源码迁入与原版回滚。包间升级、中断续办和新增数据保护使用合成样本。阶段 B（51241635196）经草稿和公开两次审批，五件公开附件与冻结记录一致。

**公开后**　首次直连下载官方运行时失败，改用工作站已有代理，通过原版指令获取正式发行材料和官方 3.14.11 嵌入式原包，重新组装。两个独立的 Windows Sandbox 分别在断网状态执行生成的复验命令和首次安装。摘要、平台、拒绝重复安装及本地协议探针均符合预期，两次联网对照均为可达、断开、恢复。本版未验证实际 Host，未调用真实供应商。

**公开后迁移复验（2026-12-23）**　Git v0.1.3 迁入 v0.1.4 完整应用包及原版离线回滚均已通过。使用正式核验块、公开附件和官方运行时重新组装后，在断网的 Windows Sandbox 中迁入。随后锁住自用包、移走安装材料并使新旧解释器入口失效，使用保留的维护工具及同一备份清单恢复到原提交 `fe4815c3bebcdc9b28a65788905b97d49b9bada1`。两个版本的本地协议探针均通过。迁入后和回滚后分别核对了合成测试数据，.env、任务库、产物和托管素材的 SHA-256、所有者、组及访问权限均未变。正式包间升级及其原版回滚仍待验证。

下表前五项为发行附件，最后一项为同提交的引导文件。个人组装包不随发行分发。

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| SHA256SUMS.txt | 329 | 3e2433bc9cb6e546203ba02e37dfbd477ee42c9cfaa636a4e2823ebc13f83822 |
| qualification.json | 3544 | 031f0c47f3248efb41a8f6a39a93f60af3d46ec9e4a9a1a8354419fdab474ef9 |
| seedance-maintenance-0.1.4-win_amd64.zip | 46567337 | fde9f2637a41afd60c9e7fbbaaf06080ce593416305ea43540dfb0454254c0da |
| zhenzhen_seedancevideo_mcp-0.1.4-py3-none-any.whl | 117949 | 618daedc1d9ce3dfac264d8e1545f20f29121da43228ff226fe082288ea3c1de |
| zhenzhen_seedancevideo_mcp-0.1.4.tar.gz | 521362 | 74b1a2ad971a72f1408fc12e4f186da261ba05bb52c7798195548518e8b74459 |
| bootstrap.py | 17942 | ff8d1fa6dc7ba12bcb36eb1f521fc69c750b4142dfbe56e6d788c33e59459658 |

**手册状态**　标签内手册保留发布前状态，本版验收以上述记录为准。同版 A 的全部推荐路径与 B 的本地副本隔离尚未同时通过，继续公开回填。以下旧版记录不作为本版核验依据。

### v0.1.3 正式版

[正式发行](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/releases/tag/v0.1.3) 于 2026-12-19 16:22（UTC+8）公开，发行编号 488905513，完整提交为 `fe4815c3bebcdc9b28a65788905b97d49b9bada1`。标签内的手册早于本次回填。

第三层运行 50461004929 通过 419 项。第四层运行 50461657167 的 1,483 项测试、源码包与 wheel 干净安装均通过。用冻结维护包分别在 0.12.9 和 0.12.8 两套工具链上，从 v0.1.0、v0.1.1、v0.1.2 直升和回滚，六组均通过。独立断网实测在 Windows Sandbox 中完成，覆盖三个来源的正常回滚与中断恢复，协议及数据保留检查通过。

发布后核对两次审批、五件附件及引导文件，公开下载的内容与冻结附件和发行提交一致。首次直接下载遇到网络错误，发布者显式使用已有代理后核验通过。成员工具不会自动采用该代理。该轮未重新验证实际 Host、视频供应商或公开下载后的成员端升级。历史 ETW 事件归因未定，应用层记录不代表整机网络审计。

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| SHA256SUMS.txt | 329 | 584b4a319b8dc7ab5ca72e54879998f22514b27207c8c966699cb748cabe620e |
| qualification.json | 3544 | 1e86e8515593b38c453a85ac2d39bb6776f38303653c8f1a21f8a2cfcafa7280 |
| seedance-maintenance-0.1.3-win_amd64.zip | 15641781 | 0d67ce8d482bae7cf637a89e4ee33993f7874767786655851f62e66f535a6b76 |
| zhenzhen_seedancevideo_mcp-0.1.3-py3-none-any.whl | 116657 | 2d8f3aa6b61e7675904eb94d91beea2f590f462619ec780a327600568cf54cf5 |
| zhenzhen_seedancevideo_mcp-0.1.3.tar.gz | 449686 | aa09b116c4cdf2b2943ea16e2cce18ad0ec79c534276bebf8ebc05a837fe5185 |
| bootstrap.py | 14804 | fdcf2c762aeb788bf4d2dd2ec48482175c216f1e5768d4dde7099f61781ace0f |

### v0.1.2 正式版

[正式发行](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/releases/tag/v0.1.2) 于 2026-12-17 21:11（UTC+8）公开。服务和独立维护工具版本均为 0.1.2。发行提交为 `fdcedaf7bcb8658d5b64b8e0d1b1b4cd48ffaeeb`，标签内不含本次回填。

第三层运行 50053064689 通过。第四层运行 50054903757 的 Windows 全量测试 1,191 项全部通过，覆盖率 87.77%。源码包和 wheel 干净安装通过。发布前使用冻结维护包，分别在 0.12.9 和隔离的 0.12.8 工具链上验证从 v0.1.0、v0.1.1 直升和离线回滚，共 4 次往返通过。

公开后，五个附件的实际下载内容均与冻结文件一致，引导文件与发行提交一致。2026-12-18 在 Windows 隔离目录使用 0.12.9 工具链、真实公开附件和匿名核验，分别完成 v0.1.0 → v0.1.2 → v0.1.0 和 v0.1.1 → v0.1.2 → v0.1.1。升级及离线回滚后，测试 .env、任务库、初始化标记、托管素材、凭据绑定和新旧输出目录中的视频摘要均保持一致。

首次验收曾发生网络超时和匿名限流。复验对部分网络请求显式使用了已有代理，两个测试环境各自消耗 60 次匿名额度。不能保证任意网络均能一次完成。未复验实际 Host 或视频供应商。

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| bootstrap.py | 23775 | 1858ee98bfc5fc703351971cc3e08b699a0d3ab5d99132cd67b4a2814c5eff90 |
| qualification.json | 3828 | 38415b602f99eebf5ff37fb1df90ea9b310d6b0166d7faf408990177f95963e1 |
| seedance-maintenance-0.1.2-win_amd64.zip | 15650053 | fe500ae09e5b051feb678881d7825bfa1a484adce3794eb67a443b1ced800e4a |
| SHA256SUMS.txt | 329 | 54b34d980c260dd882f8e02bcce4d9cf6cc1cf8f0c05e77fab8f84bb9afd5dfa |
| zhenzhen_seedancevideo_mcp-0.1.2-py3-none-any.whl | 116657 | 1b1995931d532d47f7d2152baef9334b9a8cb2da978fb465f63f443e67024a03 |
| zhenzhen_seedancevideo_mcp-0.1.2.tar.gz | 425079 | 8048dac36f1d71b5ce6e59c4b8ed73ca58a691460243398f8128036990cbf157 |

### v0.1.1 正式版

[主分支检查](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/49970409190)和[受控发布](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/49971152521)均通过。Windows 全量测试 957 项通过，覆盖率 87%。源码包和 wheel 分别独立安装，协议检查均发现 26 个工具。发布前用冻结维护包在 uv 0.12.9 和隔离的 0.12.8 上验证升级与回滚。

公开后在隔离 Windows 目录用 uv 0.12.9、实际 Git 标签和公开下载的维护包验证 v0.1.0 → v0.1.1 → v0.1.0。测试 .env、任务库、初始化标记、托管素材和历史视频的摘要保持一致。新增产物时工具拒绝覆盖，撤去测试新增文件后可离线恢复损坏的环境，再次回滚同一备份被拒绝。本轮使用 local 模式，未复验实际 Host 或视频供应商。

[正式版 5 个附件](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/releases/tag/v0.1.1)的公开下载结果与发布时冻结的大小和 SHA-256 一致。标签内手册保留发布前状态，以下为发布后核对结果。

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| SHA256SUMS.txt | 329 | dcc3ebf1a0f3132b97e9898d010d2505b46cb34496d6e23497ab132149ae2f59 |
| seedance-maintenance-0.1.1-win_amd64.zip | 15635736 | cefac4e247fd90f369db480a37783f015f3eba30951a11a419c41305452a9c9c |
| zhenzhen_seedancevideo_mcp-0.1.1-py3-none-any.whl | 116655 | 61e77899dc5d5cf86fd71bab07d89f0dc2ae6a756daa8ccdb2f3539c2aaeb3d6 |
| zhenzhen_seedancevideo_mcp-0.1.1.tar.gz | 386890 | ca5bcc19fee741964f66e8e21b8a2faa4589bef1dccfef3e2ff00fd960b78138 |
| qualification.json | 1547 | 4f799f951ed580d43eefb6a2dc4fe68a9d8af3dbed69690bbdd2b059a4e12555 |

### v0.1.0 正式版

v0.1.0 的[主分支检查](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/49767738779)和[受控发布](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/49771533147)均通过。Windows 发布验证独立运行 874 项测试，全部通过。源码包和 wheel 分别完成独立安装与协议检查，均返回 `protocol=2025-11-25 tools=26 resources=0 templates=0 prompts=0 local=ok`。

公开后另从正式标签安装，使用独立维护副本验证升级和回滚。两次切换后，测试 `.env`、任务库、初始化标记和模拟产物的 SHA-256 均保持不变。本轮未接入实际 Host 或真实供应商。

[正式版附件](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/releases/tag/v0.1.0) 的大小和摘要如下。GitHub 自动生成的仓库快照不在此表内。

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| zhenzhen_seedancevideo_mcp-0.1.0.tar.gz | 355093 | 979ea7392820025c596b47edd99730f955150e1ef106ddb7cf40a521bc7c4421 |
| zhenzhen_seedancevideo_mcp-0.1.0-py3-none-any.whl | 116524 | 2180b19d8e462b3da42db66d718375911d73e320395999ebecb9489fd71e089c |
| SHA256SUMS.txt | 222 | 954ef41c98353f39e825f33d76320d419b3418824830274be49f0af6ea021f9f |
| qualification.json | 1262 | 9fff360baf93cbc058e3b7e101ba6250f80ff2abde75cf096c1963178281691a |

以下为历史证据。

Windows Sandbox 安装、三款实际 Host 工具发现和 Codex／DSH 的一次真实跨 Host 主视频交付分别有证据；见[验证记录](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/764fce526d7dce2525ee33160ca30d3b0561ab07/docs/verification-add-local-video-generation-service.md)及[业务验收](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/764fce526d7dce2525ee33160ca30d3b0561ab07/docs/host-delivery-acceptance-plan.md)。同版本安装切换隔离演练不代表跨版本升级／回滚通过；历史[验收模板](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/764fce526d7dce2525ee33160ca30d3b0561ab07/docs/windows-host-acceptance.md)中的旧状态按记录时点阅读。

v0.1.0.dev3 的本地 Windows 全量隔离测试为 637 项通过；功能 PR 的 Windows 检查通过，发布候选复用该检查并重新构建资产，受控发布准备分别验证了源码包和 wheel 的版本与 local 协议检查。该版本的历史验收范围以当时记录为准。

v0.1.0.dev4 开发阶段的 Windows 全仓隔离测试为 657 项通过。Codex Desktop 26.1120.6357.0 在隔离 local 模式验证了工具发现、服务状态、保护查询和应急预览，两条合成保护均保留。常规与应急解除、任务队列保全、并发冲突和重启重放由隔离测试覆盖。[功能 PR 的 Windows 完整 CI](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/46127596131) 通过 657 项测试。[发布候选 CI](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/46128383173) 复用该验证并构建候选包。[受控发布](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/46128509162) 分别安装源码包和 wheel，版本与 local 协议检查通过，均发现 26 个工具。发布验收未调用真实供应商。

启用与旧任务保护的详细步骤见[执行保护](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/764fce526d7dce2525ee33160ca30d3b0561ab07/docs/configuration.md#发行入口执行保护)。实际Host零调用验收必须保持local，不要为检查工具发现切到provider。
