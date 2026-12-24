param($EntryHash,$NoticeHash,$Tag,$Commit)
$ErrorActionPreference='Stop'
if (![Security.Principal.WindowsIdentity]::GetCurrent().IsSystem -or $env:USERPROFILE -notlike '*systemprofile' -or
    $env:GITHUB_TOKEN -or $env:GH_TOKEN -or $env:GITHUB_WORKSPACE -or
    (Get-Command git,uv,gh,python,pwsh,git-credential-manager -ErrorAction SilentlyContinue)) {throw 'GUEST'}
if (Test-Path -LiteralPath 'C:\Input\index.json') {
    $exe=Join-Path 'C:\Input' ("Seedance-Setup-"+$Tag.Substring(1)+"-win_amd64.exe")
    if ((Get-FileHash -LiteralPath $exe).Hash -ne $EntryHash) {throw 'EXE'}
    '3' | & $exe --sandbox-rehearsal $NoticeHash
    if ($LASTEXITCODE) {throw 'EXE_PREPARE'}
    $requests=Get-Content -Raw -LiteralPath 'C:\Results\requests.json'|ConvertFrom-Json
    $kit=(Get-FileHash -LiteralPath 'C:\Results\kit.zip').Hash.ToLowerInvariant()
    @{system=[Environment]::OSVersion.VersionString;transport=@($requests);kit=$kit;entry=$EntryHash;notice=$NoticeHash} |
        ConvertTo-Json | Set-Content -Encoding utf8 -LiteralPath C:\Results\assembly.json
    return
}
$path='C:\Input\trusted.txt'
if ((Get-FileHash $path).Hash -ne $EntryHash) {throw 'ENTRY'}
$source=[IO.File]::ReadAllText($path)
$requests=[Collections.Generic.List[string]]::new()
# Substitute the three frozen candidate assets only. Keep the official HTTPS request.
$point='$req=[Net.HttpWebRequest]::CreateHttp($uri)'
if ($source.Split([string[]]@($point),[StringSplitOptions]::None).Length -ne 2) {throw 'TRANSPORT'}
$transport=@'
$requests.Add($Name)
if (!$runtime) {
    if ($Name -cnotin @('SHA256SUMS.txt','qualification.json',$zipName)) {throw 'ASSET'}
    return ,([IO.File]::ReadAllBytes((Join-Path 'C:\Input' $Name)))
}
'@
$entry=[scriptblock]::Create($source.Replace($point,$transport+[Environment]::NewLine+$point))
$kit='C:\kit.zip'
$argsMap=@{Materials='C:\Input';TrustedSha256=$NoticeHash;Tag=$Tag;Commit=$Commit;Kit=$kit}
$prepared=& $entry @argsMap -Prepare
$checked=& ([scriptblock]::Create($source)) @argsMap -VerifyOnly
if ($prepared.SHA256 -ne $checked.SHA256 -or $prepared.Tag -cne $Tag) {throw 'RECHECK'}
Copy-Item -LiteralPath $kit -Destination 'C:\Results\kit.zip'
@{system=[Environment]::OSVersion.VersionString;transport=$requests.ToArray();kit=$checked.SHA256.ToLowerInvariant();entry=$EntryHash;notice=$NoticeHash} |
    ConvertTo-Json | Set-Content -Encoding utf8 -LiteralPath C:\Results\assembly.json
