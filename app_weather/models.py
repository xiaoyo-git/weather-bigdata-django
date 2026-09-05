# -*- coding: utf-8 -*-
"""app_weather 数据模型：城市 + 天气采集记录（历史累积）。"""
from django.db import models


class City(models.Model):
    """全国主要城市（省会 + 直辖市，31 个）。静态字典数据，seed 命令灌入。"""

    code = models.CharField("城市编码", max_length=9, unique=True)  # 天气网 9 位编码
    name = models.CharField("城市名", max_length=20)
    province = models.CharField("省份", max_length=20)
    lon = models.FloatField("经度")
    lat = models.FloatField("纬度")

    class Meta:
        ordering = ["code"]
        verbose_name = "城市"
        verbose_name_plural = "城市"

    def __str__(self):
        return f"{self.name}({self.code})"


class WeatherRecord(models.Model):
    """一次采集产生的一条天气记录。

    采集语义（历史累积）：
      - 每次全量采集 = 31 城市 × 未来 7 天预报，同一时刻写入的为同一批次
      - 唯一键 (city, forecast_date, collected_at)：同城同目标日在不同采集批次
        可并存（不同 collected_at），从而保留预报随发布日演进的原始历史
      - 页面展示「当前 7 天」取 collected_at 最新的一批
    """

    city = models.ForeignKey(City, on_delete=models.CASCADE, related_name="records",
                             verbose_name="城市")
    forecast_date = models.DateField("预报目标日期", db_index=True)
    collected_at = models.DateTimeField("采集时刻（批次）", db_index=True)
    is_today = models.BooleanField("是否采集当天", default=False)

    # 预报字段（每一天都有）
    weather = models.CharField("天气现象", max_length=30, blank=True, default="")
    temp_high = models.FloatField("最高温(℃)", null=True, blank=True)
    temp_low = models.FloatField("最低温(℃)", null=True, blank=True)
    wind_dir = models.CharField("风向", max_length=20, blank=True, default="")
    wind_level = models.IntegerField("风力等级", null=True, blank=True)

    # 实时字段（仅 is_today=True 的记录有值）
    temp_now = models.FloatField("实时温度(℃)", null=True, blank=True)
    humidity = models.FloatField("湿度(%)", null=True, blank=True)
    pressure = models.FloatField("气压(hPa)", null=True, blank=True)
    aqi = models.FloatField("空气质量指数", null=True, blank=True)
    aqi_level = models.CharField("空气质量等级", max_length=10, blank=True, default="")

    class Meta:
        ordering = ["-collected_at", "forecast_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["city", "forecast_date", "collected_at"],
                name="uniq_city_date_batch",
            ),
        ]
        indexes = [
            models.Index(fields=["city", "forecast_date"], name="idx_city_fdate"),
        ]
        verbose_name = "天气记录"
        verbose_name_plural = "天气记录"

    def __str__(self):
        return f"{self.city.name} {self.forecast_date} @{self.collected_at:%m-%d %H:%M}"
