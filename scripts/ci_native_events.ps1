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
        # Use template field names, not the final property or the Process pointer.
        $record = $_
        $data = @(([xml]$record.ToXml()).Event.EventData.Data)
        $values = $record.Properties
        $fields = @{}
        for ($i = 0; $i -lt $data.Count; $i++) {
            $key = $data[$i].Name
            if ($key -in 'Address','AddressLen','EnterExit','Status') {
                if ($fields.ContainsKey($key)) { throw 'Ambiguous AFD field' }
                $fields[$key] = $values[$i].Value
            }
        }
        $address = $fields.Address
        $hex = ''
        if ($address -is [byte[]] -and $address.Length -in 16,28 -and
            $fields.AddressLen -eq $address.Length -and $data.Count -eq $values.Count) {
            $hex = [Convert]::ToHexString($address)
        }
        $phase = switch ($fields.EnterExit) { 0 {'0'} 1 {'1'} default {'unknown'} }
        $status = switch ($fields.Status) {
            0 {'zero'} 259 {'pending'} $null {'unknown'} default {'nonzero'}
        }
        $row = @('socket',$record.ProcessId,$record.Id,@{address=$hex;phase=$phase;status=$status})
        ConvertTo-Json -InputObject $row -Compress
    }
}
