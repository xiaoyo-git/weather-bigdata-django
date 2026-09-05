# -*- coding: utf-8 -*-
"""第一阶段单元测试：验证爬虫的解析逻辑（不访问网络）。

运行方式（在项目根目录 d:\\DJango 下）：
    python crawler/tests/test_parse.py
  或
    python -m unittest crawler.tests.test_parse -v
"""

import os
import sys
import unittest
from datetime import date

# 把项目根目录加入模块搜索路径，保证可以直接运行本文件
sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)

from crawler.spider_weather import (  # noqa: E402
    aqi_level_name,
    extract_int,
    extract_jsonp,
    parse_forecast_html,
    parse_realtime,
    parse_wind_level,
    to_float,
)
from crawler.data_clean import city_to_rows  # noqa: E402


# ---------- 固定样例数据（模拟中国天气网的真实响应格式） ----------

# 实时接口样例（基于实测的真实字段：temp/WD/WS/SD/qy/aqi）
SAMPLE_SK = (
    'var dataSK={"cityname":"北京","temp":"31.1","weather":"多云",'
    '"WD":"东南风","WS":"2级","SD":"50%","qy":"1001",'
    '"aqi":"34","aqi_pm25":"34","time":"16:50"};'
)

# 实时接口样例（字符串包裹形式，用于兼容测试）
SAMPLE_DZ = (
    'var dataDZ = "{\\"weather\\":\\"晴\\",\\"temp\\":\\"26\\",\\"time\\":\\"14:30\\"}";'
)

# 7 天预报页面样例（基于实测的页面结构：风向在 em>span[title]，风力在 i）
SAMPLE_HTML = """
<ul class="t clearfix">
  <li class="sky skyid lv3 on">
    <h1>14日（今天）</h1>
    <p title="多云转雷阵雨" class="wea">多云转雷阵雨</p>
    <p class="tem"><span>31</span>/<i>23℃</i></p>
    <p class="win"><em><span title="东南风" class="SE"></span></em><i>2级</i></p>
  </li>
  <li class="sky skyid lv3">
    <h1>15日（明天）</h1>
    <p title="雷阵雨" class="wea">雷阵雨</p>
    <p class="tem"><span>30</span>/<i>23℃</i></p>
    <p class="win"><em><span title="南风" class="S"></span></em><i>3级</i></p>
  </li>
  <li class="sky skyid lv3">
    <h1>16日（后天）</h1>
    <p title="多云" class="wea">多云</p>
    <p class="tem"><span>31</span>/<i>22℃</i></p>
    <p class="win"><em><span title="西南风" class="SW"></span></em><i>2级</i></p>
  </li>
</ul>
"""


class TestExtractJsonp(unittest.TestCase):
    """测试 JSONP 数据提取。"""

    def test_object_form(self):
        data = extract_jsonp(SAMPLE_SK)
        self.assertEqual(data["temp"], "31.1")
        self.assertEqual(data["weather"], "多云")
        self.assertEqual(data["aqi"], "34")

    def test_string_form(self):
        data = extract_jsonp(SAMPLE_DZ)
        self.assertEqual(data["temp"], "26")
        self.assertEqual(data["weather"], "晴")

    def test_invalid_text(self):
        with self.assertRaises(ValueError):
            extract_jsonp("not json at all")


class TestExtractInt(unittest.TestCase):
    """测试数字提取。"""

    def test_positive(self):
        self.assertEqual(extract_int("25℃"), 25)
        self.assertEqual(extract_int("30%"), 30)
        self.assertEqual(extract_int("-3℃"), -3)

    def test_none(self):
        self.assertIsNone(extract_int(""))
        self.assertIsNone(extract_int(None))
        self.assertIsNone(extract_int("无数据"))


class TestToFloat(unittest.TestCase):
    """测试浮点数转换。"""

    def test_normal(self):
        self.assertEqual(to_float("31.1"), 31.1)
        self.assertEqual(to_float("26"), 26.0)

    def test_none(self):
        self.assertIsNone(to_float(""))
        self.assertIsNone(to_float(None))


class TestAqiLevel(unittest.TestCase):
    """测试 AQI 等级推断。"""

    def test_levels(self):
        self.assertEqual(aqi_level_name(34), "优")
        self.assertEqual(aqi_level_name(80), "良")
        self.assertEqual(aqi_level_name(120), "轻度污染")
        self.assertEqual(aqi_level_name(250), "重度污染")
        self.assertIsNone(aqi_level_name(None))


class TestParseWindLevel(unittest.TestCase):
    """测试风力等级解析（兼容 '<3级'、'3-4级' 等页面常见写法）。

    语义约定：
      '<3级'   -> 小于 3 级，等级代表值取 2
      '3级'    -> 3
      '3-4级'  -> 区间取上限 4（配合 max 统计语义）
      无法解析 -> None
    """

    def test_less_than(self):
        self.assertEqual(parse_wind_level("<3级"), 2)
        self.assertEqual(parse_wind_level("<12级"), 11)

    def test_single_level(self):
        self.assertEqual(parse_wind_level("3级"), 3)
        self.assertEqual(parse_wind_level("2级"), 2)

    def test_range_takes_upper(self):
        self.assertEqual(parse_wind_level("3-4级"), 4)
        self.assertEqual(parse_wind_level("5～6级"), 6)
        self.assertEqual(parse_wind_level("5~6级"), 6)

    def test_empty(self):
        self.assertIsNone(parse_wind_level(""))
        self.assertIsNone(parse_wind_level(None))
        self.assertIsNone(parse_wind_level("微风"))


class TestParseRealtime(unittest.TestCase):
    """测试实时天气解析。"""

    def test_normal(self):
        result = parse_realtime(SAMPLE_SK)
        self.assertEqual(result["temp_now"], 31.1)
        self.assertEqual(result["weather"], "多云")
        self.assertEqual(result["wind_dir"], "东南风")
        self.assertEqual(result["wind_level"], 2)
        self.assertEqual(result["humidity"], 50)
        self.assertEqual(result["pressure"], 1001)
        self.assertEqual(result["aqi"], 34)
        self.assertEqual(result["aqi_level"], "优")


class TestParseForecast(unittest.TestCase):
    """测试 7 天预报 HTML 解析。"""

    def test_normal(self):
        fixed_today = date(2026, 8, 14)
        forecast = parse_forecast_html(SAMPLE_HTML, today=fixed_today)
        self.assertEqual(len(forecast), 3)

        # 第一天
        first = forecast[0]
        self.assertEqual(first["date"], "2026-08-14")
        self.assertEqual(first["weather"], "多云转雷阵雨")
        self.assertEqual(first["temp_high"], 31)
        self.assertEqual(first["temp_low"], 23)
        self.assertEqual(first["wind_dir"], "东南风")
        self.assertEqual(first["wind_level"], 2)

        # 日期按天顺延
        self.assertEqual(forecast[1]["date"], "2026-08-15")
        self.assertEqual(forecast[2]["date"], "2026-08-16")

    def test_missing_html(self):
        with self.assertRaises(ValueError):
            parse_forecast_html("<html><body>出错页</body></html>")


class TestCityToRows(unittest.TestCase):
    """测试把城市采集结果转成 CSV 行。"""

    def test_rows(self):
        city_data = {
            "code": "101010100",
            "name": "北京",
            "province": "北京",
            "lon": 116.41,
            "lat": 39.90,
            "collect_time": "2026-08-14 15:00:00",
            "realtime": {"temp_now": 27, "aqi": 45, "aqi_level": "优"},
            "forecast": [
                {
                    "date": "2026-08-14",
                    "weather": "晴",
                    "temp_high": 31,
                    "temp_low": 24,
                    "wind_dir": "南风",
                    "wind_level": "2级",
                    "rain_prob": None,
                },
                {
                    "date": "2026-08-15",
                    "weather": "多云",
                    "temp_high": 32,
                    "temp_low": 25,
                    "wind_dir": "南风",
                    "wind_level": "3级",
                    "rain_prob": None,
                },
            ],
        }
        rows = city_to_rows(city_data)
        self.assertEqual(len(rows), 2)

        # 第一条是今天，实时数据有值
        self.assertEqual(rows[0]["is_today"], 1)
        self.assertEqual(rows[0]["temp_now"], 27)
        self.assertEqual(rows[0]["aqi"], 45)

        # 第二条不是今天，实时数据为空
        self.assertEqual(rows[1]["is_today"], 0)
        self.assertIsNone(rows[1]["temp_now"])
        self.assertIsNone(rows[1]["aqi"])
        # 预报字段两天都有
        self.assertEqual(rows[1]["temp_high"], 32)


if __name__ == "__main__":
    unittest.main()
