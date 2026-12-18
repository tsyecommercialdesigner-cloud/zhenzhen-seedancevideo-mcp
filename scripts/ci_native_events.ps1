param([Parameter(Mandatory)][string]$TracePath)
$ErrorActionPreference = 'Stop'
# Do not serialize event messages, command lines, tokens or packet contents.
Get-WinEvent -Path $TracePath -Oldest | ForEach-Object {
    if ($_.ProviderName -eq 'Microsoft-Windows-Kernel-Process' -and $_.Id -in 1,2) {
        $fields = @{}
        foreach ($item in ([xml]$_.ToXml()).Event.EventData.Data) {
            $fields[$item.Name] = $item.InnerText
        }
        if ($_.Id -eq 1) {
            $row = @('start',[long]$fields.ProcessID,[long]$fields.ParentProcessID,[IO.Path]::GetFileName($fields.ImageName))
        } else {
            $row = @('end',[long]$fields.ProcessID,0,'')
        }
        ConvertTo-Json -InputObject $row -Compress
    } elseif ($_.ProviderName -eq 'Microsoft-Windows-Winsock-AFD' -and $_.Id -in 1018,1021,1007,1013) {
        $address = $_.Properties[-1].Value
        if ($address.Length -gt 0) {
            $row = @('socket',$_.ProcessId,$_.Id,[Convert]::ToHexString([byte[]]$address))
            ConvertTo-Json -InputObject $row -Compress
        }
    }
}
