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
    } elseif ($_.ProviderName -eq 'Microsoft-Windows-Kernel-Network' -and $_.Id -in 12,28,42,58) {
        # Payload PID owns the socket. The event header may belong to a kernel worker.
        $record = $_
        $data = @(([xml]$record.ToXml()).Event.EventData.Data)
        $values = $record.Properties
        $fields = @{}
        if ($record.Version -ne 0 -or $data.Count -ne $values.Count) { throw 'Unknown transport template' }
        for ($i = 0; $i -lt $data.Count; $i++) {
            $key = $data[$i].Name
            if ($key -in 'PID','daddr','dport') {
                if ($fields.ContainsKey($key)) { throw 'Ambiguous transport field' }
                $fields[$key] = $values[$i].Value
            }
        }
        if ($fields.PID -isnot [uint32] -or $fields.dport -isnot [uint16]) { throw 'Invalid transport metadata' }
        # Reconstruct wire bytes from raw little-endian Windows event properties.
        $port = [BitConverter]::GetBytes($fields.dport)
        if ($record.Id -in 12,42 -and $fields.daddr -is [uint32]) {
            $raw = [byte[]](@(2,0) + $port + [BitConverter]::GetBytes($fields.daddr) + [byte[]]::new(8))
        } elseif ($record.Id -in 28,58 -and $fields.daddr -is [byte[]] -and $fields.daddr.Length -eq 16) {
            $raw = [byte[]](@(23,0) + $port + [byte[]]::new(4) + $fields.daddr + [byte[]]::new(4))
        } else { throw 'Invalid transport destination' }
        $row = @('transport',$fields.PID,$record.Id,@{address=[Convert]::ToHexString($raw);ticks=$record.TimeCreated.ToUniversalTime().Ticks})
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
        $row = @('socket',$record.ProcessId,$record.Id,@{address=$hex;ticks=$record.TimeCreated.ToUniversalTime().Ticks;phase=$phase;status=$status})
        ConvertTo-Json -InputObject $row -Compress
    }
}
