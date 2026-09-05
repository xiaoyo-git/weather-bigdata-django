# -*- coding: utf-8 -*-
"""Wave 1 测试：模型约束 / ingest 解析 / seed 幂等 / collect_daily 采集链路。

运行（项目根目录，weather 环境）：
    python manage.py test app_weather
"""
import os
import tempfile
from datetime import date, timedelta

from django.core.management import call_command
from django.test import TestCase

from app_weather import ingest
from app_weather.management.commands.collect_daily import collect_all
from app_weather.models import City, WeatherRecord

BJ = {"code": "101010100", "name": "北京", "province": "北京", "lon": 116.41, "lat": 39.90}
SH = {"code": "101020100", "name": "上海", "province": "上海", "lon": 121.47, "lat": 31.23}


def make_city_data(city, d0):
    """构造与 WeatherSpider.fetch_city 同结构的单城采集结果（7 天预报）。"""
    weathers = ["晴", "多云", "雨"]
    return {
        "code": city["code"], "name": city["name"], "province": city["province"],
        "lon": city["lon"], "lat": city["lat"],
        "realtime": {"temp_now": 28.5, "weather": "晴", "wind_dir": "东南风",
                     "wind_level": 2, "humidity": 55.0, "pressure": 1001.0,
                     "aqi": 45.0, "aqi_level": "优"},
        "forecast": [
            {"date": (d0 + timedelta(days=i)).isoformat(), "weather": weathers[i % 3],
             "temp_high": 30 + i, "temp_low": 20 + i, "wind_dir": "南风",
             "wind_level": 2, "rain_prob": None}
            for i in range(7)
        ],
    }


class FakeSpider:
    """注入用假爬虫：fetch_city 返回结构化数据，不走网络。"""

    def __init__(self, cities):
        self.cities = cities
        self.d0 = date.today()

    def fetch_city(self, city):
        return make_city_data(city, self.d0)


def _csv_path(rows, cols):
    """把行列表写临时 CSV（utf-8-sig），返回路径。"""
    fd, path = tempfile.mkstemp(suffix=".csv")
    os.close(fd)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        import csv
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    return path


class TestModelConstraints(TestCase):
    """模型约束：同批重复不入库、不同批次可并存（历史累积语义）。"""

    def setUp(self):
        self.city = City.objects.create(**BJ)

    def test_record_unique_same_batch(self):
        """save_records 对同 (city, date, collect_time) 幂等：第二次 0 新建。"""
        batch = ingest._parse_dt("2026-09-05 06:30:00")
        rows = [
            {"city_code": BJ["code"], "date": "2026-09-05", "is_today": "1",
             "weather": "晴", "temp_high": "32", "temp_low": "20",
             "wind_dir": "南风", "wind_level": "3", "collect_time": "2026-09-05 06:30:00"},
            {"city_code": BJ["code"], "date": "2026-09-06", "is_today": "0",
             "weather": "多云", "temp_high": "31", "temp_low": "21",
             "wind_dir": "南风", "wind_level": "3", "collect_time": "2026-09-05 06:30:00"},
        ]
        records = ingest.records_from_csv_rows(rows, {BJ["code"]: self.city})
        self.assertEqual(len(records), 2)
        self.assertEqual(ingest.save_records(records), 2)
        # 幂等：同一批次重复入库 0 新建
        self.assertEqual(ingest.save_records(records), 0)
        self.assertEqual(WeatherRecord.objects.count(), 2)

    def test_different_batch_allowed(self):
        """不同采集批次（collect_time 不同）可并存，构成历史。"""
        self.city.records.create(
            forecast_date=date(2026, 9, 5), collected_at=ingest._parse_dt("2026-09-05 06:30:00"),
            weather="晴", temp_high=32, temp_low=20)
        self.city.records.create(
            forecast_date=date(2026, 9, 5), collected_at=ingest._parse_dt("2026-09-06 06:30:00"),
            weather="晴", temp_high=33, temp_low=21)
        self.assertEqual(WeatherRecord.objects.count(), 2)


class TestIngestParsing(TestCase):
    """CSV 行解析：空转 None、风力整数、布尔、时区 aware。"""

    def setUp(self):
        self.city = City.objects.create(**BJ)

    def test_row_parsing(self):
        batch = ingest._parse_dt("2026-09-05 06:30:00")
        rec = ingest.record_from_row(
            {"city_code": BJ["code"], "date": "2026-09-05", "is_today": "1",
             "weather": "晴", "temp_high": "", "temp_low": "20",      # 高温空 -> None
             "wind_dir": "南风", "wind_level": "2",                    # 风力 int
             "temp_now": "28.4", "aqi": "", "aqi_level": "优"},       # AQI 空 -> None
            {BJ["code"]: self.city}, batch)
        self.assertEqual(rec.city, self.city)
        self.assertTrue(rec.is_today)
        self.assertIsNone(rec.temp_high)
        self.assertEqual(rec.temp_low, 20.0)
        self.assertEqual(rec.wind_level, 2)
        self.assertIsNone(rec.aqi)
        self.assertIsNotNone(rec.collected_at.tzinfo)  # aware（USE_TZ=True）


class TestSeedCommandIdempotent(TestCase):
    """seed 命令：城市 upsert + 固定批次入库，重复执行不重复写。"""

    def test_seed_twice_same_count(self):
        rows = [
            {"city_code": BJ["code"], "city_name": "北京", "date": "2026-09-05", "is_today": "1",
             "weather": "晴", "temp_high": "32", "temp_low": "20", "wind_dir": "南风",
             "wind_level": "3", "collect_time": "2026-09-05 06:30:00"},
            {"city_code": BJ["code"], "city_name": "北京", "date": "2026-09-06", "is_today": "0",
             "weather": "多云", "temp_high": "31", "temp_low": "21", "wind_dir": "南风",
             "wind_level": "3", "collect_time": "2026-09-05 06:30:00"},
            {"city_code": SH["code"], "city_name": "上海", "date": "2026-09-05", "is_today": "1",
             "weather": "小雨", "temp_high": "30", "temp_low": "24", "wind_dir": "东南风",
             "wind_level": "2", "collect_time": "2026-09-05 06:30:00"},
        ]
        cols = list(rows[0].keys())
        path = _csv_path(rows, cols)
        try:
            call_command("seed", csv=path)
            self.assertEqual(ingest.City.objects.count(), 31)  # upsert 全量城市
            first = WeatherRecord.objects.count()
            self.assertEqual(first, 3)
            call_command("seed", csv=path)  # 重复执行幂等
            self.assertEqual(WeatherRecord.objects.count(), first)
        finally:
            os.unlink(path)


class TestCollectAll(TestCase):
    """collect_all：一次采集=新批次；今天行带实时字段；多批次共存历史。"""

    def setUp(self):
        City.objects.create(**BJ)
        City.objects.create(**SH)

    def test_collect_one_batch(self):
        spider = FakeSpider([BJ, SH])
        success, failed, created = collect_all([BJ, SH], spider, sleep=0)
        self.assertEqual(success, 2)
        self.assertEqual(failed, [])
        self.assertEqual(created, 14)  # 2 城 × 7 天
        self.assertEqual(WeatherRecord.objects.count(), 14)

        # 每城 1 条 is_today 记录带实时字段，其余 6 条不带
        bj_recs = WeatherRecord.objects.filter(city__code=BJ["code"])
        today = bj_recs.get(is_today=True)
        self.assertEqual(today.temp_now, 28.5)
        self.assertEqual(today.aqi, 45.0)
        self.assertEqual(today.humidity, 55.0)
        self.assertEqual(bj_recs.filter(is_today=False).count(), 6)
        future_day = bj_recs.filter(is_today=False).first()
        self.assertIsNone(future_day.temp_now)  # 非今天行实时字段为空

    def test_second_batch_accumulates(self):
        """再次执行 = 新批次（collected_at 不同），历史并存且最新批展示窗口不变。"""
        spider = FakeSpider([BJ])
        collect_all([BJ], spider, sleep=0)
        collect_all([BJ], spider, sleep=0)
        self.assertEqual(WeatherRecord.objects.count(), 14)  # 2 批 × 7 天
        # 最新批次仍恰好 7 条（当前 7 天窗口）
        latest = WeatherRecord.objects.order_by("-collected_at").first().collected_at
        self.assertEqual(WeatherRecord.objects.filter(collected_at=latest).count(), 7)
