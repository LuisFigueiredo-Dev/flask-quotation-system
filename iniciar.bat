@echo off
chcp 65001 >nul
title Sistema de Orcamentos
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo Python nao foi encontrado. Instale em https://www.python.org/downloads/ ^(marque "Add python.exe to PATH"^).
  pause
  exit /b 1
)

if not exist venv\Scripts\python.exe (
  echo Criando ambiente virtual...
  python -m venv venv
)
call venv\Scripts\activate.bat

if not exist venv\.instalado (
  echo Instalando dependencias ^(somente na primeira vez, requer internet^)...
  python -m pip install -r requirements.txt --quiet --disable-pip-version-check
  if errorlevel 1 (
    echo Falha ao instalar as dependencias. Verifique a conexao com a internet.
    pause
    exit /b 1
  )
  echo ok> venv\.instalado
)

echo Inicializando o banco de dados...
python database.py

start "" cmd /c "timeout /t 3 >nul & start http://127.0.0.1:5000"
echo Sistema em http://127.0.0.1:5000 ^(feche esta janela para encerrar^)
python app.py
pause
