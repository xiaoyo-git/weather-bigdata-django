# -*- coding: utf-8 -*-
"""Wave 4 测试：apscheduler 定时采集调度。

运行：python manage.py test app_weather.tests_scheduler
"""
from apscheduler.triggers.cron import CronTrigger
from django.conf import settings
from django.test import TestCase

from app_weather import scheduler


class TestScheduler(TestCase):
    """调度器幂等注册 / 默认关闭锚定（不自动联网）。"""

    def tearDown(self):
        scheduler.shutdown_scheduler()

    def test_disabled_by_default(self):
        """默认 SCHEDULER_ENABLED=False：开发/测试不静默联网。"""
        self.assertFalse(settings.SCHEDULER_ENABLED)

    def test_start_registers_single_daily_job(self):
        s1 = scheduler.ensure_scheduler_started(6, 30)
        self.assertTrue(s1.running)
        # 幂等：重复调用返回同一实例、只注册一个 job
        s2 = scheduler.ensure_scheduler_started(6, 30)
        self.assertIs(s1, s2)
        jobs = s1.get_jobs()
        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertEqual(job.id, "weather-collect-daily")
        self.assertIsInstance(job.trigger, CronTrigger)
        # 下次触发时刻 = 每日 06:30（今天未到则今天，已过则明天）
        self.assertIsNotNone(job.next_run_time)
        self.assertEqual(job.next_run_time.hour, 6)
        self.assertEqual(job.next_run_time.minute, 30)

    def test_shutdown_cleans(self):
        s1 = scheduler.ensure_scheduler_started(6, 30)
        scheduler.shutdown_scheduler()
        self.assertFalse(s1.running)
        # 可再次启动（单例重建）
        s2 = scheduler.ensure_scheduler_started(6, 30)
        self.assertTrue(s2.running)
        self.assertEqual(len(s2.get_jobs()), 1)
