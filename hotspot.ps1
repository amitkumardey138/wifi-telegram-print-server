# Keeps the Windows "Mobile hotspot" switched on (so phones can always reach the print page).
# start.bat runs this hidden in the background. Delete this file if you don't use the hotspot.
# Log: hotspot.log in the same folder.

$log = Join-Path $PSScriptRoot "hotspot.log"
function Log($msg) {
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $msg"
    Add-Content -Path $log -Value $line
    # keep the log small
    $lines = Get-Content $log -ErrorAction SilentlyContinue
    if ($lines.Count -gt 200) { $lines | Select-Object -Last 100 | Set-Content $log }
}

Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($task, $type) {
    $t = $asTaskGeneric.MakeGenericMethod($type).Invoke($null, @($task))
    $t.Wait(-1) | Out-Null
    $t.Result
}
[void][Windows.Networking.Connectivity.NetworkInformation, Windows.Networking.Connectivity, ContentType = WindowsRuntime]
[void][Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager, Windows.Networking.NetworkOperators, ContentType = WindowsRuntime]
[void][Windows.Networking.NetworkOperators.NetworkOperatorTetheringOperationResult, Windows.Networking.NetworkOperators, ContentType = WindowsRuntime]

# only one keeper at a time
$mutex = New-Object System.Threading.Mutex($false, "Global\PrintServerHotspotKeeper")
if (-not $mutex.WaitOne(0)) { exit }

Log "hotspot keeper started"
$lastState = ""
while ($true) {
    try {
        $profile = [Windows.Networking.Connectivity.NetworkInformation]::GetInternetConnectionProfile()
        if ($null -eq $profile) {
            if ($lastState -ne "nointernet") { Log "waiting: the laptop's Wi-Fi/internet is not connected yet" }
            $lastState = "nointernet"
        } else {
            $mgr = [Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager]::CreateFromConnectionProfile($profile)
            $state = $mgr.TetheringOperationalState   # 1 = On, 2 = Off, 3 = changing
            if ($state -eq 1) {
                if ($lastState -ne "on") { Log "hotspot is ON" }
                $lastState = "on"
            } elseif ($state -ne 3) {
                $r = Await ($mgr.StartTetheringAsync()) ([Windows.Networking.NetworkOperators.NetworkOperatorTetheringOperationResult])
                Log "hotspot was off -> turning on: $($r.Status) $($r.AdditionalErrorMessage)"
                $lastState = "started"
            }
        }
    } catch {
        Log "error: $($_.Exception.Message)"
        $lastState = "error"
    }
    Start-Sleep -Seconds 60
}
