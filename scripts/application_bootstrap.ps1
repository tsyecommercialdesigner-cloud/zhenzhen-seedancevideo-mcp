# Run only from independently verified instructions, never from an untrusted archive.
param(
    [Parameter(Mandatory)][string] $Materials,
    [Parameter(Mandatory)][string] $TrustedSha256,
    [Parameter(Mandatory)][string] $Tag,
    [Parameter(Mandatory)][string] $Commit,
    [string] $Tool, [string] $Kit, [switch] $Prepare, [switch] $VerifyOnly
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Add-Type -AssemblyName System.IO.Compression
if (-not [Environment]::Is64BitProcess -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64' -or
    $Tag -cnotmatch '^v[0-9]+\.[0-9]+\.[0-9]+$' -or $Commit -cnotmatch '^[a-f0-9]{40}$' -or
    $TrustedSha256 -notmatch '^[0-9a-f]{64}$') { throw 'INPUT' }

function Get-LocalHash([byte[]]$Data) {
    $sha = [Security.Cryptography.SHA256]::Create()
    try { [BitConverter]::ToString($sha.ComputeHash($Data)).Replace('-','').ToLowerInvariant() }
    finally { $sha.Dispose() }
}
function Read-LocalBytes($Name,$Max) {
    if ($Kit) {
        if ($contents.ContainsKey($Name)) { return ,$contents[$Name] }
        if (!$download) { throw 'MISSING_MATERIAL' }
        if ($Name -ne 'notice.json') {
            $contents[$Name]=Read-PublishedBytes $Name $Max
            return ,$contents[$Name]
        }
    }
    $p = Get-Item -LiteralPath (Join-Path $Materials $Name)
    if ($p.Length -gt $Max -or $p.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'SIZE_OR_LINK' }
    $stream=[IO.File]::OpenRead($p.FullName)
    try {
        if ($stream.Length -gt $Max) {throw 'SIZE_OR_LINK'}
        $localBytes=[IO.BinaryReader]::new($stream).ReadBytes([int]$stream.Length)
        if ($localBytes.Length -ne $stream.Length) {throw 'SHORT_READ'}
    } finally { $stream.Dispose() }
    $contents[$Name]=$localBytes
    return ,$localBytes
}
function Assert-LocalPositive($Value) {
    if (($Value -isnot [int] -and $Value -isnot [long]) -or $Value -le 0) { throw 'NUMBER' }
}
function Assert-LocalKeys($Value, [string[]] $Names) {
    if ($Value -isnot [pscustomobject] -or (Compare-Object -CaseSensitive $Names @($Value.psobject.Properties.Name))) { throw 'FIELDS' }
}
function Assert-LocalPin([byte[]]$Data,$Pin) {
    if (($Pin.size -isnot [long] -and $Pin.size -isnot [int]) -or $Pin.size -ne $Data.Length -or
        $Pin.sha256 -isnot [string] -or $Pin.sha256 -cne (Get-LocalHash $Data)) { throw 'FILE_DIGEST' }
}
function Read-LocalJson([byte[]]$Data) {
    # Publisher objects use literal ASCII keys. Reject duplicates before conversion.
    $json = [Text.UTF8Encoding]::new($false,$true).GetString($Data)
    if ($json.Contains('\')) { throw 'NON_CANONICAL_JSON' }
    $stack = [Collections.Stack]::new()
    foreach ($match in [regex]::Matches($json,'[{}]|"([^"]*)"\s*(:?)')) {
        if ($match.Value -eq '{') { $stack.Push(@{}) }
        elseif ($match.Value -eq '}') { [void]$stack.Pop() }
        elseif ($match.Groups[2].Value) {
            $key = $match.Groups[1].Value
            if (!$key -or $stack.Peek().ContainsKey($key)) { throw 'DUPLICATE_KEY' }
            $stack.Peek().Add($key,$true)
        }
    }
    if ($stack.Count) { throw 'OBJECT' }
    ConvertFrom-Json -InputObject $json
}
function Read-LocalMember($Entry,$Max) {
    if (!$Entry -or $Entry.Length -gt $Max -or ($Entry.ExternalAttributes -band 0x400) -or
        (($Entry.ExternalAttributes -band 0xF0000000) -eq 0xA0000000)) { throw 'MEMBER' }
    $buffer = [IO.MemoryStream]::new()
    $stream = $Entry.Open()
    try {
        $chunk = [byte[]]::new(65536)
        while (($n=$stream.Read($chunk,0,$chunk.Length)) -gt 0) {
            if ($buffer.Length+$n -gt $Entry.Length) { throw 'EXPANSION' }
            $buffer.Write($chunk,0,$n)
        }
        if ($buffer.Length -ne $Entry.Length) { throw 'SHORT_READ' }
        return ,$buffer.ToArray()
    } finally { $stream.Dispose(); $buffer.Dispose() }
}
function Assert-LocalParent($Path) {
    $parent = [IO.DirectoryInfo]::new($Path)
    while ($null -ne $parent) {
        if (!$parent.Exists -or ($parent.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'PARENT' }
        $parent = $parent.Parent
    }
}
$runtimeName='python-3.14.11-embed-amd64.zip'
$runtimeUrl="https://www.python.org/ftp/python/3.14.11/$runtimeName"
$kitItems=@('notice.json','qualification.json','SHA256SUMS.txt',"seedance-maintenance-$($Tag.Substring(1))-win_amd64.zip",$runtimeName)
$limits=@(4000000,4000000,4000000,100000000,12663205)
$contents=@{}
function Read-PersonalZip($Path) {
    $item=Get-Item -LiteralPath $Path
    if ($item.Length -gt 125000000 -or $item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'KIT_SIZE' }
    $stream=[IO.File]::OpenRead($item.FullName)
    try {
        $archive=[IO.Compression.ZipArchive]::new($stream,[IO.Compression.ZipArchiveMode]::Read)
        $result=@{}
        if ($archive.Entries.Count -ne $kitItems.Count) { throw 'KIT_COUNT' }
        foreach ($entry in $archive.Entries) {
            $i=[Array]::IndexOf($kitItems,$entry.FullName)
            if ($i -lt 0 -or $result.ContainsKey($entry.FullName)) { throw 'KIT_NAMES' }
            $result.Add($entry.FullName,(Read-LocalMember $entry $limits[$i]))
        }
        return $result
    } finally { $stream.Dispose() }
}
function Read-PublishedBytes([string]$Name,[int]$Max) {
    $runtime=$Name -ceq $runtimeName
    $base="https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/releases/download/$Tag/"
    $url=if ($runtime) {$runtimeUrl} else {$base+$Name}
    for ($attempt=0;$attempt -lt 4;$attempt++) {
        $uri=[Uri]$url
        if ($uri.Scheme -cne 'https' -or !$uri.IsDefaultPort -or $uri.UserInfo -or $uri.Fragment -or
            ($runtime -and $url -cne $runtimeUrl) -or
            (!$runtime -and $url -cne ($base+$Name) -and
             ($uri.Host -cne 'release-assets.githubusercontent.com' -or $uri.AbsolutePath -cnotmatch '^/github-production-release-asset/[0-9]+/[a-f0-9-]+$'))) {throw 'ORIGIN'}
        $req=[Net.HttpWebRequest]::CreateHttp($uri)
        $req.AllowAutoRedirect=$false
        $req.UseDefaultCredentials=$false
        $req.Timeout=60000
        $req.UserAgent='seedance-member'
        try { $response=$req.GetResponse() } catch { throw "DOWNLOAD_FAILED $Name" }
        try {
            if ([int]$response.StatusCode -in 301,302,303,307,308) {
                $url=$response.Headers['Location']
                continue
            }
            if ([int]$response.StatusCode -ne 200 -or $response.ContentLength -gt $Max) {throw 'DOWNLOAD_LIMIT'}
            $inputStream=$response.GetResponseStream()
            $buffer=[IO.MemoryStream]::new()
            $chunk=[byte[]]::new(65536)
            while (($n=$inputStream.Read($chunk,0,$chunk.Length)) -gt 0) {
                if ($buffer.Length+$n -gt $Max) {throw 'DOWNLOAD_LIMIT'}
                $buffer.Write($chunk,0,$n)
            }
            return ,$buffer.ToArray()
        } finally { $response.Dispose() }
    }
    throw 'REDIRECT_LIMIT'
}
function Write-PersonalZip {
    $tmp=$Kit+'.'+[Guid]::NewGuid().ToString('N')+'.partial'
    $writer=[IO.File]::Open($tmp,'CreateNew','Write','None')
    try {
        try {
            $arc=[IO.Compression.ZipArchive]::new($writer,[IO.Compression.ZipArchiveMode]::Create)
            foreach ($name in $kitItems) {
                $file=$arc.CreateEntry($name,[IO.Compression.CompressionLevel]::NoCompression).Open()
                try { $file.Write($contents[$name],0,$contents[$name].Length) } finally { $file.Dispose() }
            }
            $arc.Dispose()
        } finally { $writer.Dispose() }
        $again=Read-PersonalZip $tmp
        foreach ($name in $kitItems) {
            if ((Get-LocalHash $again[$name]) -cne (Get-LocalHash $contents[$name])) {throw 'KIT_CHANGED'}
        }
        [IO.File]::Move($tmp,$Kit)
    } finally { if ([IO.File]::Exists($tmp)) { [IO.File]::Delete($tmp) } }
}
if ($Kit) {
    $systemPS=Join-Path ([Environment]::SystemDirectory) 'WindowsPowerShell\v1.0\powershell.exe'
    if ([Diagnostics.Process]::GetCurrentProcess().MainModule.FileName -ne $systemPS) {throw 'SYSTEM_POWERSHELL_REQUIRED'}
    if ($Prepare -and $VerifyOnly) { throw 'ONE_MODE_REQUIRED' }
}
if (($Prepare -or $VerifyOnly) -and !$Kit) {throw 'KIT_REQUIRED'}
$download=$Prepare -and !(Test-Path -LiteralPath $Kit)
if ($Kit) {
    if ($Kit -notmatch '^[A-Za-z]:\\' -or [IO.Path]::GetFullPath($Kit) -cne $Kit -or $Kit -notlike '*.zip') {throw 'KIT_PATH'}
    Assert-LocalParent ([IO.Path]::GetDirectoryName($Kit))
    if ($download) {
        Assert-LocalParent $Materials
        if ([IO.DriveInfo]::new($Kit.Substring(0,3)).AvailableFreeSpace -lt 125000000) {throw 'SPACE'}
    } else { $contents=Read-PersonalZip $Kit }
}
$bytes = Read-LocalBytes 'notice.json' 4000000
if ((Get-LocalHash $bytes) -ne $TrustedSha256) { throw 'UNTRUSTED_NOTICE' }
$notice = Read-LocalJson $bytes
Assert-LocalKeys $notice ('publisher repository tag sha run_id attempt workflow_sha release_id jobs approvals bootstrap bootstrap_sha256 assets status scope'.Split(' '))
foreach ($id in 'run_id','attempt','release_id') { Assert-LocalPositive $notice.$id }
Assert-LocalKeys $notice.jobs ('qualify regression candidate release-quality draft publish'.Split(' '))
if ($notice.publisher -cne 'tsyecommercialdesigner-cloud' -or $notice.workflow_sha -cnotmatch '^[a-f0-9]{40}$' -or
    $notice.bootstrap_sha256 -cnotmatch '^[a-f0-9]{64}$' -or $notice.approvals -isnot [array] -or $notice.approvals.Count -ne 2 -or
    $notice.bootstrap -cne "https://raw.githubusercontent.com/$($notice.repository)/$Commit/maintenance/src/seedance_maintenance/bootstrap.py") { throw 'IDENTITY' }
Assert-LocalKeys $notice.scope ('regression installs sources uv rollback github_api'.Split(' '))
if ($notice.scope.regression -cne 'full' -or $notice.scope.rollback -cne 'offline' -or
    $notice.scope.github_api -cne 'zero' -or $notice.scope.installs -isnot [array] -or
    ($notice.scope.installs -join ',') -cne 'sdist,wheel' -or $notice.scope.sources -isnot [array] -or
    ($notice.scope.sources -join ',') -cne 'v0.1.0,v0.1.1,v0.1.2' -or $notice.scope.uv -isnot [array] -or
    ($notice.scope.uv -join ',') -cne '0.12.9,0.12.8') { throw 'SCOPE' }
$version = $Tag.Substring(1)
$zipName = "seedance-maintenance-$version-win_amd64.zip"
$required = @($zipName,'qualification.json','SHA256SUMS.txt',"zhenzhen_seedancevideo_mcp-$version.tar.gz","zhenzhen_seedancevideo_mcp-$version-py3-none-any.whl")
if ($notice.repository -cne 'tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp' -or
    $notice.tag -cne $Tag -or $notice.sha -cne $Commit -or $notice.status -cne 'published' -or
    ($notice.approvals -join ',') -cne 'release-draft,release-publish' -or
    (Compare-Object -CaseSensitive $required @($notice.assets.psobject.Properties.Name))) { throw 'RELEASE' }
foreach ($asset in $required) {
    $pin = $notice.assets.$asset
    Assert-LocalKeys $pin @('size','sha256')
    Assert-LocalPositive $pin.size
    if ($pin.sha256 -isnot [string] -or $pin.sha256 -cnotmatch '^[a-f0-9]{64}$') { throw 'HASH' }
}
foreach ($job in 'qualify' ,'regression','candidate','release-quality','draft','publish') {
    if ($notice.jobs.$job -cne 'success') { throw 'JOBS' }
}
$proofBytes = Read-LocalBytes 'qualification.json' 4000000
Assert-LocalPin $proofBytes $notice.assets.'qualification.json'
$proof = Read-LocalJson $proofBytes
foreach ($key in 'repository','sha','tag','run_id','attempt','workflow_sha') {
    if ($proof.$key.GetType() -ne $notice.$key.GetType() -or $proof.$key -cne $notice.$key) { throw 'BATCH' }
}
Assert-LocalKeys $proof.files @($required | Where-Object { $_ -ne 'qualification.json' })
Assert-LocalPositive $proof.schema
if ($proof.schema -is [string] -or $proof.schema -ne 5 -or $proof.version -cne $version -or
    $proof.main.merged -cne $Commit -or $proof.main.conclusion -cne 'success') { throw 'QUALIFICATION' }
$sums = Read-LocalBytes 'SHA256SUMS.txt' 4000000
Assert-LocalPin $sums $notice.assets.'SHA256SUMS.txt'
$lines = [Text.Encoding]::ASCII.GetString($sums).TrimEnd().Split([char]10)
if ($lines.Length -ne 3) { throw 'SUMS' }
foreach ($name in $required) {
    if ($name -eq 'qualification.json') { continue }
    $ref = $proof.files.$name
    Assert-LocalPositive $ref.size
    if ($ref.size -ne $notice.assets.$name.size -or $ref.sha256 -cne $notice.assets.$name.sha256 -or
       ($name -ne 'SHA256SUMS.txt' -and $lines -cnotcontains ($ref.sha256+'  '+$name))) { throw 'BATCH_ASSETS' }
}
$raw = Read-LocalBytes $zipName 100000000
Assert-LocalPin $raw $notice.assets.$zipName
$zip = [IO.Compression.ZipArchive]::new([IO.MemoryStream]::new($raw,$false))
$seen = @{}
$total = 0
foreach ($entry in $zip.Entries) {
    $total += $entry.Length
    if ($seen.ContainsKey($entry.FullName) -or $total -gt 150000000 -or $zip.Entries.Count -ge 200 -or
        $entry.FullName -cnotmatch '^(manifest\.json|matrix\.json|LICENSES\.txt|application\.json|member\.ps1|(runtime|service|tool)\.zip|wheels/[a-zA-Z0-9_.+-]+\.whl)$') { throw 'ZIP_LAYOUT' }
    $seen.Add($entry.FullName,$true)
}
$index = Read-LocalJson (Read-LocalMember $zip.GetEntry('manifest.json') 4000000)
Assert-LocalKeys $index @($seen.Keys | Where-Object { $_ -ne 'manifest.json' })
foreach ($entry in $zip.Entries) {
    $key=$entry.FullName
    if ($key -ne 'manifest.json') { Assert-LocalPin (Read-LocalMember $entry 100000000) $index.$key }
}
$meta = Read-LocalJson (Read-LocalMember $zip.GetEntry('application.json') 4000000)
$entryName=if ($Kit) {'member.ps1'} else {'runtime.zip'}
$layout=if ($Kit) {'application-v2'} else {'application-v1'}
if (($Kit -and $seen.ContainsKey('runtime.zip')) -or (!$Kit -and $seen.ContainsKey('member.ps1'))) {throw 'LAYOUT'}
foreach ($member in 'service.zip',$entryName,'tool.zip','application.json','matrix.json','LICENSES.txt') {
    if (!$seen.ContainsKey($member)) { throw 'MISSING_MEMBER' }
}
if ($meta.identities.service.wheel -cne $proof.files."zhenzhen_seedancevideo_mcp-$version-py3-none-any.whl".sha256 -or
    $meta.version -cne $version -or $meta.format -cne $layout -or $meta.platform -cne 'win_amd64' -or
    $meta.tag -cne $Tag -or $meta.commit -cne $Commit -or
    $index.'matrix.json'.sha256 -cne $proof.matrix_sha256) { throw 'APPLICATION_ID' }
$wheel = "wheels/zhenzhen_seedance_maintenance-$version-py3-none-any.whl"
Assert-LocalKeys $meta.parts @('runtime','service','tool')
Assert-LocalKeys $meta.files @('runtime','service','tool')
$expectedWheels = @($wheel)
if ($Kit) {
    foreach ($dep in $meta.git_wheels.psobject.Properties) {
        $member='wheels/'+$dep.Name
        if ($index.$member.sha256 -cne $dep.Value) {throw 'DEPENDENCY_HASH'}
        $expectedWheels+=$member
    }
} else {
    foreach ($dep in $meta.inputs.tool.psobject.Properties) {
        $member='wheels/'+$dep.Name
        if ('sha256:' + $index.$member.sha256 -cne $dep.Value.hash) {throw 'DEPENDENCY_HASH'}
        $expectedWheels+=$member
    }
}
$actualWheels = @($seen.Keys | Where-Object { $_ -clike 'wheels/*' })
if ($actualWheels.Count -ne $expectedWheels.Count -or
    @($expectedWheels | Where-Object { $_ -cnotin $actualWheels }).Count) { throw 'WHEEL_SET' }
$toolBytes = Read-LocalMember $zip.GetEntry($wheel) 100000000
if ((Get-LocalHash $toolBytes) -cne $meta.identities.tool.wheel) { throw 'TOOL_WHEEL' }
$toolWheel = [IO.Compression.ZipArchive]::new([IO.MemoryStream]::new($toolBytes,$false))
try {
    $matrixEntries = @($toolWheel.Entries | Where-Object { $_.FullName -eq 'seedance_maintenance/matrix.json' })
    if ($matrixEntries.Count -ne 1) { throw 'MATRIX' }
    Assert-LocalPin (Read-LocalMember $matrixEntries[0] 4000000) $index.'matrix.json'
} finally { $toolWheel.Dispose() }
function Test-Component([string]$role,[bool]$Extract) {
    $official=$Kit -and $role -eq 'runtime'
    if ($official) { $part=$runtimeBytes } else { $part = Read-LocalMember $zip.GetEntry("$role.zip") 100000000 }
    Assert-LocalPin $part $meta.parts.$role
    $inner = [IO.Compression.ZipArchive]::new([IO.MemoryStream]::new($part,$false))
    $total=0
    $innerNames=@{}
    $parents=@{}
    $pins=$meta.files.$role
    $allowed=[Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
    foreach ($n in $pins.psobject.Properties.Name) { [void]$allowed.Add($n) }
    if ($inner.Entries.Count -gt 3000 -or $inner.Entries.Count -ne @($pins.psobject.Properties.Name).Count) { throw 'COUNT' }
    foreach ($entry in $inner.Entries) {
        $key = $entry.FullName
        if ($innerNames.ContainsKey($key) -or !$allowed.Contains($key) -or
            (!($official -and $key -ceq 'python314.zip') -and $key -match '(?:^|/)(?:[.](env|git|venv|pytest_cache|cache)|__pycache__|manual[.]local[.]md|credentials[.]json)(?:/|$)|[.](zip|whl|tar|gz|7z|rar|pfx|key|pem|sqlite3|sqlite3-wal|sqlite3-shm|pyc|mp4|mov|db)$')) { throw 'UNDECLARED' }
        $pieces=$key.Split([char]47)
        $parent=''
        if ($parents.ContainsKey($key)) { throw 'COLLISION' }
        for ($j=0;$j -lt $pieces.Count-1;$j++) {
            $parent=($parent+'/'+$pieces[$j]).TrimStart('/')
            if ($innerNames.ContainsKey($parent)) { throw 'COLLISION' }
            $parents[$parent]=$true
        }
        $innerNames.Add($key,$true)
        $total += $entry.Length
        if ($total -gt 100000000 -or $key -match '[\\:~<>|?*\x00-\x1f"]|(^|/)(/|$)|[. ](/|$)|(^|/)(CON|PRN|AUX|NUL|COM[0-9\u00b9\u00b2\u00b3]|LPT[0-9\u00b9\u00b2\u00b3])(\.|/|$)') { throw 'INNER_PATH' }
        $file = Read-LocalMember $entry 24000000
        if ($official) {
            Assert-LocalPin $file $meta.original.$key
            if ($key -ceq 'python314._pth') {
                $file=[Text.Encoding]::ASCII.GetBytes("python314.zip`n.`nLib/site-packages`nLib/site-packages/win32`nLib/site-packages/win32/lib`n")
            }
        }
        Assert-LocalPin $file $pins.$key
        if (!$Extract) { continue }
        $target=[IO.Path]::Combine($Tool,$key)
        $dir=[IO.Path]::GetDirectoryName($target)
        $ancestor=$Tool
        for ($j=0;$j -lt $pieces.Count-1;$j++) {
            $ancestor=[IO.Path]::Combine($ancestor,$pieces[$j])
            $null=[IO.Directory]::CreateDirectory($ancestor)
            Assert-LocalParent $ancestor
        }
        Assert-LocalParent $dir
        $writer=[IO.File]::Open($target,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
        try { $writer.Write($file,0,$file.Length) } finally { $writer.Dispose() }
        Assert-LocalPin ([IO.File]::ReadAllBytes($target)) $pins.$key
    }
    $inner.Dispose()
}
if ($Kit) {
    $info=$meta.inputs.runtime
    if ($info.url -cne $runtimeUrl -or $info.version -cne '3.14.11' -or $info.platform -cne 'win_amd64' -or
        $info.abi -cne 'cp314' -or $info.size -ne 12663205 -or $info.sha256 -cne '52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964') {throw 'OFFICIAL_RUNTIME'}
    $runtimeBytes=Read-LocalBytes $runtimeName 12663205
    Assert-LocalPin $runtimeBytes $info
    Assert-LocalPin $runtimeBytes $meta.parts.runtime
    Assert-LocalPin (Read-LocalMember $zip.GetEntry('member.ps1') 1000000) $meta.bootstrap
    if ($meta.identities.tool.abi -cne 'cp314' -or $meta.identities.service.abi -cne 'cp314') {throw 'ROLE_ABI'}
    foreach ($partName in 'service','tool') {
        $partFile=$partName+'.zip'
        if ($meta.parts.$partName.sha256 -cne $index.$partFile.sha256 -or
            $meta.parts.$partName.size -ne $index.$partFile.size) { throw 'PART_CHANGED' }
    }
    # Validate all inner pins before persisting materials or publishing a personal ZIP.
    foreach ($component in 'runtime','service','tool') { Test-Component $component $false }
    if ($Prepare -or $VerifyOnly) {
        $zip.Dispose()
        if ($download) { Write-PersonalZip }
        $kitHash=(Get-FileHash -LiteralPath $Kit -Algorithm SHA256).Hash
        # Only verified identifiers and hashes enter the command. Paths are local to the target PC.
        $recheck={
    param($Tag,$Commit,$NoticeHash,$EntryHash,$KitHash)
    $ErrorActionPreference='Stop'
    $system=Join-Path ([Environment]::SystemDirectory) 'WindowsPowerShell\v1.0\powershell.exe'
    if ([Diagnostics.Process]::GetCurrentProcess().MainModule.FileName -ne $system) { throw 'SYSTEM_POWERSHELL_REQUIRED' }
    $entryPath=Read-Host 'External application_bootstrap.ps1 path'
    $kitPath=Read-Host 'Personal ZIP path'
    if ($entryPath -notmatch '^[A-Za-z]:\\' -or $kitPath -notmatch '^[A-Za-z]:\\') { throw 'LOCAL_PATH_REQUIRED' }
    $bytes=[IO.File]::ReadAllBytes($entryPath)
    $sha=[Security.Cryptography.SHA256]::Create()
    try { $actual=[BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-','').ToLowerInvariant() }
    finally { $sha.Dispose() }
    if ($actual -cne $EntryHash) { throw 'ENTRY_DIGEST' }
    if ((Get-FileHash -LiteralPath $kitPath -Algorithm SHA256).Hash -ne $KitHash) { throw 'KIT_DIGEST' }
    $entry=[scriptblock]::Create([Text.UTF8Encoding]::new($false,$true).GetString($bytes))
    & $entry -VerifyOnly -Kit $kitPath -Tag $Tag -Commit $Commit -TrustedSha256 $NoticeHash -Materials ([IO.Path]::GetDirectoryName($kitPath))
}
        [pscustomobject]@{
            Tag=$Tag
            Platform=$meta.platform
            Path=$Kit
            SHA256=$kitHash
            Verify="& {$recheck} '$Tag' '$Commit' '$TrustedSha256' '$($meta.bootstrap.sha256)' '$kitHash'"
        }
        return
    }
    if ($Materials -notmatch '^[A-Za-z]:\\' -or [IO.Path]::GetFullPath($Materials) -cne $Materials -or (Test-Path -LiteralPath $Materials)) {throw 'NEW_MATERIALS_REQUIRED'}
    if (!$Tool -or $Tool -notmatch '^[A-Za-z]:\\' -or [IO.Path]::GetFullPath($Tool) -cne $Tool -or
        $Materials -eq $Tool -or (Test-Path -LiteralPath $Tool)) { throw 'NEW_PRIVATE_TOOL_REQUIRED' }
    Assert-LocalParent ([IO.Path]::GetDirectoryName($Tool))
    Assert-LocalParent ([IO.Path]::GetDirectoryName($Materials))
    $null=New-Item -ItemType Directory -Path $Materials
    foreach ($name in $kitItems) {
        $target=[IO.Path]::Combine($Materials,$name)
        $out=[IO.File]::Open($target,'CreateNew','Write','None')
        try {$out.Write($contents[$name],0,$contents[$name].Length)} finally {$out.Dispose()}
        if ((Get-LocalHash ([IO.File]::ReadAllBytes($target))) -cne (Get-LocalHash $contents[$name])) {throw 'KIT_CHANGED'}
    }
}
if ($Tool -notmatch '^[A-Za-z]:\\' -or [IO.Path]::GetFullPath($Tool) -ne $Tool -or
    (Test-Path -LiteralPath $Tool)) { throw 'NEW_PRIVATE_TOOL_REQUIRED' }
Assert-LocalParent ([IO.Path]::GetDirectoryName($Tool))
$null = New-Item -ItemType Directory -Path $Tool
foreach ($role in 'runtime','tool') { Test-Component $role $true }
$zip.Dispose()
foreach ($role in 'runtime','tool') {
    $pins=$meta.files.$role
    foreach ($key in $pins.psobject.Properties.Name) {
        $actual=Get-Item -Force -LiteralPath ([IO.Path]::Combine($Tool,$key))
        if ($actual.Attributes -band [IO.FileAttributes]::ReparsePoint) {throw 'LINK'}
        Assert-LocalParent $actual.DirectoryName
        Assert-LocalPin ([IO.File]::ReadAllBytes($actual.FullName)) $pins.$key
    }
}
if (@(Get-ChildItem -Force -Recurse -File -LiteralPath $Tool).Count -ne
    (@($meta.files.runtime.psobject.Properties.Name).Count+@($meta.files.tool.psobject.Properties.Name).Count)) {throw 'TOOL_SET'}
Write-Output 'TOOL_VERIFIED'
