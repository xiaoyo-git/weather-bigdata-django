# -*- coding: utf-8 -*-
"""定时采集调度（Wave 4，改进版）。

触发途径（三者互补）：
  1. （主，贴合演示习惯）runserver 启动时：若**今天尚未采集**则自动补采一次
     —— launch_demo.bat 已默认开启（settings.SCHEDULER_ENABLED）。每次打开网站
     服务，数据即自动更新到当天，不依赖电脑在固定时刻开机。
  2. （常驻补充）runserver 常驻跨天时，每日 6:30 定时再采一次（SERVER 开着即可）。
  3. （可选手动）Windows 计划任务调 collect_daily；因"仅交互登录"限制较脆，
     仅作锦上添花，不作为主依赖。

apscheduler 与 Django 集成要点：
  - 模块级单例 BackgroundScheduler，ensure_scheduler_started() 幂等（AppConfig.ready
    在 reload/测试下可能多次调用，不重复 start / 不重复注册 job）
  - job 函数在触发时才 import crawler/spider 并执行真实网络采集；
    单城失败由 collect_all 内部消化（返回成功/失败统计，不抛断整批）
  - 默认关闭（settings.SCHEDULER_ENABLED=False），避免测试环境静默联网；
    启动补采是异步 date-job（延迟 2 秒），不阻塞 runserver 启动
"""
import logging
from datetime import date, datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

logger = logging.getLogger(__name__)

JOB_ID = "weather-collect-daily"
JOB_ID_STARTUP = "weather-collect-startup"

_scheduler = None  # 模块级单例


def _collect_daily_job():
    """执行一次全量采集（在调度器线程内，Django 上下文已就绪）。"""
    try:
        from app_weather.models import City
        if City.objects.count() == 0:
            logger.warning("[scheduler] 城市表为空，跳过定时采集（先执行 manage.py seed）")
            return
        from crawler.city_list import get_cities
        from crawler.spider_weather import WeatherSpider
        from app_weather.management.commands.collect_daily import collect_all
        success, failed, created = collect_all(get_cities(), WeatherSpider(), sleep=1.0)
        logger.info("[scheduler] 采集完成：成功 %s 城，失败 %s，新建 %s 条",
                    success, len(failed), created)
    except Exception:  # noqa: BLE001 —— 定时任务绝不允许带崩进程
        logger.exception("[scheduler] 定时采集异常")


def is_collected_today(day=None):
    """今天（或指定日）是否已有采集批次（存在 is_today 目标日期=当天 的记录）。"""
    from app_weather.models import WeatherRecord
    target = day or date.today()
    return WeatherRecord.objects.filter(is_today=True, forecast_date=target).exists()


def _startup_backfill_job():
    """启动补采 job：仅在当天尚未采集时执行采集（避免 AppConfig.ready 期查库）。"""
    try:
        if is_collected_today():
            logger.info("[scheduler] 今天已有采集数据，跳过启动补采")
            return
        _collect_daily_job()
    except Exception:  # noqa: BLE001
        logger.exception("[scheduler] 启动补采判断异常")


def ensure_scheduler_started(hour=6, minute=30, collect_if_stale=True):
    """启动（幂等）调度器：注册每日 6:30 job；collect_if_stale 时再注册一个
    延迟 2 秒的启动补采 job（补采 job 内部自行判断当天是否已采，ready 期不查库）。"""
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        _maybe_schedule_startup(_scheduler, collect_if_stale)
        return _scheduler
    if _scheduler is None:
        _scheduler = BackgroundScheduler(timezone="Asia/Shanghai")
    # 注册/刷新每日 job（replace_existing 保证幂等）
    _scheduler.add_job(_collect_daily_job, CronTrigger(hour=hour, minute=minute),
                       id=JOB_ID, replace_existing=True,
                       coalesce=True, max_instances=1,
                       misfire_grace_time=3600)
    if not _scheduler.running:
        _scheduler.start()
        logger.info("[scheduler] 已启动：每日 %02d:%02d 自动采集；启动时若当天未采将自动补采",
                    hour, minute)
    _maybe_schedule_startup(_scheduler, collect_if_stale)
    return _scheduler


def _maybe_schedule_startup(sched, collect_if_stale):
    """collect_if_stale 开启时注册 2 秒后执行的补采 job（不查库、不阻塞启动）。"""
    if not collect_if_stale:
        return
    sched.add_job(_startup_backfill_job, "date",
                  run_date=datetime.now() + timedelta(seconds=2),
                  id=JOB_ID_STARTUP, replace_existing=True, coalesce=True)
    logger.info("[scheduler] 已安排启动补采检查（2 秒后执行）")


def shutdown_scheduler():
    """停掉调度器（测试/关闭用）。"""
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        _scheduler.shutdown(wait=False)
    _scheduler = None
