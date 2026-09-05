# -*- coding: utf-8 -*-
"""seed：灌入初始数据（幂等，可重复执行）。

步骤：
  1. upsert 31 个城市（来自 crawler/city_list.py）
  2. 读 crawler/output/raw_weather.csv，以其 collect_time 为批次时刻写入 WeatherRecord

用法（项目根目录，weather 环境）：
    python manage.py seed                       # 默认读 crawler/output/raw_weather.csv
    python manage.py seed --csv 自定义路径.csv   # 指定输入
"""
from pathlib import Path

from django.core.management.base import BaseCommand

from app_weather import ingest
from crawler.city_list import get_cities

BASE_DIR = Path(__file__).resolve().parents[3]
DEFAULT_CSV = BASE_DIR / "crawler" / "output" / "raw_weather.csv"


class Command(BaseCommand):
    help = "灌入初始数据：31 城市 + 将现有 raw_weather.csv 作为初始批次入库（幂等）"

    def add_arguments(self, parser):
        parser.add_argument("--csv", default=None, help="raw CSV 路径（默认 crawler/output/raw_weather.csv）")

    def handle(self, *args, **options):
        csv_path = Path(options["csv"]) if options["csv"] else DEFAULT_CSV
        if not csv_path.exists():
            self.stderr.write(f"[错误] CSV 不存在：{csv_path}")
            return

        n_city = ingest.upsert_cities(get_cities())
        self.stdout.write(f"城市 upsert 完成（新建 {n_city}）：共 {ingest.City.objects.count()} 城")

        city_map = ingest.get_city_map()
        rows = ingest.read_csv_rows(csv_path)
        records = ingest.records_from_csv_rows(rows, city_map)
        created = ingest.save_records(records)
        total = ingest.WeatherRecord.objects.count()
        self.stdout.write(self.style.SUCCESS(
            f"天气记录入库完成：本次新建 {created} 条（幂等去重），库内共 {total} 条（来源 {csv_path.name}）"))
