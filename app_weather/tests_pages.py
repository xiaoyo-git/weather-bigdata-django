# -*- coding: utf-8 -*-
"""Wave 3 页面渲染测试：登录态四个页面 200 + 关键内容/分页/筛选。

运行：python manage.py test app_weather.tests_pages
"""
from datetime import date, timedelta

from django.contrib.auth.models import User
from django.test import TestCase

from app_weather import ingest
from app_weather.models import City, WeatherRecord

BJ = {"code": "101010100", "name": "北京", "province": "北京", "lon": 116.41, "lat": 39.90}
SH = {"code": "101020100", "name": "上海", "province": "上海", "lon": 121.47, "lat": 31.23}


def _today_record(city, code, weather, high, low, aqi):
    col = ingest._parse_dt("2026-09-05 06:30:00")
    WeatherRecord.objects.create(
        city=city, forecast_date=date.today(), collected_at=col, is_today=True,
        weather=weather, temp_high=high, temp_low=low, wind_dir="南风", wind_level=2,
        temp_now=high - 3, humidity=50.0, aqi=aqi, aqi_level="良")


class TestPages(TestCase):
    """页面渲染 + 服务端表格分页/筛选。"""

    @classmethod
    def setUpTestData(cls):
        bj = City.objects.create(**BJ)
        sh = City.objects.create(**SH)
        _today_record(bj, BJ["code"], "晴", 32, 20, 45.0)
        _today_record(sh, SH["code"], "小雨", 30, 24, 22.0)
        User.objects.create_user("tester", "t@test.com", "pw-12345")

    def setUp(self):
        self.client.force_login(User.objects.get(username="tester"))

    def test_home_page(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode()
        self.assertIn("chinaMap", html)             # 地图容器
        self.assertIn("北京", html)                  # 统计卡渲染出城市名
        self.assertIn("Atlas Weather", html)        # base 导航
        self.assertNotIn("href=\"/logout/\"", html)  # 登出仍是 POST 表单

    def test_city_page(self):
        resp = self.client.get(f"/city/{BJ['code']}/")
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode()
        self.assertIn("citySel", html)              # 城市切换下拉
        self.assertIn("北京", html)

    def test_rankings_page(self):
        resp = self.client.get("/rankings/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "平均气温排行")

    def test_table_page_lists_cities(self):
        resp = self.client.get("/table/")
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode()
        self.assertIn("共 2 条", html)
        self.assertIn("北京", html)
        self.assertIn("上海", html)

    def test_table_filter_and_pagination(self):
        resp = self.client.get("/table/", {"name": "北"})
        self.assertContains(resp, "共 1 条")
        self.assertIn("北京", resp.content.decode())
        resp = self.client.get("/table/", {"name": "不存在"})
        self.assertContains(resp, "没有匹配的数据")
        # 分页参数安全（越界页回退到末页/首页，不 500）
        resp = self.client.get("/table/", {"page": "999"})
        self.assertEqual(resp.status_code, 200)
