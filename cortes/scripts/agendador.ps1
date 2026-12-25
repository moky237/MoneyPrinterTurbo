<#
Agendamento automático do radar/fila no Agendador de Tarefas do Windows (DISC-08).

PADRÃO: só MOSTRA o que seria criado e roda a simulação de cota (cli schedule-plan). Nada é registrado.
Para registrar de verdade (decisão do usuário):   .\scripts\agendador.ps1 -Registrar
Para remover:                                     .\scripts\agendador.ps1 -Remover

A tarefa roda como o usuário atual, só quando ele está conectado (sem senha guardada), a cada N minutos,
com "não iniciar nova instância se já estiver rodando" e limite de 50 min por execução.
#>
param(
  [switch]$Registrar,
  [switch]$Remover,
  [int]$IntervaloMin = 15,
  [string]$Nome = "Cortes - radar e fila"
)
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
$cmd = Join-Path $PSScriptRoot "tick.cmd"
$py = Join-Path $raiz ".venv\Scripts\python.exe"

if ($Remover) {
  Unregister-ScheduledTask -TaskName $Nome -Confirm:$false
  Write-Output "Tarefa '$Nome' removida."
  exit 0
}

Write-Output "== Simulação (não chama nenhuma API) =="
$env:PYTHONPATH = $raiz; $env:PYTHONIOENCODING = "utf-8"
Push-Location $raiz
& $py -m cortes.cli schedule-plan --interval-min $IntervaloMin
Pop-Location

$acao = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$cmd`"" -WorkingDirectory $raiz
$gatilho = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) `
  -RepetitionInterval (New-TimeSpan -Minutes $IntervaloMin)
$conf = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 50) `
  -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited

Write-Output ""
Write-Output "== Tarefa que seria criada =="
Write-Output "Nome: $Nome"
Write-Output "Comando: cmd.exe /c `"$cmd`""
Write-Output "Intervalo: $IntervaloMin min; instância única; limite de 50 min; só com o usuário conectado"

if (-not $Registrar) {
  Write-Output ""
  Write-Output "Nada foi registrado. Para ativar: .\scripts\agendador.ps1 -Registrar"
  exit 0
}
Register-ScheduledTask -TaskName $Nome -Action $acao -Trigger $gatilho -Settings $conf -Principal $principal `
  -Description "Plataforma de cortes: enfileira tarefas periódicas e processa a fila (não publica nada enquanto a publicação real estiver desligada)." | Out-Null
Write-Output "Tarefa '$Nome' registrada."
