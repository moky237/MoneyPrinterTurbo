@echo off
rem Disparado pelo Agendador de Tarefas do Windows (ver scripts\agendador.ps1). Enfileira as tarefas periódicas e
rem processa as vencidas; sai quando a fila esvazia. Trava de instância única no worker --drain.
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
set PYTHONPATH=.
if not exist logs mkdir logs
".venv\Scripts\python.exe" -m cortes.cli --actor agendador tick >> "logs\tick.log" 2>&1
".venv\Scripts\python.exe" -m cortes.cli --actor agendador worker --drain --max-jobs 30 >> "logs\tick.log" 2>&1
