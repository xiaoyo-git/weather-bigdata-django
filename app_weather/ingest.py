# -*- coding: utf-8 -*-
"""天气数据入库：CSV / 爬虫采集结果 → WeatherRecord（纯逻辑，便于单测）。

两种来源最终都归一为 WeatherRecord 列表，经 save_records() 幂等入库：
  1. seed     —— 读 crawler/output/raw_weather.csv（初始批次，collect_time 作批次时刻）
  2. collect_daily —— 爬虫实时采集（now 作批次时刻）
"""
import csv
from datetime import datetime

from django.utils import timezone

from .models import City, WeatherRecord

DATE_FMT = "%Y-%m-%d"
DT_FMT = "%Y-%m-%d %H:%M:%S"


def _to_float(v):
    if v is None or str(v).strip() == "":
        return None
    try:
        return float(v)
    except (ValueError, TypeError):
        return None


def _to_int(v):
    f = _to_float(v)
    return int(f) if f is not None else None


def _to_bool(v):
    return str(v).strip() in ("1", "True", "true")


def _parse_date(v):
    try:
        return datetime.strptime(str(v).strip(), DATE_FMT).date()
    except (ValueError, TypeError):
        return None


def _parse_dt(v):
    """解析 'YYYY-MM-DD HH:MM:SS' → aware datetime（本地时区）。"""
    try:
        naive = datetime.strptime(str(v).strip(), DT_FMT)
        return timezone.make_aware(naive)
    except (ValueError, TypeError):
        return None


def get_city_map():
    """code -> City 映射（调用方应先确保城市已入库）。"""
    return {c.code: c for c in City.objects.all()}


def upsert_cities(city_dicts):
    """按 code 幂等写入城市清单（city_dicts 元素含 code/name/province/lon/lat）。"""
    created = 0
    for cd in city_dicts:
        _, was_created = City.objects.update_or_create(
            code=cd["code"],
            defaults={"name": cd["name"], "province": cd["province"],
                      "lon": cd["lon"], "lat": cd["lat"]},
        )
        created += 1 if was_created else 0
    return created


def record_from_row(row, city_by_code, collected_at):
    """一条 CSV 行 / 采集行 → WeatherRecord 未保存实例。缺城市编码返回 None。"""
    city = city_by_code.get(str(row.get("city_code", "")).strip())
    if city is None:
        return None
    return WeatherRecord(
        city=city,
        forecast_date=_parse_date(row.get("date")),
        collected_at=collected_at,
        is_today=_to_bool(row.get("is_today")),
        weather=(row.get("weather") or "").strip(),
        temp_high=_to_float(row.get("temp_high")),
        temp_low=_to_float(row.get("temp_low")),
        wind_dir=(row.get("wind_dir") or "").strip(),
        wind_level=_to_int(row.get("wind_level")),
        temp_now=_to_float(row.get("temp_now")),
        humidity=_to_float(row.get("humidity")),
        pressure=_to_float(row.get("pressure")),
        aqi=_to_float(row.get("aqi")),
        aqi_level=(row.get("aqi_level") or "").strip(),
    )


def read_csv_rows(path):
    """读 utf-8-sig CSV，返回 dict 行列表。"""
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def records_from_csv_rows(rows, city_by_code):
    """CSV 行 → WeatherRecord 列表（批次时刻 = 行内 collect_time，缺失则 None 丢弃）。"""
    records = []
    for row in rows:
        dt = _parse_dt(row.get("collect_time"))
        if dt is None:
            continue
        rec = record_from_row(row, city_by_code, dt)
        if rec is not None and rec.forecast_date is not None:
            records.append(rec)
    return records


def records_from_city_data(city_data, city_by_code, collected_at):
    """爬虫单城采集结果（fetch_city 返回值）→ WeatherRecord 列表（7 条）。

    city_data 结构同 crawler.spider_weather.WeatherSpider.fetch_city：
      {code,name,province,lon,lat,realtime:{...},forecast:[{date,weather,temp_high,
       temp_low,wind_dir,wind_level,rain_prob}...]}
    forecast[0] 为采集当天（is_today=True，并入 realtime 实时字段）。
    """
    city = city_by_code.get(str(city_data.get("code", "")).strip())
    if city is None:
        return []
    realtime = city_data.get("realtime") or {}
    records = []
    for idx, day in enumerate(city_data.get("forecast") or []):
        is_today = idx == 0
        records.append(WeatherRecord(
            city=city,
            forecast_date=_parse_date(day.get("date")),
            collected_at=collected_at,
            is_today=is_today,
            weather=(day.get("weather") or "").strip(),
            temp_high=_to_float(day.get("temp_high")),
            temp_low=_to_float(day.get("temp_low")),
            wind_dir=(day.get("wind_dir") or "").strip(),
            wind_level=_to_int(day.get("wind_level")),
            temp_now=_to_float(realtime.get("temp_now")) if is_today else None,
            humidity=_to_float(realtime.get("humidity")) if is_today else None,
            pressure=_to_float(realtime.get("pressure")) if is_today else None,
            aqi=_to_float(realtime.get("aqi")) if is_today else None,
            aqi_level=(realtime.get("aqi_level") or "").strip() if is_today else "",
        ))
    return records


def save_records(records):
    """幂等入库：按 (city, forecast_date, collected_at) 去重，返回新建数。"""
    created = 0
    for rec in records:
        _, was_created = WeatherRecord.objects.get_or_create(
            city=rec.city,
            forecast_date=rec.forecast_date,
            collected_at=rec.collected_at,
            defaults={
                "is_today": rec.is_today,
                "weather": rec.weather,
                "temp_high": rec.temp_high,
                "temp_low": rec.temp_low,
                "wind_dir": rec.wind_dir,
                "wind_level": rec.wind_level,
                "temp_now": rec.temp_now,
                "humidity": rec.humidity,
                "pressure": rec.pressure,
                "aqi": rec.aqi,
                "aqi_level": rec.aqi_level,
            },
        )
        created += 1 if was_created else 0
    return created
