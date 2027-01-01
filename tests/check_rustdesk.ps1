# Runs the two RustDesk scripts of Tactical RMM on this Windows computer, which has to be a throwaway one.
$ErrorActionPreference = 'Stop'
$files = Join-Path $PSScriptRoot '..\roles\tactical_rmm\files'
$defaults = Get-Content (Join-Path $PSScriptRoot '..\roles\tactical_rmm\defaults\main.yml') -Raw
function Get-Setting($name) { [regex]::Match($defaults, "(?m)^tactical_rmm_role_rustdesk_client_${name}: `"(.+)`"").Groups[1].Value }
$version = Get-Setting 'version'
$key = 'b2theS10aGlzLWlzLW5vdC1hLXJlYWwta2V5ISEhISE='
$body = (Get-Content (Join-Path $files 'rustdesk_install.ps1') -Raw).
    Replace('@@ID_SERVER@@', '127.0.0.1:21126').Replace('@@RELAY_SERVER@@', '127.0.0.1:21127').Replace('@@KEY@@', $key).
    Replace('@@VERSION@@', $version).Replace('@@SHA256_X86_64@@', (Get-Setting 'sha256_x86_64')).Replace('@@SHA256_X86@@', (Get-Setting 'sha256_x86'))
$install = Join-Path $env:TEMP 'rustdesk-install-test.ps1'
Set-Content $install $body
$script:failed = 0
function Test-Result($name, $good, $detail) {
    if ($good) { "PASS  $name" } else { "FAIL  ${name}: $detail"; $script:failed = 1 }
}
# Tactical RMM runs scripts with Windows PowerShell, and saves the last line only when there is no error output
function Invoke-Script($file) {
    $errors = Join-Path $env:TEMP 'rustdesk-errors.txt'
    $ErrorActionPreference = 'Continue'
    $lines = @(powershell.exe -NoProfile -ExecutionPolicy Bypass -File $file 2> $errors)
    return @{ code = $LASTEXITCODE; lines = $lines; last = [string]($lines | Select-Object -Last 1); errors = [string](Get-Content $errors -Raw) }
}
$exe = "$env:ProgramFiles\RustDesk\RustDesk.exe"

$first = Invoke-Script $install
Test-Result 'the install script works' ($first.code -eq 0 -and -not $first.errors.Trim()) "$($first.code) $($first.lines) $($first.errors)"
Test-Result 'it prints the ID last' ($first.last -match '^\d{6,12}$') $first.last
Test-Result 'the service runs' ((Get-Service RustDesk).Status -eq 'Running') ''
Test-Result 'RustDesk has the server' ((& $exe --option custom-rendezvous-server | Out-String).Trim() -eq '127.0.0.1:21126') ''
Test-Result 'RustDesk has the relay' ((& $exe --option relay-server | Out-String).Trim() -eq '127.0.0.1:21127') ''
Test-Result 'RustDesk has the key' ((& $exe --option key | Out-String).Trim() -eq $key) ''
$again = Invoke-Script $install
Test-Result 'a second run changes nothing' ($again.code -eq 0 -and $again.last -eq $first.last -and $again.lines[0] -match [regex]::Escape("was $version")) "$($again.lines) $($again.errors)"

$password = Join-Path $files 'rustdesk_password.ps1'
$env:RUSTDESK_PASSWORD = ''
$new = Invoke-Script $password
Test-Result 'the password script makes a password' ($new.code -eq 0 -and $new.last -match '^[A-Za-z0-9]{16}$' -and -not $new.errors.Trim()) "$($new.code) $($new.errors)"
$env:RUSTDESK_PASSWORD = 'Saved-Password-1'
$saved = Invoke-Script $password
Test-Result 'it keeps a saved password' ($saved.code -eq 0 -and $saved.last -eq 'Saved-Password-1') "$($saved.code) $($saved.errors)"
exit $script:failed
