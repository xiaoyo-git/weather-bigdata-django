# -*- coding: utf-8 -*-
"""Wave 2 测试：登录流 + JSON API 端到端（client → view → services → ORM）。

运行：python manage.py test app_weather
"""
import json
from datetime import date, timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from app_weather import ingest
from app_weather.models import City, WeatherRecord

BJ = {"code": "101010100", "name": "北京", "province": "北京", "lon": 116.41, "lat": 39.90}
SH = {"code": "101020100", "name": "上海", "province": "上海", "lon": 121.47, "lat": 31.23}


def _mk_batch(city, col_str, today_extra=None):
    """为城市建一个 7 天批次（col_str 为采集时刻），返回今天记录。"""
    col = ingest._parse_dt(col_str)
    d0 = date.today()
    today = None
    for i in range(7):
        is_today = i == 0
        kw = dict(
            city=city, forecast_date=d0 + timedelta(days=i), collected_at=col,
            is_today=is_today, weather="晴", temp_high=30 + i, temp_low=20 + i,
            wind_dir="南风", wind_level=2,
        )
        if is_today and today_extra:
            kw.update(today_extra)
        r = WeatherRecord.objects.create(**kw)
        if is_today:
            today = r
    return today


class TestLoginFlow(TestCase):
    """登录登出流 + 未登录保护。"""

    def setUp(self):
        self.user = User.objects.create_user("tester", "t@test.com", "pw-12345")

    def test_api_requires_login(self):
        resp = self.client.get("/api/map")
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/login/", resp.url)

    def test_login_logout_flow(self):
        resp = self.client.post("/login/", {"username": "tester", "password": "pw-12345"})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, "/")            # LOGIN_REDIRECT_URL
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "tester")
        resp = self.client.post(reverse("logout"))
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/login/", resp.url)         # LOGOUT_REDIRECT_URL
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 302)    # 登出后回登录页

    def test_logout_get_returns_405(self):
        """登出只接受 POST（Django 安全默认）：GET 点击链接应被拒。"""
        self.client.login(username="tester", password="pw-12345")
        resp = self.client.get(reverse("logout"))
        self.assertEqual(resp.status_code, 405)


class TestApi(TestCase):
    """API 端到端：每城最新批次口径。"""

    @classmethod
    def setUpTestData(cls):
        cls.bj = City.objects.create(**BJ)
        cls.sh = City.objects.create(**SH)
        cls.user = User.objects.create_user("tester", "t@test.com", "pw-12345")

    def setUp(self):
        self.client.force_login(self.user)

    def _seed(self):
        # 北京：旧批(09-04 AQI=999 异常值) + 新批(09-05 高温小雨 AQI=160)
        _mk_batch(self.bj, "2026-09-04 06:30:00",
                  today_extra={"weather": "晴", "temp_high": 30, "temp_low": 20,
                               "temp_now": 25.0, "aqi": 999.0, "aqi_level": "严重污染"})
        today_bj = _mk_batch(self.bj, "2026-09-05 06:30:00",
                             today_extra={"weather": "小雨", "temp_high": 35, "temp_low": 20,
                                          "temp_now": 28.4, "humidity": 60.0,
                                          "aqi": 160.0, "aqi_level": "中度污染"})
        # 上海：单批(09-05)
        _mk_batch(self.sh, "2026-09-05 06:30:00",
                  today_extra={"weather": "晴", "temp_high": 31, "temp_low": 24,
                               "temp_now": 27.0, "humidity": 55.0,
                               "aqi": 30.0, "aqi_level": "优"})
        return today_bj

    def test_map_uses_latest_batch(self):
        self._seed()
        resp = self.client.get("/api/map")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["count"], 2)
        bj = next(p for p in data["points"] if p["code"] == BJ["code"])
        # 取的是 09-05 新批（AQI 160），而非旧批的 999
        self.assertEqual(bj["aqi"], 160.0)
        self.assertEqual(bj["lon"], 116.41)
        self.assertEqual(bj["province"], "北京")  # 省域填色需要省份字段

    def test_city_series_with_tips(self):
        today_bj = self._seed()
        resp = self.client.get(f"/api/city/{BJ['code']}")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["city"]["name"], "北京")
        self.assertEqual(len(data["days"]), 7)
        first = data["days"][0]
        self.assertTrue(first["is_today"])
        self.assertEqual(first["temp_high"], 35.0)
        # 高温 + 温差 15 + 雨天 + AQI 160 → 4 条规则提示
        tips = first["tips"]
        self.assertEqual(len(tips), 4)
        self.assertTrue(any("防暑" in t for t in tips))
        self.assertTrue(any("温差" in t for t in tips))
        self.assertTrue(any("带伞" in t for t in tips))
        self.assertTrue(any("减少外出" in t for t in tips))

    def test_city_series_unknown_code(self):
        resp = self.client.get("/api/city/999999999")
        self.assertEqual(resp.status_code, 404)

    def test_rankings_structure(self):
        self._seed()
        resp = self.client.get("/api/rankings")
        data = resp.json()
        self.assertEqual(len(data["temp"]), 2)
        self.assertEqual(len(data["aqi"]), 2)
        self.assertEqual(data["aqi"][0]["code"], SH["code"])  # AQI 升序后上海 30 在最前

    def test_table_filter(self):
        self._seed()
        all_rows = self.client.get("/api/table").json()["rows"]
        self.assertEqual(len(all_rows), 2)
        bj_rows = self.client.get("/api/table", {"name": "北京"}).json()["rows"]
        self.assertEqual(len(bj_rows), 1)
        self.assertEqual(bj_rows[0]["name"], "北京")
        # 空筛选结果
        none_rows = self.client.get("/api/table", {"name": "不存在城"}).json()["rows"]
        self.assertEqual(len(none_rows), 0)

    def test_logout_rendered_as_post_form(self):
        """欢迎页的「退出登录」必须是 POST 表单，不能用 GET 链接（会 405）。"""
        resp = self.client.get("/")
        html = resp.content.decode()
        self.assertNotIn('href="/logout/"', html)      # RED 锚：当前模板是 GET 链接
        self.assertIn('name="logout"', html)           # 应为带 name 的提交按钮
