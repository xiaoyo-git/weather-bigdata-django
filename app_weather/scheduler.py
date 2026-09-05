# -*- coding: utf-8 -*-
"""定时采集调度（Wave 4）。

两种触发途径：
  1. （主推）Windows 计划任务 → `python manage.py collect_daily`（不依赖服务器常驻）
  2. （可选）runserver 常驻时经 apscheduler 每日自动触发（settings.SCHEDULER_ENABLED 开启）

apscheduler 与 Django 集成要点：
  - 模块级单例 BackgroundScheduler，ensure_scheduler_started() 幂等（AppConfig.ready
    在 reload/测试下可能多次调用，不重复 start / 不重复注册 job）
  - job 函数在触发时才 import crawler/spider 并执行真实网络采集；
    单城失败由 collect_all 内部消化（返回成功/失败统计，不抛断整批）
  - 默认关闭（settings.SCHEDULER_ENABLED=False），避免开发/测试环境静默联网
"""
import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

logger = logging.getLogger(__name__)

JOB_ID = "weather-collect-daily"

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
        logger.info("[scheduler] 定时采集完成：成功 %s 城，失败 %s，新建 %s 条",
                    success, len(failed), created)
    except Exception:  # noqa: BLE001 —— 定时任务绝不允许带崩进程
        logger.exception("[scheduler] 定时采集异常")


def ensure_scheduler_started(hour=6, minute=30):
    """启动（幂等）单例调度器并注册每日采集 job；返回 scheduler 或 None。"""
    global _scheduler
    if _scheduler is not None and _scheduler.running:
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
        logger.info("[scheduler] 已启动：每日 %02d:%02d 自动采集天气", hour, minute)
    return _scheduler


def shutdown_scheduler():
    """停掉调度器（测试/关闭用）。"""
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        _scheduler.shutdown(wait=False)
    _scheduler = None
