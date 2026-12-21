@echo off
REM ============================================================
REM  每日天气采集（第三阶段 Wave 4）
REM  由 Windows 任务计划程序每天调用一次；也可手动双击运行。
REM
REM  说明：直接用 weather 环境的完整 python 路径调用（不依赖 conda
REM  activate —— 计划任务在 cmd 环境下 conda hook 常不可用）。
REM  如需改环境路径，仅需调整下方 PY 一行。
REM ============================================================
chcp 65001 >nul
cd /d "%~dp0"

set "PY=E:\anacoda3\envs\weather\python.exe"

if not exist "%PY%" (
  echo [collect_daily] 未找到 %PY% ，请检查 weather 环境路径后修改本脚本 PY 行
  exit /b 1
)

"%PY%" manage.py collect_daily >> collect_daily.log 2>&1
echo [collect_daily] 完成 %date% %time%，日志见 collect_daily.log
