@echo off
rem Copia el banco a C:\b y ejecuta el guion que se le diga: corre ajustes
mkdir C:\b 2>nul
xcopy /e /y /q "%~dp0*" C:\b\ >nul
set APP_DATA_DIR=C:\b\datos
C:\b\py\python.exe C:\b\banco.py %*
