@echo off
REM ============================================================
REM  每日天气采集（第三阶段 Wave 4）
REM  由 Windows 任务计划程序每天调用一次；也可手动双击运行。
REM
REM  首次使用前：按本机实际路径调整下方 conda 激活方式。
REM  若 cmd 中无法 call conda activate，改用完整 python 路径：
REM    set PY=E:\anacoda3\envs\weather\python.exe
REM    %PY% manage.py collect_daily >> collect_daily.log 2>&1
REM ============================================================
chcp 65001 >nul
cd /d "%~dp0"

call conda activate weather
if errorlevel 1 (
  echo [collect_daily] conda activate 失败，请检查 conda 初始化或改用完整 python 路径
  exit /b 1
)

python manage.py collect_daily >> collect_daily.log 2>&1
echo [collect_daily] 完成，日志见 collect_daily.log
