# Start electron.exe through WMI, so that its parent has no console either.
$ErrorActionPreference = 'Stop'
$jorn = 'J' + [char]0xF8 + 'rn'; $cjk = -join ([char]0x5199, [char]0x771F)
$start = "C:\Users\$jorn\bin;%USERPROFILE%\tools;D:\$cjk\bin;C:\a b\c"
$root = Join-Path $env:RUNNER_TEMP 'pathtest'; New-Item -ItemType Directory -Force $root | Out-Null
Copy-Item verify\path_main.js "$root\main.js"
'{"name":"pathtest","version":"1.0.0","main":"main.js"}' | Set-Content "$root\package.json" -Encoding ascii
$electron = (Resolve-Path electron\node_modules\electron\dist\electron.exe).Path
$shim = (Resolve-Path electron\dist\cliShim.js).Path
$bad = 0
function Check($name, $ok, $detail) { "CHECK $(if ($ok) {'ok  '} else {'FAIL'}) $name $detail"; if (-not $ok) { $script:bad++ } }
foreach ($case in @(@{n='expand'; k='ExpandString'; v=$start}, @{n='plain'; k='String'; v='C:\only'}, @{n='none'; k=$null; v=$null})) {
  Remove-ItemProperty HKCU:\Environment -Name Path -ErrorAction SilentlyContinue
  if ($case.v) { New-ItemProperty HKCU:\Environment -Name Path -PropertyType $case.k -Value $case.v -Force | Out-Null }
  $dir = "C:\Users\$jorn\AppData\Local\PixlStash\bin"
  $out = "$root\$($case.n).json"
  $cmd = "`"$electron`" --no-sandbox `"$root`" `"$shim`" `"$dir`" `"$out`""
  $r = Invoke-CimMethod Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd; CurrentDirectory = $root }
  "started $($case.n): return $($r.ReturnValue) pid $($r.ProcessId)"
  for ($i = 0; $i -lt 90 -and -not (Test-Path $out); $i++) { Start-Sleep 1 }
  if (-not (Test-Path $out)) { Check "$($case.n) finished" $false ''; continue }
  Start-Sleep 1
  Get-Content $out -Encoding utf8
  $j = Get-Content $out -Raw -Encoding utf8 | ConvertFrom-Json
  $e = $j.afterEnable | ConvertFrom-Json; $a = $j.afterAgain | ConvertFrom-Json
  $want = if ($case.v) { "$($case.v);$dir" } else { $dir }
  Check "$($case.n) switched on" ($j.enable -eq $true) $j.enable
  Check "$($case.n) old entries kept, ours added" ($e.v -ceq $want) $e.v
  Check "$($case.n) type kept" ($e.k -eq $(if ($case.k) { $case.k } else { 'ExpandString' })) $e.k
  Check "$($case.n) second time adds nothing" ($a.v -ceq $want) $a.v
  Check "$($case.n) switched off" ($j.disable -eq $false) $j.disable
  $now = (Get-Item HKCU:\Environment).GetValue('Path', $null, 'DoNotExpandEnvironmentNames')
  Check "$($case.n) back to the start" ($now -ceq $case.v) $now
  Check "$($case.n) no warning" (@($j.lines).Count -eq 0) "$($j.lines)"
}
"RESULT $(if ($bad) {'red'} else {'green'})"
exit $bad
