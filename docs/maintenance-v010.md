# v0.1.0 历史维护流程

仅供历史安装和原版清单使用。

### 升级与回滚

**已在隔离 Windows 环境验证从 `v0.1.0.dev4` 升级到 `v0.1.0` 并回滚。** 旧的 `v0.1.0.dev4` 是预发布版，其标签不含维护工具和资格附件。请使用正式版的独立维护副本。相同版本、预发布目标或缺少可信证据都会在切换前停止。

**准备维护环境**

1. 仅适用于 Windows 本地 Git 安装、独立项目虚拟环境、可核验的旧提交和兼容的数据库。起始版本按 `0.1.0.dev4` 的工具契约验证，已使用公开标签和真实 Release 资格记录完成隔离验收。其他起点、解压目录、迁移及强制覆盖均不在本流程内。保留原目录，先请维护者核实兼容性。
2. 从[官方仓库](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp)在安装目录和数据目录之外单独取得完整维护副本。本次维护工具与目标版本均固定到 `7b1535a2e2ab4898ec70b93b4f7b3dd49b782b16`。核对维护者公布的 40 位小写 SHA、官方 HTTPS origin、HEAD 和干净工作树，确认脚本及辅助模块均来自该提交。用 Windows 上的 PowerShell 7、Git、已登录且能读取该仓库 Release 和 Actions 的 GitHub CLI、uv 0.12.9，按维护副本的锁文件准备独立无开发依赖环境（Python 3.12.14、MCP SDK 2.3.0）。保留整个副本和锁定环境直到恢复验收结束。获取依赖需要包源或已准备好的缓存。
3. 等待任务、下载和清理完成，处理待核对项。关闭所有相关 Host 及其自动重启功能，确认前后端均退出，暂停其他文件写入。使用 Host 同一 Windows 用户、启动环境和路径设置。核对安装根、实际工作区、任务库所在的 `state` 目录、当前输出及所有历史输出目录。输出须独立于安装目录。链接、路径重叠、配置来源不明或仍有占用时停止。另行保留工作区内手动交付的副本。
4. 确保安装盘预留至少 512 MiB 及足够的构建空间，用户本地盘至少预留受保护数据两倍加 64 MiB，并留足数据库校验空间。备份位于 `%LOCALAPPDATA%\ZhenzhenMaintenance\<备份ID>`，含敏感配置、数据、权限记录和绑定当前用户的校验信息。仅本机保管，不转发。确认以下变量与实际值一致，非默认输出请修改。

```powershell
$ProjectDir = 'D:\MCP\zhenzhen-seedancevideo-mcp'
$MaintenanceDir = 'D:\MCP\seedance-maintenance'
$MaintenanceCommit = '7b1535a2e2ab4898ec70b93b4f7b3dd49b782b16'
$StateDir = Join-Path $env:LOCALAPPDATA 'ZhenzhenSeedanceVideo\state'
$OutputDir = Join-Path $env:LOCALAPPDATA 'ZhenzhenSeedanceVideo\outputs'
```

**首次获取并初始化维护副本**　旧版无需预装升级脚本。维护副本是专门运行升级和回滚工具的第二份 Git 仓库，切换旧安装版本时它保持不变。Host 继续指向 `$ProjectDir`。请在同一 PowerShell 7 窗口先设置上面的变量，再执行下列准备命令。不要向旧目录复制脚本、密钥或虚拟环境。

```powershell
$Repo = 'https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp.git'
if (Test-Path -LiteralPath $MaintenanceDir) { throw '维护目录已存在，请换用新的独立目录。' }
git clone --no-checkout $Repo $MaintenanceDir
if ($LASTEXITCODE -ne 0) { throw '获取维护副本失败。' }
$Origin = git -C $MaintenanceDir remote get-url origin
if ($LASTEXITCODE -ne 0 -or $Origin -cne $Repo) { throw '维护来源不符。' }
$Pinned = git -C $MaintenanceDir rev-parse --verify 'refs/tags/v0.1.0^{commit}'
if ($LASTEXITCODE -ne 0 -or $Pinned -cne $MaintenanceCommit) { throw '维护标签与公布的提交不符。' }
git -C $MaintenanceDir switch --detach $MaintenanceCommit
if ($LASTEXITCODE -ne 0) { throw '维护版本检出失败。' }
$ToolHead = git -C $MaintenanceDir rev-parse HEAD
if ($LASTEXITCODE -ne 0 -or $ToolHead -cne $MaintenanceCommit) { throw '维护版本不符。' }
$Changes = git -C $MaintenanceDir status --porcelain --untracked-files=all
if ($LASTEXITCODE -ne 0 -or $Changes) { throw '维护副本不干净或无法核验。' }
uv sync --locked --no-dev --directory $MaintenanceDir
if ($LASTEXITCODE -ne 0) { throw '维护依赖安装失败。' }
uv pip check --python "$MaintenanceDir/.venv/Scripts/python.exe"
if ($LASTEXITCODE -ne 0) { throw '维护依赖校验失败。' }
```

维护副本显示 `detached HEAD` 属正常现象。依赖校验成功后才继续，任何步骤报错均先停止。保留此副本供本次恢复使用，回滚时不用重新克隆。

**Windows 提示脚本未签名时**　先在同一窗口检查有效策略和文件来源标记。

```powershell
Get-ExecutionPolicy
Get-ExecutionPolicy -List | Format-Table | Out-Host
$Scripts = @("$MaintenanceDir/scripts/upgrade.ps1", "$MaintenanceDir/scripts/rollback.ps1")
Get-AuthenticodeSignature -FilePath $Scripts | Format-List Path, Status
Get-Item -LiteralPath $Scripts -Stream * | Format-Table FileName, Stream -Wrap
```

- 本版两个入口均未签名。若为 `RemoteSigned` 且没有互联网来源标记，通常可直接运行。若存在标记，优先从官方仓库重新克隆到新目录。仅在已核对上述来源、提交、干净工作树并审阅脚本，且组织允许时，才对这两个已核验文件执行 `Unblock-File -LiteralPath $Scripts`。这只移除来源标记，不能提供签名。
- 若为 `AllSigned`、`Restricted` 或仍被组织策略阻止，停止并联系管理员获取获准的执行方案。不要绕过策略、全盘解除阻止或永久放宽执行策略。详见 [PowerShell 执行策略](https://learn.microsoft.com/zh-cn/powershell/module/microsoft.powershell.core/about/about_execution_policies)。

**升级**　以下命令用于从 `v0.1.0.dev4` 升级至 [v0.1.0 正式版](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/releases/tag/v0.1.0)。独立核对正式 Release 的目标标签和完整提交，不从待检目录推导。确认已停机才传 `-HostsStopped`。

```powershell
$ExpectedCommit = '7b1535a2e2ab4898ec70b93b4f7b3dd49b782b16'
pwsh -NoProfile -File "$MaintenanceDir/scripts/upgrade.ps1" -ProjectDir $ProjectDir -Tag v0.1.0 -ExpectedCommit $ExpectedCommit -MaintenanceCommit $MaintenanceCommit -StateDir $StateDir -OutputDir $OutputDir -HostsStopped
```

工具锁定实例，核对正式发布及 CI、停机数据和备份，再切换到精确提交、锁定安装并独立检查版本和隔离 stdio 发现。原有 `.env` 和访问权限须保持不变，显式 `local` 继续生效。仅退出码 0 且唯一的 `UPGRADE_OK <标签> <完整SHA> <备份ID>` 全部匹配才可重启 Host。核对实际启动路径、版本、工具发现和服务状态。协议发现不代表真实 Host、业务功能或供应商已经验证。

**按需恢复**　不要在成功升级后接着执行回滚。遇到 `UPGRADE_FAILED`、非零退出或标记缺失时保持停机。第 1–5 步先纠正环境、占用、来源、路径或备份问题，不用未核验清单。第 6 步失败先核对 HEAD 与工作树，仍为完整原版时排除问题再试。已经切换时，核对本次备份 ID、提交和数据兼容性，使用同一维护副本及上述准备变量，另行执行以下命令。

```powershell
$Manifest = Read-Host '输入本次私有备份中 manifest.json 的完整绝对路径'
pwsh -NoProfile -File "$MaintenanceDir/scripts/rollback.ps1" -ProjectDir $ProjectDir -Manifest $Manifest -MaintenanceCommit $MaintenanceCommit -StateDir $StateDir -OutputDir $OutputDir -HostsStopped
```

仅在数据与快照一致时恢复原提交和锁定依赖，复验入口和协议。退出码 0 且 `ROLLBACK_OK <原完整SHA> <备份ID>` 匹配后才可重新启动并复核 Host。遇到 `ROLLBACK_FAILED`、新任务、权限或文件变化、损坏或不可逆迁移，保留新旧数据与清单并交维护者离线核对。禁止直接覆盖任务库或重放提交。代码回滚不会撤销远端任务。历史演练见[验证记录](verification-add-local-video-generation-service.md)。
