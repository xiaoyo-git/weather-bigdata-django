@echo off
REM ============================================================
REM  答辩演示：启动本地网站服务（本机 0.0.0.0:8000）
REM  双击运行后，在【另一个终端】执行隧道命令拿公网链接：
REM    方法A（零下载，Git Bash/终端）：
REM      注意必须写 127.0.0.1，不要写 localhost：
REM      Windows 下 localhost 常解析成 IPv6 ::1，而 runserver 只监听 IPv4，
REM      会得到 HTTP 502（已实测）。正确写法：
REM      ssh -R 80:127.0.0.1:8000 nokey@localhost.run
REM      -> 终端会打印 https://xxx.app.lhr.life ，把它发给别人即可访问
REM    方法B（国内推荐，需到 www.cpolar.com 下载注册一次）：
REM      cpolar http 8000
REM      -> 打印 https://xxx.cpolar.top
REM    方法C（海外网络）：
REM      cloudflared tunnel --url http://localhost:8000
REM  提示：链接是临时的（每次重启会变）；机器关机链接即失效。
REM        登录账号 demo / demo12345（或用 createsuperuser 建的账号）
REM ============================================================
chcp 65001 >nul
cd /d "%~dp0"

call conda activate weather
if errorlevel 1 (
  echo conda activate 失败，请检查 conda 初始化
  pause
  exit /b 1
)

echo 网站启动中 ... 浏览器打开 http://127.0.0.1:8000 可本地预览
echo 保持本窗口运行；要给别人链接请再开一个终端跑上面的隧道命令
echo （若今天尚未采集，启动后会自动联网补采当天数据，约 1-2 分钟，日志见下方）
set DJANGO_ENABLE_SCHEDULER=1
python manage.py runserver 0.0.0.0:8000 --noreload
