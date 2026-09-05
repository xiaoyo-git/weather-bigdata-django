# -*- coding: utf-8 -*-
"""collect_daily：实时采集全部城市天气并作为新批次入库（历史累积）。

每次执行 = 新增一个批次（collected_at=执行时刻），与历史批次并存；
页面展示「当前 7 天」取最新批次。可定时触发（apscheduler / Windows 计划任务）。

用法（项目根目录，weather 环境）：
    python manage.py collect_daily                 # 采集全部 31 城（约 1~2 分钟）
    python manage.py collect_daily --limit 2       # 只采集前 2 城（快速试跑）
    python manage.py collect_daily --sleep 0.8     # 城市请求间隔（秒）

注意：需要联网访问中国天气网；执行前应先 seed（城市表非空）。
"""
import time
from pathlib import Path

from django.core.management.base import BaseCommand
from django.utils import timezone

from app_weather import ingest
from app_weather.models import City
from crawler.city_list import get_cities
from crawler.spider_weather import WeatherSpider

BASE_DIR = Path(__file__).resolve().parents[3]


def collect_all(cities, spider, sleep=1.0, limit=None):
    """逐城采集并入库存为新批次。返回 (成功数, 失败列表, 新建记录数)。

    采集核心独立成函数，便于测试注入 fake spider（无需真实网络）。
    spider 需实现 fetch_city(city) -> city_data（结构同 WeatherSpider）。
    """
    targets = (cities[:limit] if limit else cities)
    city_map = ingest.get_city_map()
    batch_time = timezone.now()
    success, failed, created = 0, [], 0
    for city in targets:
        try:
            city_data = spider.fetch_city(city)
            records = ingest.records_from_city_data(city_data, city_map, batch_time)
            created += ingest.save_records(records)
            success += 1
        except Exception as exc:  # noqa: BLE001 —— 单城失败不中断整批
            failed.append((city["name"], str(exc)))
        if len(targets) > 1 and sleep > 0:
            time.sleep(sleep)
    return success, failed, created


class Command(BaseCommand):
    help = "实时采集全部城市天气并作为新批次入库（历史累积，需联网）"

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=None, help="只采集前 N 个城市")
        parser.add_argument("--sleep", type=float, default=1.0, help="城市间请求间隔秒")

    def handle(self, *args, **options):
        if City.objects.count() == 0:
            self.stderr.write("[提示] 城市表为空，先执行 python manage.py seed")
            return
        cities = get_cities()
        self.stdout.write(f"开始采集 {len(cities)} 城（limit={options['limit']}）...")
        spider = WeatherSpider()
        success, failed, created = collect_all(
            cities, spider, sleep=options["sleep"], limit=options["limit"])
        total = ingest.WeatherRecord.objects.count()
        self.stdout.write(self.style.SUCCESS(
            f"采集完成：成功 {success} 城，失败 {len(failed)} 城{failed}，"
            f"新建 {created} 条记录，库内共 {total} 条"))
