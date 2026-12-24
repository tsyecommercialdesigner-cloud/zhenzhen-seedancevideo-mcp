param($KitHash,$NoticeHash,$PackageTag,$PackageCommit,$Case,$EntryHash)
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
if (!$KitHash -or !$NoticeHash -or ![Security.Principal.WindowsIdentity]::GetCurrent().IsSystem -or $env:USERPROFILE -notlike '*systemprofile') {throw 'Sandbox only'}
if (!(Test-Path C:\Input\kit.zip) -or !(Test-Path C:\Results)) {throw 'Sandbox shares'}
$stage='baseline'
$log=[ordered]@{case=$Case;system=[Environment]::OSVersion.VersionString;steps=@()}
function Test-Control {
    $client=New-Object Net.Sockets.TcpClient
    try {return ($client.ConnectAsync('www.microsoft.com',443).Wait(8000) -and $client.Connected)}
    catch {return $false}
    finally {$client.Dispose()}
}
function Assert-Isolation {
    if ($env:HTTP_PROXY -or $env:HTTPS_PROXY -or $env:ALL_PROXY -or
        (Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction SilentlyContinue).ProxyEnable -or
        @(Get-NetAdapter | Where-Object Status -eq Up).Count -or
        @(Get-NetRoute | Where-Object DestinationPrefix -in '0.0.0.0/0','::/0').Count) {throw 'network'}
    if (Test-Control) {throw 'online'}
}
function Invoke-Member($name,$exe,$argv,$pattern,[bool]$refuse=$false) {
    $log.active=$name
    Assert-Isolation
    $ErrorActionPreference='Continue'
    $folder="C:\Results\$name"
    $null=[IO.Directory]::CreateDirectory($folder)
    if ($argv[2] -ne '-m') {throw 'ENTRY'}
    $launch=@('-I','-B','C:\Input\guest_observer.py',$folder,'root')+$argv[3..($argv.Length-1)]
    $op=@{install='1';upgrade='2';continued='4';rollback='5'}[$name]
    if ($op -and (Test-Path C:\Input\setup.exe)) {
        $exe='C:\Input\setup.exe'
        $answers=@($op,'C:\MCP','YES')
        if ($op -in '4','5') {$answers+='1'}
        $answers+='STOP'
        $out=($answers | & $exe --sandbox-rehearsal $KitHash | Where-Object {$_ -match '^\{'} | Select-Object -Last 1)
    } else {
        $out=(& $exe @launch 2>&1 | Out-String)
    }
    $code=$LASTEXITCODE
    $ErrorActionPreference='Stop'
    Assert-Isolation
    $log.steps+=@{stage=$name;exit=$code;isolated=$true;command=([IO.Path]::GetFileName($exe)+' '+$name)}
    if (($code -ne 0) -ne $refuse -or $out -notmatch $pattern) {
        $log.codes=@([regex]::Matches($out,'\b[A-Z][A-Z_]{4,}\b')|ForEach-Object Value|Select-Object -First 6)
        throw 'unexpected result'
    }
    return $out
}
try {
    if ($env:GITHUB_TOKEN -or $env:GH_TOKEN -or $env:GITHUB_WORKSPACE -or
        (Get-Command git,uv,gh,python -ErrorAction SilentlyContinue)) {throw 'not clean'}
    if (!(Test-Control)) {throw 'no control'}
    $stage='disconnect'
    $connected=@(Get-NetAdapter | Where-Object Status -eq Up)
    if (!$connected.Count) {throw 'no adapter'}
    $connected | Disable-NetAdapter -Confirm:$false
    Start-Sleep -Seconds 2
    Assert-Isolation
    if (Test-Control) {throw 'online'}
    if ($env:HTTP_PROXY -or $env:HTTPS_PROXY -or $env:ALL_PROXY) {throw 'PROXY'}
    $log.control=@($true,$false)
    $stage='bootstrap'
    $Kit='C:\Input\kit.zip'
    $BaseDir='C:\单包 验收'
    $RootDir='C:\MCP'
if ($KitHash -notmatch '^[0-9a-f]{64}$' -or (Get-FileHash -LiteralPath $Kit -Algorithm SHA256).Hash -ne $KitHash) { throw '转交包摘要不符' }
if ($NoticeHash -cnotmatch '^[0-9a-f]{64}$' -or $PackageTag -cnotmatch '^v\d+\.\d+\.\d+$' -or $PackageCommit -cnotmatch '^[0-9a-f]{40}$') { throw '缺少可信参数' }
if ($BaseDir -notmatch '^[A-Za-z]:\\' -or $RootDir -notmatch '^[A-Za-z]:\\' -or (Test-Path -LiteralPath $BaseDir)) { throw '请核对绝对路径和材料目录' }
$Materials = Join-Path $BaseDir 'materials'
$ToolDir = Join-Path $BaseDir 'tool'
Add-Type -AssemblyName System.IO.Compression.FileSystem
$null=New-Item -ItemType Directory -Path $BaseDir
if (Test-Path -LiteralPath 'C:\Input\setup.exe') {
    $ToolDir=Join-Path $BaseDir 'recovery'
    if ((Get-FileHash -LiteralPath 'C:\Input\setup.exe').Hash -ne $EntryHash) {throw 'EXE'}
    'prepare' | & 'C:\Input\setup.exe' --sandbox-rehearsal $KitHash
    if ($LASTEXITCODE -or (Get-FileHash -LiteralPath (Join-Path $Materials 'notice.json')).Hash -ne $NoticeHash) {throw 'EXE_VERIFY'}
} else {
$Bootstrap='C:\Input\trusted.txt'
if ((Get-FileHash -LiteralPath $Bootstrap).Hash -ne $EntryHash) { throw 'ENTRY' }
$entry=[scriptblock]::Create([IO.File]::ReadAllText($Bootstrap))
& $entry $Materials $NoticeHash $PackageTag $PackageCommit $ToolDir -Kit $Kit
}
$log.entry=$EntryHash
$log.kit=$KitHash
$ToolExe = Join-Path $ToolDir 'python.exe'
$AppExe = Join-Path $RootDir 'app\python.exe'
$TargetArgs = @('--project-dir',$RootDir,'--materials',$Materials,'--tag',$PackageTag,'--expected-commit',$PackageCommit,'--trusted-sha256',$NoticeHash)
    Assert-Isolation
    $cli=@('-I','-B','-m','seedance_maintenance.cli')
    $probe=@('-I','-B','-m','zhenzhen_seedance_video.protocol_probe')
    if ($Case -in 'batch','corrupt','unsafe','legacy','lock','space') {
        $null=Invoke-Member $Case $ToolExe @('-I','-B','-m','fixture',$Case,$RootDir,$Materials,$PackageTag,$PackageCommit,$NoticeHash) "REJECTED_$Case" $true
        $log.ok=$true
        return
    }
    if ($Case -eq 'clean') {
        $null=Invoke-Member install $ToolExe ($cli+'install'+$TargetArgs) 'INSTALL_OK'
        $null=Invoke-Member repeat $ToolExe ($cli+'install'+$TargetArgs) 'FAILED|EXISTS' $true
    } elseif ($Case -in 'git','synthetic','resume','new-data') {
        function Invoke-Fixture($label,$expected,[bool]$reject=$false) {
            Invoke-Member $label $ToolExe @('-I','-B','-m','fixture',$label,$RootDir,$Materials,$PackageTag,$PackageCommit,$NoticeHash) $expected $reject
        }
        if ($Case -eq 'git') {
        $stage='fixture'
        [IO.Compression.ZipFile]::ExtractToDirectory('C:\Input\legacy.zip','C:\')
        & tar.exe -xzf C:\Fixture\base.tar.gz -C C:\Fixture
        if ($LASTEXITCODE) {throw 'TAR'}
        & C:\Fixture\python\python.exe -I -B -m venv --without-pip C:\MCP\.venv
        if ($LASTEXITCODE) {throw 'VENV'}
        $env:PATH='C:\Fixture\git;'+$env:PATH
        [IO.Directory]::CreateDirectory('C:\MCP\.git\refs') | Out-Null
        & icacls.exe C:\MCP /setowner '*S-1-5-18' /T /Q | Out-Null
        if ($LASTEXITCODE) { throw 'OWNER' }
        $old='C:\MCP\.venv\Scripts\python.exe'
        } else {
            $null=Invoke-Fixture seed 'SEEDED'
            $old=$AppExe
        }
        $db=Join-Path $env:LOCALAPPDATA 'ZhenzhenSeedanceVideo\state\tasks.sqlite3'
        $seed=@"
import os, sqlite3
from pathlib import Path
from zhenzhen_seedance_video.storage import SCHEMA, SCHEMA_VERSION
state=Path(os.environ['LOCALAPPDATA'])/'ZhenzhenSeedanceVideo/state'
state.mkdir(parents=True)
(state/'database.initialized').write_bytes(b'initial-schema-1\n')
c=sqlite3.connect(state/'tasks.sqlite3')
c.executescript(SCHEMA+f'PRAGMA user_version={SCHEMA_VERSION};')
c.execute('INSERT INTO tasks(task_id,request_key,api_id,model,kind,rule_version,intent_digest,effective_parameters,output_dir,connection_binding,stage,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',('t','key','api','model','k','v','digest','{}',r'C:\Output','test','settled','now'))
c.commit()
c.close()
"@
        [IO.File]::WriteAllText('C:\seed.py',$seed)
        & $old -I -B C:\seed.py
        if ($LASTEXITCODE) {throw 'SEED'}
        $material=Join-Path $env:LOCALAPPDATA 'ZhenzhenSeedanceVideo\materials\sample'
        $null=[IO.Directory]::CreateDirectory((Split-Path $material))
        [IO.File]::WriteAllText($material,'fixture')
        function Get-FixtureHash {
            foreach ($file in 'C:\MCP\.env','C:\Output\test.mp4',$db,$material) {
                (Get-FileHash -LiteralPath $file).Hash
                # Compare stored owner, group and DACL without Get-Acl resolving inherited ACEs.
                $read='import sys,win32security as w;print(w.ConvertSecurityDescriptorToStringSecurityDescriptor(w.GetFileSecurity(sys.argv[1],7),1,7))'
                $descriptor=& $ToolExe -I -B -c $read $file
                if ($LASTEXITCODE -or !$descriptor) {throw 'ACL_READ'}
                $descriptor
            }
        }
        $before=(Get-FixtureHash) -join ','
        $env:PYTHONDONTWRITEBYTECODE='1'
        $null=Invoke-Member before $old @('-I','-B','-m','zhenzhen_seedance_video','--version') '0[.]1[.]3'
        if ($Case -eq 'git') {
        $null=Invoke-Member doctor $ToolExe ($cli+'package-doctor'+$TargetArgs) 'package-upgrade'
        $upgrade=Invoke-Member upgrade $ToolExe ($cli+'package-upgrade'+$TargetArgs+'--hosts-stopped') 'UPGRADE_OK'
        } else {
            $null=Invoke-Fixture doctor 'package-upgrade'
            if ($Case -eq 'resume') {
                $interrupted=(Invoke-Fixture resume 'INTERRUPTED' $true | ConvertFrom-Json).backup
                $upgrade=Invoke-Fixture continued 'UPGRADE_OK'
                if (($upgrade|ConvertFrom-Json).backup -ne $interrupted) {throw 'BACKUP'}
            } else {
                $upgrade=Invoke-Fixture upgrade 'UPGRADE_OK'
            }
        }
        $state=$upgrade|ConvertFrom-Json
        $log.backup=$state.backup
        if ($Case -eq 'new-data') {[IO.File]::WriteAllText('C:\backup.id',$state.backup)}
        if ($state.commit -ne $PackageCommit) {throw 'target'}
    } else {throw 'case'}
    $null=Invoke-Member version $AppExe @('-I','-B','-m','zhenzhen_seedance_video','--version') ([regex]::Escape($PackageTag.Substring(1)))
    $null=Invoke-Member probe $AppExe $probe 'local=ok'
    if ($Case -ne 'clean') {
        if ($before -ne ((Get-FixtureHash) -join ',')) {throw 'MIGRATION_DATA'}
        $manifest=Join-Path $env:LOCALAPPDATA "ZhenzhenMaintenance\$($log.backup)\manifest.json"
        if ($Case -eq 'new-data') {
            $null=Invoke-Fixture new-data 'PROTECTED' $true
            if ($before -ne ((Get-FixtureHash) -join ',')) {throw 'NEW_DATA'}
            $log.data='protected'
            $log.ok=$true
            return
        }
        # Deny reads of the read-only inbound ZIP while running the retained tool.
        $blocked=[IO.File]::Open($Kit,'Open','Read','None')
        Rename-Item -LiteralPath $Materials -NewName unavailable
        Rename-Item -LiteralPath $AppExe -NewName unavailable
        $work=(Get-Content -Raw -LiteralPath $manifest | ConvertFrom-Json).work
        if ($work -notmatch '^C:\\\.seedance-[a-zA-Z_0-9-]+$') {throw 'WORK'}
        $source=if ($Case -eq 'git') {'old\.venv\Scripts\python.exe'} else {'old\app\python.exe'}
        Rename-Item -LiteralPath (Join-Path $work $source) -NewName broken
        $log.invalidated=$true
        if ($Case -eq 'git') {
        $rollback=Invoke-Member rollback $ToolExe ($cli+@('package-rollback','--project-dir',$RootDir,'--manifest',$manifest,'--hosts-stopped')) 'ROLLBACK_OK'
        } else {
            $rollback=Invoke-Fixture rollback 'ROLLBACK_OK'
        }
        if (($rollback|ConvertFrom-Json).backup -ne $log.backup) {throw 'BACKUP'}
        $log.restored=($rollback|ConvertFrom-Json).commit
        if ($before -ne ((Get-FixtureHash) -join ',')) {throw 'RESTORED_DATA'}
        $log.data='preserved'
        $null=Invoke-Member restored $old $probe 'local=ok'
    }
    Assert-Isolation
    $log.ok=$true
} catch {
    $log.controlFailed=$_.Exception.Message -in 'no control','no adapter','network','online','PROXY'
    $log.failed=$stage; if($log.active){$log.failed=$log.active}; if($_.Exception.Message -cmatch "^[A-Z_]+$"){$log.codes=$_.Exception.Message}
    $log.line=$_.InvocationInfo.ScriptLineNumber
    $log.error=$_.Exception.GetType().Name
    throw
} finally {
    if ($blocked) {$blocked.Dispose()}
    if ($log.ok) {
        Assert-Isolation
        $connected | Enable-NetAdapter -Confirm:$false
        for ($i=0;$i -lt 8;$i++) {
            Start-Sleep -Seconds 2
            if (Test-Control) {$log.control+=$true;break}
        }
        if ($log.control.Count -ne 3) {$log.controlFailed=$true;$log.ok=$false}
    }
    $log|ConvertTo-Json -Depth 6|Set-Content -Encoding utf8 -LiteralPath C:\Results\result.json
}
