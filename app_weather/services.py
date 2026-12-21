# -*- coding: utf-8 -*-
"""数据查询服务：所有「展示层取数」统一走这里。

核心口径（与第三阶段文档 §2 一致）：**每座城市取各自最新采集批次**
（WeatherRecord.collected_at 最大的一批），不要求全城同批——单城采集
失败/延迟不影响其余城市展示最新数据。
"""
from collections import OrderedDict
from datetime import date

from django.db.models import Max

from .models import City, WeatherRecord

# 规则式提示阈值
AQI_GOOD = 100          # ≤良
AQI_UNHEALTHY = 150     # 轻度污染线
BIG_TEMP_GAP = 12       # 昼夜温差（℃）
HOT_HIGH = 33           # 高温线（℃）


def latest_batch_time_by_city():
    """{city_id: 该城最新采集时刻}。"""
    qs = (WeatherRecord.objects.values("city_id")
          .annotate(last=Max("collected_at")))
    return {row["city_id"]: row["last"] for row in qs}


def _backfill_high(city_id, forecast_date, fallback):
    """当日/某日行高温缺失时，回填同城同目标日历史任一批次的非空高温预报。

    背景：天气网「今天」格子的预报高温在某些采集时刻会缺失（无稳定时段规律），
    但同一目标日在更早的采集批次里多半已被预报过——用那次的非空高温兜底，
    展示不再出现空最高温。
    """
    if fallback is not None:
        return fallback
    r = (WeatherRecord.objects
         .filter(city_id=city_id, forecast_date=forecast_date, temp_high__isnull=False)
         .order_by("-collected_at").first())
    return r.temp_high if r else None


def _latest_today_by_city():
    """每城最新批次的「今天」记录 -> {city_id: record}。"""
    latest = latest_batch_time_by_city()
    result = {}
    for city_id, last in latest.items():
        rec = (WeatherRecord.objects
               .filter(city_id=city_id, collected_at=last, is_today=True)
               .select_related("city").first())
        if rec is not None:
            result[city_id] = rec
    return result


def map_points():
    """全国地图散点：每城最新实况（温度/AQI/经纬度）。"""
    points = []
    for rec in _latest_today_by_city().values():
        c = rec.city
        points.append({
            "code": c.code, "name": c.name, "province": c.province,
            "lon": c.lon, "lat": c.lat,
            "temp_now": rec.temp_now,
            "weather": rec.weather,
            "wind_dir": rec.wind_dir,
            "wind_level": rec.wind_level,
            "humidity": rec.humidity,
            "aqi": rec.aqi,
            "aqi_level": rec.aqi_level,
            "collected_at": rec.collected_at.strftime("%Y-%m-%d %H:%M"),
        })
    return points


def city_series(city_code):
    """某城最新批次的未来 7 天序列（今天起按日期升序）。"""
    city = City.objects.filter(code=city_code).first()
    if city is None:
        return None
    last = latest_batch_time_by_city().get(city.id)
    if last is None:
        return None
    records = (WeatherRecord.objects
               .filter(city_id=city.id, collected_at=last)
               .order_by("forecast_date"))
    return {
        "city": {"code": city.code, "name": city.name, "province": city.province},
        "collected_at": last.strftime("%Y-%m-%d %H:%M"),
        "days": [
            {
                "date": r.forecast_date.isoformat(),
                "is_today": r.is_today,
                "weather": r.weather,
                "temp_high": _backfill_high(r.city_id, r.forecast_date, r.temp_high),
                "temp_low": r.temp_low,
                "wind_dir": r.wind_dir,
                "wind_level": r.wind_level,
                "temp_now": r.temp_now,
                "humidity": r.humidity,
                "aqi": r.aqi,
                "aqi_level": r.aqi_level,
                "tips": weather_tips(r),
            }
            for r in records
        ],
    }


def rankings():
    """全国排行：按每城最新批的 7 天预报聚合。

    temp —— 平均气温（每日 (高+低)/2 的均值）/ 最高温极值 / 最低温极值
    aqi  —— 实时 AQI（今天的值），含空气质量等级
    """
    latest = latest_batch_time_by_city()
    temp_rows, aqi_rows = [], []
    for city in City.objects.all():
        last = latest.get(city.id)
        if last is None:
            continue
        recs = WeatherRecord.objects.filter(city_id=city.id, collected_at=last)
        highs = [r.temp_high for r in recs if r.temp_high is not None]
        lows = [r.temp_low for r in recs if r.temp_low is not None]
        if not highs and not lows:
            continue
        avg = sum((h + l) / 2 for h, l in zip(highs, lows)) / max(len(highs), 1) \
            if highs and lows else (sum(highs) / len(highs) if highs else None)
        today = recs.filter(is_today=True).first()
        temp_rows.append({
            "code": city.code, "name": city.name,
            "avg_temp": round(avg, 2) if avg is not None else None,
            "max_temp": max(highs) if highs else None,
            "min_temp": min(lows) if lows else None,
        })
        aqi_rows.append({
            "code": city.code, "name": city.name,
            "aqi": today.aqi if today else None,
            "aqi_level": today.aqi_level if today else "",
            "humidity": today.humidity if today else None,
            "temp_now": today.temp_now if today else None,
        })
    temp_rows.sort(key=lambda x: (-(x["avg_temp"] or -999), x["name"]))  # 均温高在前
    aqi_rows.sort(key=lambda x: (x["aqi"] if x["aqi"] is not None else 9999, x["name"]))  # AQI 优在前
    return {"temp": temp_rows, "aqi": aqi_rows}


def table_rows(city_name=None):
    """明细表：每城最新实况行；city_name 为城市名模糊筛选。"""
    rows = []
    for rec in _latest_today_by_city().values():
        c = rec.city
        if city_name and city_name not in c.name:
            continue
        rows.append({
            "code": c.code, "name": c.name, "province": c.province,
            "date": rec.forecast_date.isoformat(),
            "weather": rec.weather,
            "temp_high": _backfill_high(rec.city_id, rec.forecast_date, rec.temp_high),
            "temp_low": rec.temp_low,
            "temp_now": rec.temp_now,
            "wind_dir": rec.wind_dir,
            "wind_level": rec.wind_level,
            "humidity": rec.humidity,
            "aqi": rec.aqi,
            "aqi_level": rec.aqi_level,
            "collected_at": rec.collected_at.strftime("%Y-%m-%d %H:%M"),
        })
    return rows


def city_options():
    """全部城市（城市切换下拉用）。"""
    return [{"code": c.code, "name": c.name, "province": c.province}
            for c in City.objects.all()]


def weather_tips(rec):
    """规则式天气提示（单条记录），返回字符串列表，无提醒返回空表。

    规则（纯函数、易测）：
      1. 高温防暑：最高温或实时温 ≥ 33℃
      2. 昼夜温差：高-低 ≥ 12℃ 提醒添衣
      3. 雨雪带伞：天气含 雨/雪/雷
      4. 空气质量：AQI ≥ 100 给等级建议；≥ 150 建议减少外出
    """
    if rec is None:
        return []
    tips = []
    high = rec.temp_high
    low = rec.temp_low
    if rec.temp_now is not None and rec.temp_now >= HOT_HIGH or \
            high is not None and high >= HOT_HIGH:
        tips.append("气温偏高，注意防暑补水")
    if high is not None and low is not None and (high - low) >= BIG_TEMP_GAP:
        tips.append(f"昼夜温差达 {high - low:.0f}℃，早晚记得添衣")
    if any(k in rec.weather for k in ("雨", "雪", "雷")):
        tips.append("有降水可能，出门记得带伞")
    if rec.aqi is not None:
        if rec.aqi >= AQI_UNHEALTHY:
            tips.append(f"空气质量 {rec.aqi_level or '污染'}（AQI {rec.aqi:.0f}），敏感人群减少外出")
        elif rec.aqi >= AQI_GOOD:
            tips.append(f"空气质量轻度污染（AQI {rec.aqi:.0f}），适当减少剧烈户外运动")
    return tips
