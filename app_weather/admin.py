# -*- coding: utf-8 -*-
"""Django admin 注册：城市与天气记录可在后台直接管理。"""
from django.contrib import admin

from .models import City, WeatherRecord


@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "province", "lon", "lat")
    search_fields = ("name", "code")
    ordering = ("code",)


@admin.register(WeatherRecord)
class WeatherRecordAdmin(admin.ModelAdmin):
    list_display = ("city", "forecast_date", "is_today", "weather",
                    "temp_high", "temp_low", "aqi", "collected_at")
    list_filter = ("is_today", "collected_at")
    search_fields = ("city__name",)
    date_hierarchy = "collected_at"
