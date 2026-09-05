# -*- coding: utf-8 -*-
"""第二阶段单元测试：用内置小样本 CSV 验证清洗统计逻辑。

运行方式（项目根目录，weather 环境）：
    python spark_job/tests/test_clean_statistics.py
  或
    python -m unittest spark_job.tests.test_clean_statistics -v

注意：需要本地 SparkSession（pyspark 自带 JVM，无需单独装 Spark），
首次启动较慢（约 10~30 秒），属正常。
"""

import os
import sys
import tempfile
import unittest

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)

import pandas as pd  # noqa: E402

from crawler.data_clean import CSV_COLUMNS  # noqa: E402
from spark_job.clean_statistics import (  # noqa: E402
    get_spark_session,
    load_raw_csv,
    clean_data,
    compute_statistics,
    save_statistics,
)


def _row(
    code, name, date, is_today, weather, high, low, wind=3, humidity=None, aqi=None
):
    """构造一行样本数据（字段与第一阶段 CSV 一致）。"""
    return {
        "city_code": code,
        "city_name": name,
        "province": name,
        "lon": 116.0,
        "lat": 39.0,
        "date": date,
        "is_today": is_today,
        "weather": weather,
        "temp_high": high,
        "temp_low": low,
        "wind_dir": "南风",
        "wind_level": wind,
        "rain_prob": None,
        "temp_now": None,
        "humidity": humidity,
        "pressure": 1000,
        "aqi": aqi,
        "aqi_level": None,
        "collect_time": "2026-08-14 17:00:00",
    }


# 样本数据：北京 3 天（第 3 天高温 100℃ 异常，应被剔除）、上海 3 天（正常）
SAMPLE_ROWS = [
    _row("101010100", "北京", "2026-08-14", 1, "晴", 30, 20, humidity=50, aqi=80),
    _row("101010100", "北京", "2026-08-15", 0, "晴", 32, 21, wind=4),
    _row("101010100", "北京", "2026-08-16", 0, "雨", 100, 20, wind=5),  # 高温异常
    _row("101020100", "上海", "2026-08-14", 1, "雨", 28, 26, humidity=86, aqi=18),
    _row("101020100", "上海", "2026-08-15", 0, "雨", 29, 26),
    _row("101020100", "上海", "2026-08-16", 0, "多云", 31, 26),
]


def _pandas_reference(csv_path):
    """用 pandas 独立算一遍统计结果，作为对照基准。"""
    pdf = pd.read_csv(csv_path, encoding="utf-8-sig")
    # 与 clean_data 相同的清洗逻辑
    pdf = pdf.dropna(subset=["temp_high", "temp_low"])
    pdf = pdf[(pdf["temp_high"].between(-60, 60)) & (pdf["temp_low"].between(-60, 60))]
    pdf = pdf[pdf["humidity"].isna() | pdf["humidity"].between(0, 100)]
    pdf = pdf[pdf["aqi"].isna() | pdf["aqi"].between(0, 500)]
    pdf = pdf[pdf["wind_level"].isna() | pdf["wind_level"].between(0, 17)]
    pdf["temp_avg"] = (pdf["temp_high"] + pdf["temp_low"]) / 2
    ref = (
        pdf.groupby(["city_code", "city_name"])
        .agg(
            avg_temp=("temp_avg", lambda s: round(s.mean(), 2)),
            max_temp=("temp_high", "max"),
            min_temp=("temp_low", "min"),
            avg_humidity=("humidity", lambda s: round(s.mean(), 2)),
            avg_aqi=("aqi", lambda s: round(s.mean(), 2)),
            max_wind_level=("wind_level", "max"),
            sample_count=("temp_avg", "count"),
        )
        .reset_index()
    )
    return ref


class TestCleanStatistics(unittest.TestCase):
    """清洗 + 统计逻辑测试（Spark 本地模式）。"""

    @classmethod
    def setUpClass(cls):
        cls.spark = get_spark_session(app_name="test-clean-statistics")
        cls.tmpdir = tempfile.mkdtemp()
        cls.sample_csv = os.path.join(cls.tmpdir, "sample_raw.csv")
        pd.DataFrame(SAMPLE_ROWS, columns=CSV_COLUMNS).to_csv(
            cls.sample_csv, index=False, encoding="utf-8-sig"
        )

    @classmethod
    def tearDownClass(cls):
        cls.spark.stop()

    def test_clean_removes_outliers(self):
        """异常数据（高温 100℃）应被剔除，正常行保留。"""
        raw = load_raw_csv(self.spark, self.sample_csv)
        cleaned = clean_data(raw)
        # 6 行原始数据，剔除北京 1 行高温异常，剩 5 行
        self.assertEqual(cleaned.count(), 5)

    def test_statistics_match_pandas(self):
        """统计结果（avg/max/min）应与 pandas 独立计算结果一致。"""
        raw = load_raw_csv(self.spark, self.sample_csv)
        cleaned = clean_data(raw)
        result = compute_statistics(cleaned).toPandas()
        ref = _pandas_reference(self.sample_csv)

        self.assertEqual(len(result), 2)  # 两个城市

        for _, ref_row in ref.iterrows():
            city = ref_row["city_name"]
            got = result[result["city_name"] == city].iloc[0]
            for col in ("avg_temp", "avg_humidity", "avg_aqi"):
                self.assertAlmostEqual(
                    got[col], ref_row[col], places=2, msg=f"{city}.{col}"
                )
            for col in ("max_temp", "min_temp", "max_wind_level"):
                self.assertEqual(got[col], ref_row[col], msg=f"{city}.{col}")
            self.assertEqual(got["sample_count"], ref_row["sample_count"])

    def test_dominant_weather(self):
        """众数天气：北京=晴，上海=雨（出现次数最多）。"""
        raw = load_raw_csv(self.spark, self.sample_csv)
        cleaned = clean_data(raw)
        result = compute_statistics(cleaned).toPandas()
        by_city = result.set_index("city_name")["dominant_weather"]
        self.assertEqual(by_city["北京"], "晴")
        self.assertEqual(by_city["上海"], "雨")

    def test_save_roundtrip(self):
        """统计结果保存后可读回，行数 = 城市数。"""
        raw = load_raw_csv(self.spark, self.sample_csv)
        cleaned = clean_data(raw)
        result = compute_statistics(cleaned)
        out_path = os.path.join(self.tmpdir, "result.csv")
        n = save_statistics(result, out_path)
        self.assertEqual(n, 2)
        self.assertTrue(os.path.exists(out_path))


if __name__ == "__main__":
    unittest.main()
