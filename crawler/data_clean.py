# -*- coding: utf-8 -*-
"""数据整理：把爬虫采集的原始数据整理成统一的 CSV 文件。

CSV 行设计：每个城市输出 7 行（未来 7 天预报，每天一行）。
  - 预报字段（天气/最高温/最低温/风向/风力）：每天都有值
  - 实时字段（当前温度/湿度/气压/AQI）：只有当天(is_today=1)有值

这样的结构方便第二阶段 PySpark 按城市统计均值/最大/最小值。
"""

import os

import pandas as pd

# CSV 列定义（顺序固定）
CSV_COLUMNS = [
    "city_code",
    "city_name",
    "province",
    "lon",
    "lat",
    "date",
    "is_today",
    "weather",
    "temp_high",
    "temp_low",
    "wind_dir",
    "wind_level",
    "rain_prob",
    "temp_now",
    "humidity",
    "pressure",
    "aqi",
    "aqi_level",
    "collect_time",
]


def city_to_rows(city_data):
    """把一个城市的采集结果（fetch_city 返回值）转成 7 行记录。

    参数 city_data 结构：
      {code, name, province, lon, lat, collect_time,
       realtime: {...}, forecast: [{...}...7个]}
    """
    rows = []
    realtime = city_data.get("realtime") or {}
    forecast = city_data.get("forecast") or []

    for index, day in enumerate(forecast):
        rows.append(
            {
                "city_code": city_data["code"],
                "city_name": city_data["name"],
                "province": city_data["province"],
                "lon": city_data["lon"],
                "lat": city_data["lat"],
                "date": day.get("date"),
                "is_today": 1 if index == 0 else 0,  # 第一条为今天
                "weather": day.get("weather"),
                "temp_high": day.get("temp_high"),
                "temp_low": day.get("temp_low"),
                "wind_dir": day.get("wind_dir"),
                "wind_level": day.get("wind_level"),
                "rain_prob": day.get("rain_prob"),
                # 实时数据只在"今天"这一行写入
                "temp_now": realtime.get("temp_now") if index == 0 else None,
                "humidity": realtime.get("humidity") if index == 0 else None,
                "pressure": realtime.get("pressure") if index == 0 else None,
                "aqi": realtime.get("aqi") if index == 0 else None,
                "aqi_level": realtime.get("aqi_level") if index == 0 else None,
                "collect_time": city_data.get("collect_time"),
            }
        )
    return rows


def save_raw_csv(all_rows, output_path):
    """把多行记录保存为 CSV。

    encoding 用 utf-8-sig：带 BOM，Excel 打开中文不乱码。
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    df = pd.DataFrame(all_rows, columns=CSV_COLUMNS)
    df.to_csv(output_path, index=False, encoding="utf-8-sig")
    return len(df)


def load_raw_csv(csv_path):
    """读取原始 CSV（供测试/后续阶段使用）。"""
    return pd.read_csv(csv_path, encoding="utf-8-sig")
