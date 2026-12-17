# 成员安装与维护手册

**[v0.1.1 正式版](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/releases/tag/v0.1.1)** 于 2026-12-17 发布，标签指向 `bcf986a5bccbaec911de29421358c7f9abbe1086`。首次安装和从 v0.1.0 升级均已填入该提交。附件摘要见[验收记录](#验收记录)。

## 1. 环境准备与适用范围

包版本为 `0.1.1`，对应标签 `v0.1.1`。完整产物集合和部分模型仍待核实。协议探针历史偶发失败的根因尚未定位，Job 生命周期限制仍存在。

仅 Windows；需要 Git、PowerShell 7、uv、可获得的 Python 3.12.14 和 GitHub/包源访问权限。锁定 MCP SDK 2.3.0；传输为本地 stdio，协议版本由客户端与 SDK 协商，具体版本以检查输出为准。uv 安装时按锁文件取得依赖；代理／包源问题应在安装阶段处理。MCP 的网络代理配置不会自动配置 uv。Codex Desktop、Claude Desktop和DeepSeek Harness Desktop已有工具发现/共享查询证据，Codex与DSH已有跨Host主视频交付证据；具体版本和范围见[验证记录](docs/verification-add-local-video-generation-service.md)，不代表任意Host兼容保证。

本版本默认 provider，填写密钥后正式提交的新任务可自动上传、生成、查询和下载，可能产生费用；显式 local 不执行供应商及下载网络请求。旧版本的实际 Host 验收范围不能推广至本次变更；完整产物集合仍待核实。Job 生命周期调查已关闭，兼容性限制未修复。请勿用“任务 accepted”判断已向供应商提交。

**想要生成视频？** 本版本新安装默认 `provider`；填写密钥后，正式提交新任务可能产生费用。旧安装显式配置的 `local` 不会因升级自动改变，详见[启用供应商生成](#启用供应商生成)。

## 2. 项目初始化与固定版本安装

使用 Git 固定发布标签安装；目标目录必须不存在，已有 Git 安装目录按升级步骤处理。

```powershell
$ErrorActionPreference = 'Stop'
$ProjectDir = 'D:\MCP\zhenzhen-seedancevideo-mcp'
$ExpectedCommit = 'bcf986a5bccbaec911de29421358c7f9abbe1086'
if ($ExpectedCommit -notmatch '^[0-9a-fA-F]{40}$') { throw '需要完整的 40 位提交 SHA。' }
if (Test-Path -LiteralPath $ProjectDir) { throw '目标已存在，请按升级步骤处理。' }
New-Item -ItemType Directory -Path 'D:\MCP' -Force | Out-Null
git clone --branch v0.1.1 --single-branch https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp.git $ProjectDir
if ($LASTEXITCODE -ne 0) { throw 'clone 失败，请检查仓库权限和网络。' }
$ActualCommit = (git -C $ProjectDir rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $ActualCommit -ne $ExpectedCommit) { throw '标签提交不匹配。' }
uv --directory $ProjectDir sync --frozen --no-dev
if ($LASTEXITCODE -ne 0) { throw '锁定安装失败。' }
uv --directory $ProjectDir run --no-sync zhenzhen-seedance-video --version
if ($LASTEXITCODE -ne 0) { throw '入口检查失败。' }
if (-not (Test-Path -LiteralPath (Join-Path $ProjectDir '.env'))) {
    Copy-Item -LiteralPath (Join-Path $ProjectDir '.env.example') -Destination (Join-Path $ProjectDir '.env') -ErrorAction Stop
}
```

版本预期输出 `0.1.1`；标签 checkout 为 detached HEAD 是正常的。安装后用本地编辑器填写安装目录 `.env`。文件是明文，应限制 NTFS ACL，仅授权实际运行账户和必要管理账户读取。安装不依赖维护者 `.venv`、测试文件或用户 HOME 中的 `.env`。

### 配置与初始化

用编辑器填写实际安装目录 `.env` 的 `ZHENZHEN_SEEDANCE_API_KEY`，不填通用 API_KEY。示例密钥为空，未填写会明确失败；如要使用环境变量，删除该字段再配置进程／Windows 当前用户环境变量。文件优先，仅缺失字段回退；空、重复或非法值不回退。不要把密钥写进 Host JSON、命令行、截图或版本库。代理、CA、输出目录等见 [配置说明](docs/configuration.md)。

在 PowerShell 中运行以下命令；如安装在其他目录，先将 `$ProjectDir` 改为实际安装路径。命令保留已有 `.env`，缺失时从空密钥模板创建，然后用 Notepad 打开：

```powershell
$ErrorActionPreference = 'Stop'
$ProjectDir = 'D:\MCP\zhenzhen-seedancevideo-mcp'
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

1. 在实际安装目录 `.env` 填写 `ZHENZHEN_SEEDANCE_API_KEY`；本版本模板默认 `provider`，v0.1.0.dev2 模板默认 `local`。第 3 节的本地检查可选；隔离探针不要求更改用户配置，不调用供应商。其他版本按其标签中的手册操作。
2. 若有效模式为 `local`，需要生成时将安装目录 `.env` 中的模式行改为 `ZHENZHEN_SEEDANCE_EXECUTION_MODE=provider`；该行缺失但旧版本仍默认为 local 时，添加该行。保存为 UTF-8，不要重复添加同名字段。有效模式只有 `local` 和 `provider`。使用进程／用户环境变量时须先删除或注释 `.env` 中对应字段，因为文件优先且空值不回退。
3. 正常退出同一 Windows 用户下连接此服务的**所有 Host**，等待并确认共享后端退出，然后重新启动 Host。不能确认旧后端退出时先停止排查；不要强杀后端或删除任务库。不同 Host 显式配置冲突时，新接入方会被拒绝。
4. 在 Host 中调用 `get_service_status({})`。期望 `execution_mode=provider`、`generation_execution=adapter_installed`；在 Host 已连接且后端正常调度时 `dispatch_allowed=true`。若仍显示 `local` 或 `not_implemented`，检查正在使用的安装目录 `.env`、配置优先级和旧后端是否退出；若显示配置冲突，统一各 Host 设置后重新启动。`provider=unverified` 表示未通过启动健康探测验证上游，并不证明供应商连接成功。
5. 检查模型能力并可选运行无生成副作用的预检。确认用户已授权费用后，正式提交**新任务**，使用该新任务独有且稳定的 `request_key`；后端自动提交、查询和下载。正式提交可能产生费用，预检通过或任务 `accepted` 不代表上游已经接收或生成成功。

`local` 模式已接收的旧任务不会因切换到 `provider` 自动获得供应商执行授权；启动时仍处于自动执行状态、未结束且未在本地取消的未授权任务会转为待处理，标记 `PROVIDER_EXECUTION_NOT_AUTHORIZED`。重复原 `request_key` 只会找回原任务，不会补授权。先查询并核对旧任务；对于结果不明的远端提交，不要更换请求标识盲目重新生成。具体边界见[配置说明](docs/configuration.md#发行入口执行保护)。

任务库与默认输出位于 `%LOCALAPPDATA%\ZhenzhenSeedanceVideo`，独立于安装目录；显式输出目录按任务接收时固定。删除／切换安装目录不会自动删除状态或产物。若自行把输出指定到安装目录内，则不享有此物理分离保证，删除前必须另行保存。

### 日常启动

日常启动复用已安装环境，不同步依赖：

```powershell
uv --directory 'D:\MCP\zhenzhen-seedancevideo-mcp' run --no-sync zhenzhen-seedance-video stdio
```

等待协议输入时无普通输出是正常行为，不要向 stdout 写日志。仅版本命令成功不代表业务闭环。客户端先发现 Tools，然后调用 get_service_status 和 get_capabilities；execution_mode=local／generation_execution=not_implemented表示当前未启用；provider模式下为adapter_installed。provider=unverified表示没有通过启动健康探测验证上游。Resources、Prompts 当前为空。

## 3. 本地可用性检查

本版本协议检查使用独立 local 配置和状态，不要求切换用户的 provider 配置。v0.1.0.dev2 检查行为见该标签的手册；v0.1.0.dev0 不包含此模块。

v0.1.0.dev2 的受控发布准备在 Windows CI 中分别安装源码包与 wheel，并运行版本及 local 协议检查；依赖通过锁文件获取，不代表空缓存离线安装通过。v0.1.0.dev4 的 Codex Desktop 验收覆盖新增只读操作，范围见下方验收记录。

```powershell
uv --directory 'D:\MCP\zhenzhen-seedancevideo-mcp' run --no-sync python -m zhenzhen_seedance_video.protocol_probe
if ($LASTEXITCODE -ne 0) { throw '本地协议检查失败，请查看脱敏错误。' }
```

预期退出码 0，输出协商协议版本、工具数、`resources=0 templates=0 prompts=0 local=ok`；检查使用独立临时配置和状态、占位密钥、120 秒异步超时及只读查询，不提交任务、不调用供应商。超时后的进程收尾可能额外耗时；失败时仅报告错误类别和隔离目录路径，隔离目录可能保留。成功信息仅在清理成功后输出。此脚本仅覆盖 SDK stdio，不代表实际 Host 或供应商验收。Host 可另外调用以下只读工具：

1. 发现 `get_service_status` 与 `get_capabilities`；缺失即连接或发现失败。
2. 调用 `get_service_status({})`，检查 `execution_mode` 和 `storage_fault`。provider 模式下正常调度为 `adapter_installed`；`provider=unverified` 不表示上游已验证。
3. 调用 `get_capabilities({})`，预期列出 `seedance-video` 26 个模型与独立 `zhenzhen-upscaler`；返回错误或超时均不视为通过。

Host 只读检查自身不提交生成任务，但连接会启动或接入本地后端并访问同用户状态库；provider 模式启动可能恢复此前已授权的任务并访问供应商。要保证隔离检查不触发这些行为，请使用专用隔离 Windows 用户或环境及显式 local 配置。Host 的调用超时和错误按实际客户端显示，不把版本命令当作协议验证。Sandbox 的 SDK stdio 验证及实际 Host 验证范围见[验收记录](docs/verification-add-local-video-generation-service.md)。

## 4. 本地客户端配置

编辑前私有备份，合并目标服务项，保留其他服务和认证；保存、启用并按 Host 要求重启，再执行上面的检查。当前证据覆盖 Codex Desktop、Claude Desktop 和 DSH Desktop 的工具发现／共享查询；Codex 与 DSH 有跨 Host 主视频交付证据，但不代表所有版本或所有 Host 已验证。Host 配置无需包含 API Key。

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

这两个变量为该 MCP 子进程覆盖代理旁路列表，用于规避部分 DSH 版本注入 `[::1]` 后 Python HTTP 客户端解析失败的问题。合并前先核对原有 `NO_PROXY`／`no_proxy` 和该服务已有 `env`：将仍需直连的域名、内网地址等旁路项加入上述两个值，保留其他环境变量及设置，不要只保留示例中的回环地址；不要加入 `[::1]`。此处不放 API 密钥。本项目的供应商 HTTP 客户端使用独立网络策略，代理及旁路配置见[配置说明](docs/configuration.md)，不要将这里的 Host 兼容设置当作供应商网络策略。

示例的命令形式及旁路值已在 Windows 隔离 local 环境中通过 DSH 0.2.1-rc.5 MCP 客户端插件及实际 DSH Desktop 检查：Desktop 验收使用临时服务名、隔离安装路径和额外的隔离环境变量，并在入口记录旁路值；子进程通过大小写两种名称均读取到覆盖后的值，状态和能力工具调用成功。保留自定义旁路项仅经隔离插件宿主测试。未复现所述 HTTP 客户端启动错误，不能证明所有版本的问题已修复。配置生效后应重新发现工具并检查本地服务状态。详见[验证记录](docs/verification-add-local-video-generation-service.md)。

Desktop 使用 desktop profile；文档显示各随附 profile 使用同一 MCP 客户端机制，web 与 multica 可按其各自 profile 合并，但本项目这两个 profile **尚未实测**，不能外推 Desktop 的成功。目标文件为 `[]` 时替换为上述列表；已有条目时追加为同一顶层列表项，已存在相同服务则就地合并；保留注释、其他插件和私有配置。临时补丁与持久 profile 的生效范围以所用版本为准，修改后按客户端要求加载或重启并验证。Claude Code／其他 Host 的具体 schema 和 CLI 注册及 PowerShell、Bash、Zsh 对应组合未单独验收；配置或 Host 版本变更后重新发现工具。

API Key 用于供应商；本地前后端 RPC 使用受当前用户目录权限保护的随机令牌，两者不同。不要手动复制令牌或编辑发现文件。同用户所有 Host 共享任务，不做项目权限隔离。

## 5. 功能与启动排障

按 [工具手册](docs/agent-tools.md) 查询能力、可选预检、优化授权、提交／找回、等待、恢复与复制。授权询问在提交前；正式提交即授权自动执行。request_key 防止本地重复接收，不代表上游幂等。提交结果不明不能换 key 自动重提。取消工具等待不撤销已接受任务；放弃跟踪可能仍计费且会清理托管输入。

视频以绝对路径和摘要交付，不通过 MCP 返回二进制。相对复制目标须提供 workspace_root，越出工作区需显式绝对路径。默认不覆盖，默认长期保留视频；素材仅清理登记副本。查询与下载预算独立，费用未返回是未知，不是免费。SUCCESS及实扣完整响应已有脱敏证据；其他未明规则见供应商契约台账。

启动报配置冲突时，仅新 Host 被拒绝；统一配置并退出所有 Host 后重启。无法确认旧后端退出、schema 过新或库损坏时停止操作，不强杀生产后端，不删库或标记文件。排障见 [本地运行](docs/local-rpc.md) 和 [状态维护](docs/storage-recovery.md)。

### 已提交任务卡在 QUERY_RESPONSE_INVALID

以下用于含嵌套失败回执修复的版本。已发布的 `v0.1.0.dev4` 尚不能解析该回执，升级本身也不会批量重查旧任务。

1. 调用 `list_tasks({"attention_reason":"QUERY_RESPONSE_INVALID"})` 只读筛选，分页时保留筛选条件。记下本地 `task_id`。旧进度可能只是最后一次可信观察。
2. 确认原任务有执行授权、账号绑定一致且有可靠远端 ID，再调用 `refresh_task({"task_id":"本地任务ID"})`。这会查一次原任务并保存结果。不会重新上传或提交。成功可能自动下载，终态释放的槽位可能让其他已授权任务开始执行并计费。
3. `query_succeeded=true` 表示查到了可信结果。若同时为 `remote_state=failed`，查看 `failure_diagnostic` 和 `charge`。图片被拒时请检查图片，换图须明确新建任务。原任务不会自动重试，无需为此解除保护。零金额不证明退款到账。仍在生成的待处理任务需显式恢复跟踪。
4. `query_succeeded=false` 时查看 `query_diagnostic`，用 `get_diagnostic({"diagnostic_id":"返回的诊断ID"})` 反查。按最后观测时间理解进度，核对冲突，勿盲目重提。独立清理失败仍可单独处理。

回滚前停机，保留当前任务库、配置和产物。旧版可能缺少失败详情，不能靠回滚找回已清理的托管素材。勿还原过期库或重放提交。

### 升级与回滚

**升级到 v0.1.1 仅适用于官方 Git 安装的 v0.1.0。** 维护 ZIP 独立交付，包含维护 wheel、锁定依赖、许可、矩阵与逐文件清单。旧预发布版及旧清单见[历史维护说明](docs/maintenance-v010.md)。下方命令已填入正式提交、维护 ZIP 和资格文件的 SHA-256。核验失败时请停止，不要用下载件的计算结果替换预期值。

**准备**　在单独的 PowerShell 7 窗口使用 Git、已登录的 GitHub CLI 和应用目录外的 Windows x64 CPython 3.12.14。工具目录不得位于应用或业务目录内。CI 固定 uv 0.12.9。用户端可信 uv 与 uvx 的候选范围为 0.12.8 至 0.12.9，含两端，仍须检测能力。没有兼容入口时跳过最后两行。

```powershell
$ErrorActionPreference = 'Stop'
$ProjectDir = 'D:\MCP\zhenzhen-seedancevideo-mcp'
$StateDir = "$env:LOCALAPPDATA\ZhenzhenSeedanceVideo\state"
$OutputDir = "$env:LOCALAPPDATA\ZhenzhenSeedanceVideo\outputs" # 改为实际绝对路径
$Base = "$env:LOCALAPPDATA\SeedanceTools\0.1.1"
$Python = Read-Host '独立 python.exe 绝对路径'
$Uv = (Get-Command uv.exe -CommandType Application).Source
$Uvx = (Get-Command uvx.exe -CommandType Application).Source
```

**可选隔离方案**　从官方 PyPI 取得专用工具，仅首次创建。无需全局 uv、uvx 或更改执行策略。缺少独立 Python 时，上段路径留空。以下设置只在当前窗口生效。

```powershell
$Bin = New-Item -ItemType Directory -Path "$Base\portable"
Invoke-WebRequest 'https://files.pythonhosted.org/packages/d6/f2/3564ae1d1d37b66dc64e6be52f5e5fe00cfce235b6f60d0b708c6caf7588/uv-0.12.8-py3-none-win_amd64.whl' -OutFile "$Bin\uv.zip" -MaximumRedirection 0
if ((Get-FileHash "$Bin\uv.zip").Hash -ne '53984d68cddd227e6433b70b510d4b47fe82e658f22f4a6ca416b4e373406393') { throw 'uv 摘要不匹配' }
Expand-Archive -LiteralPath "$Bin\uv.zip" -DestinationPath "$Bin\verified"
$Uv = "$Bin\verified\uv-0.12.8.data\scripts\uv.exe"
$Uvx = "$Bin\verified\uv-0.12.8.data\scripts\uvx.exe"
if (!$Python) {
    & $Uv --no-config python install 3.12.14 --install-dir "$Bin\runtime" --no-bin --no-registry
    if ($LASTEXITCODE) { throw '获取私有 Python 失败' }
    $Python = "$Bin\runtime\cpython-3.12.14-windows-x86_64-none\python.exe"
}
```

**首次获取和资格核验**　确认标签、公开正式版、发布运行、作业与五个附件。仅在成功后使用本次工具。保留原包和可信值，离线回滚时跳过联网步骤。

```powershell
$Repo = 'tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp'
$ExpectedCommit = 'bcf986a5bccbaec911de29421358c7f9abbe1086'
$Digest = 'cefac4e247fd90f369db480a37783f015f3eba30951a11a419c41305452a9c9c'
$ProofHash = '4f799f951ed580d43eefb6a2dc4fe68a9d8af3dbed69690bbdd2b059a4e12555'
if ($ExpectedCommit -cnotmatch '^[a-f0-9]{40}$' -or $Digest -cnotmatch '^[a-f0-9]{64}$' -or $ProofHash -cnotmatch '^[a-f0-9]{64}$') { throw '缺少可信发布值' }
$Download = New-Item -ItemType Directory -Path "$Base\release"
$Name = 'seedance-maintenance-0.1.1-win_amd64.zip'
function Get-SeedanceEvidence($Resource) {
    $result = gh api --hostname github.com "repos/$Repo/$Resource" | ConvertFrom-Json
    if ($LASTEXITCODE -or !$result) { throw '缺少证据' }
    return $result
}
$Release = Get-SeedanceEvidence 'releases/tags/v0.1.1'
$Ref = Get-SeedanceEvidence 'git/ref/tags/v0.1.1'
if ($Release.draft -or $Release.prerelease -or !$Release.published_at -or $Release.target_commitish -cne $ExpectedCommit -or $Ref.object.sha -cne $ExpectedCommit -or $Release.assets.Count -ne 5) { throw '正式发行未确认' }
gh release download v0.1.1 -R "github.com/$Repo" --dir $Download --pattern $Name --pattern qualification.json
if ($LASTEXITCODE -or (Get-FileHash "$Download\qualification.json").Hash -ne $ProofHash) { throw '资格文件不符' }
$Q = Get-Content "$Download\qualification.json" -Raw | ConvertFrom-Json
if ($Q.schema -ne 3 -or $Q.tag -cne 'v0.1.1' -or $Q.repository -cne $Repo -or $Q.sha -cne $ExpectedCommit -or $Q.files.$Name.sha256 -cne $Digest) { throw '批次不符' }
foreach ($Asset in $Release.assets) {
    $Hash = if ($Asset.name -eq 'qualification.json') { $ProofHash } else { $Q.files.($Asset.name).sha256 }
    if (!$Hash -or $Asset.digest -ne "sha256:$Hash" -or $Asset.state -ne 'uploaded') { throw '附件不符' }
}
$Run = Get-SeedanceEvidence "actions/runs/$($Q.run_id)"
if ($Run.path -cne '.github/workflows/release.yml' -or $Run.head_branch -ne 'main' -or $Run.event -ne 'workflow_dispatch' -or $Run.head_sha -ne $Q.workflow_sha -or $Run.run_attempt -ne $Q.attempt -or $Run.conclusion -ne 'success') { throw '发布运行不符' }
$Jobs = Get-SeedanceEvidence "actions/runs/$($Q.run_id)/attempts/$($Q.attempt)/jobs"
foreach ($Stage in 'regression','candidate','draft','publish') {
    $Job = @($Jobs.jobs | Where-Object name -eq $Stage)
    if ($Job.Count -ne 1 -or $Job[0].conclusion -ne 'success' -or ($Stage -eq 'regression' -and $Job[0].id -ne $Q.regression_job)) { throw '缺少验收证据' }
}
```

**每次启动前**　同一账户使用原始可信摘要与绝对路径。首次在可信环境独立确认三个工具的出处与哈希，保存本次 `$TrustedToolHashes` 供新窗口恢复比对，切勿信任来源不明的同名程序。在新的私有目录核验解包，隔离缓存及环境。每次只运行一个子命令。回滚时同样执行本段。

```powershell
foreach ($Directory in $Base,"$Base\release") {
    $Parent = Get-Item -Force -LiteralPath $Directory
    while ($Parent) {
        if ($Parent.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw '不允许重解析目录' }
        $Parent = $Parent.Parent
    }
}
foreach ($Exe in $Uv,$Uvx,$Python) {
    if (![IO.Path]::IsPathFullyQualified($Exe) -or !(Test-Path -LiteralPath $Exe -PathType Leaf) -or (Get-Item -LiteralPath $Exe).LinkType) { throw '必须使用可信的独立绝对路径' }
}
$ToolHashes = (@($Uv,$Uvx,$Python) | ForEach-Object { "$_=$((Get-FileHash -LiteralPath $_).Hash)" }) -join '|'
if ((Test-Path Variable:TrustedToolHashes) -and $ToolHashes -cne $TrustedToolHashes) { throw '工具发生变化，请停止并重新核实' }
$TrustedToolHashes = $ToolHashes
foreach ($Exe in $Uv,$Uvx) {
    $ToolVersion = & $Exe --version
    if ($LASTEXITCODE -or $ToolVersion -notmatch '^uvx? 0[.]12[.][89]( |$)') { throw '请使用隔离工具' }
}
$HelpText = (& $Uvx --help) -join ' '
foreach ($Flag in '--offline','--no-index','--no-config','--find-links','--from','--python') {
    if (!$HelpText.Contains($Flag)) { throw '启动能力缺失' }
}
$Bundle = "$Base\release\seedance-maintenance-0.1.1-win_amd64.zip"
if ($Digest -cnotmatch '^[a-f0-9]{64}$' -or (Get-FileHash $Bundle).Hash -ne $Digest) { throw '维护包校验失败' }
$Work = New-Item -ItemType Directory -Path (Join-Path $Base ([guid]::NewGuid().ToString('N')))
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
icacls $Work /inheritance:r /grant:r "*$($sid):(OI)(CI)F"
if ($LASTEXITCODE) { throw '无法限制目录权限' }
@'
import sys, json, hashlib, zipfile, pathlib, re
if sys.version_info[:3] != (3,12,14) or sys.maxsize < 2**32: sys.exit(1)
with zipfile.ZipFile(sys.argv[1]) as z:
    names = z.namelist()
    if len(set(n.lower() for n in names)) != len(names) or sum(i.file_size for i in z.infolist()) > 512*1024**2: sys.exit(2)
    manifest = json.loads(z.read('manifest.json'))
    if set(names) != set(manifest) | {'manifest.json'}: sys.exit(3)
    for n, m in manifest.items():
        if not re.fullmatch(r'matrix\.json|LICENSES\.txt|wheels/[A-Za-z0-9_.+-]+\.whl',n) or z.getinfo(n).external_attr >> 28 == 10: sys.exit(4)
        data = z.read(n)
        if len(data)!=m['size'] or hashlib.sha256(data).hexdigest()!=m['sha256']: sys.exit(5)
        p = pathlib.Path(sys.argv[2])/n
        p.parent.mkdir(exist_ok=True)
        with p.open('xb') as f: f.write(data)
'@ | & $Python -I -B - $Bundle $Work
if ($LASTEXITCODE) { throw '未通过维护包清单检查' }
Get-ChildItem Env: | Where-Object Name -Match '^(UV_|PYTHON|PIP_|VIRTUAL_ENV$)' | ForEach-Object { Remove-Item -LiteralPath "Env:\$($_.Name)" }
$env:UV_CACHE_DIR = "$Work\cache"
$Launch = @('--no-config','--offline','--python',$Python,'--no-index','--find-links',"$Work\wheels",'--from',"$Work\wheels\zhenzhen_seedance_maintenance-0.1.1-py3-none-any.whl")
$Common = @('--project-dir',$ProjectDir,'--uvx',$Uvx,'--target-uv',$Uv,'--restore-uv',$Uv)
$Flags = @('--state-dir',$StateDir,'--output-dir',$OutputDir,'--bundle',$Bundle,'--bundle-sha256',$Digest)
```

**只读诊断**　uvx 离线准备工具环境。三项工具通过且支持原提交才继续。查看 recovery.records 中的本实例备份 ID、阶段和处理建议。这里只读核对密封记录，不能据此断言可回滚。旧版清单显示 use original tool，请使用对应旧工具。若 recovery.status 为 unknown，列表可能不完整，已识别的记录仍会显示。先核对私有目录、清单和进度文件，不能据此认定没有备份。锁、发行、停机、实际 Host 与供应商仍待核验。失败时按用途选择专用工具后重新诊断。

```powershell
& $Uvx @Launch seedance-maintenance doctor @Common --tag v0.1.1 --expected-commit $ExpectedCommit
if ($LASTEXITCODE) { throw '检查原版和工具能力' }
```

**升级**　处理未完成任务和清理，退出全部 Host 和后端，停止文件写入。确认工作树干净、输出目录位于安装外、备份空间充足且可访问包源。重新执行每次启动前的准备。记录 backup ID。仅在唯一 UPGRADE_OK、目标标签、完整提交和本次 ID 一致时重启，再按第 3 节复查。

```powershell
& $Uvx @Launch seedance-maintenance upgrade @Common @Flags --tag v0.1.1 --expected-commit $ExpectedCommit --hosts-stopped
if ($LASTEXITCODE) { throw '保持停机，核对失败步骤、HEAD 和备份 ID' }
```

**仅需回滚时单独执行**　保持停机。使用同一账户、安装、保留的解释器、工具和原归档。重新执行每次启动前的准备。核对 ROLLBACK_OK、原 SHA 与本次 ID。回滚会在原路径离线重建虚拟环境。若失败，保留 .git 下的 seedance-venv- 开头的隔离副本及备份，保持停机。ALREADY_RESTORED 表示已复核此前恢复的原版，无需重复执行。INSTANCE_OR_REVISION_MISMATCH 或 BUSINESS_STATE_CHANGED 须保留现场人工核实，USE_ORIGINAL_MAINTENANCE_TOOL 请按历史版本指南处理。若新增任务、产物、配置或权限变化，保留两份现场，交维护者人工核对。

```powershell
$Id = Read-Host '本次升级的 backup ID'
if ($Id -cnotmatch '^[a-f0-9]{32}$') { throw '无效 ID' }
$Manifest = "$env:LOCALAPPDATA\ZhenzhenMaintenance\$Id\manifest.json"
& $Uvx @Launch seedance-maintenance rollback @Common @Flags --manifest $Manifest --hosts-stopped
if ($LASTEXITCODE) { throw '保持停机，保留现场并联系维护者' }
```

恢复期内保留版本工具目录、清单所在目录及清单 materials 指向的同级目录。验收结束后核对实例、ID、引用和进程占用，仅清理该次工作目录及无需保留的备份与专用工具。关闭专用窗口，不删除共享缓存、任务库、配置或产物。


## 6. 文件清单

维护 ZIP 单独发布，服务源码包和 wheel 均不含维护入口。

## 7. 资源清单

`v0.1.1` 提供 26 个工具，包括 `get_service_status`、`get_capabilities`、`preflight_video_task`、`submit_video`、`upscale_video`、`find_task_by_request_key`、`get_task`、`list_tasks`、`wait_task`、`refresh_task`、`resume_task_tracking`、`retry_unsubmitted_task`、`cancel_task`、`abandon_task`、`repair_task_materials`、`retry_material_cleanup`、`retry_task_download`、`list_artifacts`、`verify_artifact`、`copy_artifact`、`get_prompt_optimization_policy`、`set_prompt_optimization_policy`、`get_diagnostic`、`list_api_protections`、`clear_api_protection` 和 `emergency_clear_api_protections`。Resources、资源模板和 Prompts 当前无业务内容。参数及调用示例见[工具手册](docs/agent-tools.md)和实际 Host 的工具 schema；历史阶段记录以[最新验证记录](docs/verification-add-local-video-generation-service.md)为准。

派发保护的操作流程见[保护排障与解除](docs/agent-tools.md#api-保护排障与解除)。

## 8. 功能说明

先查询服务状态和模型能力，可选预检；正式提交时提供稳定 `request_key` 与模型参数，后端排队、提交、轮询及下载。查询或有界等待观察任务状态；生成成功与本地产物就绪分别报告。按产物复制到显式目标，默认不覆盖。独立超分单独提交，不自动产生额外付费任务；具体流程见[工具手册](docs/agent-tools.md)。

## 9. 注意事项

同一 Windows 用户下所有 Host 共享任务，不进行项目权限隔离；Host 账号须有安装目录、状态库、输入及输出的必要权限。`.env` 为明文并需限制 ACL。超时、取消、有限重试及结果不明处理应按工具状态操作；`request_key` 仅是本地去重，不能保证上游幂等。产物完整集合仍待核实；Job 生命周期调查已关闭，兼容性限制未修复。

## 10. FAQ 与验证范围

- 为什么安装后不能生成，或看到 `not_implemented`？检查实际安装目录、模式及共享后端。显式 `local` 不派发供应商任务；按[启用供应商生成](#启用供应商生成)设置 `provider` 并重启后，新接收任务才获执行授权；旧 local 任务不会自动获得授权。
- 多个 Host 是否会多开生成额度？同一 Windows 用户共享后端与总额度；已有跨 Host 接续证据，特定 Host 与异常退出兼容性仍须按版本核对。
- 更新 `.env` 是否立即生效？后端统一配置，重启生效；提示词优化授权是可即时修改的独立业务偏好。
- 能否删除任务库修复？不能。未知付费任务仍可能运行，应保留记录并核对。
- 是否经过干净 Windows 验收？Windows Sandbox 中已验证离线冻结安装及 SDK stdio；实际 Host 是在本机另行验收，不将两者合并成全场景通过。
- Git、标签或依赖获取失败？核对仓库地址、权限、网络、包源、代理与 TLS；不要删除锁文件或浮动升级依赖。
- 入口缺失或 stdout 被污染？核对安装目录和 `uv sync --frozen --no-dev`，启动使用 `--no-sync`；stdout 仅用于协议，诊断查看 stderr。
- 超时或结果未知？按原 request_key 找回任务和异常名单，不换 key 盲目重提；回滚前核对 schema 和远端事实。

实际命令与结果见 [实施记录](docs/implementation-progress.md)。不会由成员启动命令自动安装依赖、修改 Host 或发起收费测试。


## 验收记录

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

Windows Sandbox 安装、三款实际 Host 工具发现和 Codex／DSH 的一次真实跨 Host 主视频交付分别有证据；见[验证记录](docs/verification-add-local-video-generation-service.md)及[业务验收](docs/host-delivery-acceptance-plan.md)。同版本安装切换隔离演练不代表跨版本升级／回滚通过；历史[验收模板](docs/windows-host-acceptance.md)中的旧状态按记录时点阅读。

v0.1.0.dev3 的本地 Windows 全量隔离测试为 637 项通过；功能 PR 的 Windows 检查通过，发布候选复用该检查并重新构建资产，受控发布准备分别验证了源码包和 wheel 的版本与 local 协议检查。该版本的历史验收范围以当时记录为准。

v0.1.0.dev4 开发阶段的 Windows 全仓隔离测试为 657 项通过。Codex Desktop 26.1120.6357.0 在隔离 local 模式验证了工具发现、服务状态、保护查询和应急预览，两条合成保护均保留。常规与应急解除、任务队列保全、并发冲突和重启重放由隔离测试覆盖。[功能 PR 的 Windows 完整 CI](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/46127596131) 通过 657 项测试。[发布候选 CI](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/46128383173) 复用该验证并构建候选包。[受控发布](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/46128509162) 分别安装源码包和 wheel，版本与 local 协议检查通过，均发现 26 个工具。发布验收未调用真实供应商。

启用与旧任务保护的详细步骤见[执行保护](docs/configuration.md#发行入口执行保护)。实际Host零调用验收必须保持local，不要为检查工具发现切到provider。
