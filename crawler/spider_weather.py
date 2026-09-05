# -*- coding: utf-8 -*-
"""中国天气网爬虫：采集实时天气（含 AQI）和未来 7 天预报。

接口说明（均为公开接口，无需注册 key）：
1. 实时天气：http://d1.weather.com.cn/sk_2d/{城市码}.html?_=时间戳
   返回 JSONP：var dataSK = {...};  字段含 温度/湿度/风向/风力/气压/AQI 等
2. 7 天预报：http://www.weather.com.cn/weather/{城市码}.shtml
   返回 HTML，用 BeautifulSoup 解析 7 天的 天气/最高最低温/风向风力

为降低被封风险：
- 请求带浏览器 User-Agent 和 Referer
- 每个城市之间随机间隔 1~1.5 秒
- 单个请求失败自动重试 3 次
"""

import json
import random
import re
import time
from datetime import date, datetime, timedelta

import requests
from bs4 import BeautifulSoup

# ---------- 请求相关配置 ----------
BASE_SK_URL = "http://d1.weather.com.cn/sk_2d/{code}.html?_={ts}"
BASE_FORECAST_URL = "http://www.weather.com.cn/weather/{code}.shtml"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0 Safari/537.36",
    "Referer": "http://www.weather.com.cn/",
}
RETRY_TIMES = 3  # 每个接口失败重试次数
REQUEST_INTERVAL = (1, 1.5)  # 每次请求后的随机间隔（秒）


# ---------- 解析工具函数（纯函数，便于单元测试） ----------


def extract_jsonp(text):
    """从 JSONP 响应中提取 JSON 数据。

    中国天气网返回两种形式：
    A. var dataSK = {...};                    （JSON 对象字面量）
    B. var dataDZ = "{...}";                  （字符串包裹的 JSON）
    """
    text = text.strip()
    # 形式 A：直接匹配 {...}
    match = re.search(r"=\s*(\{.*\})\s*;?\s*$", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass
    # 形式 B：匹配引号包裹的字符串，用 json 反解转义（\uXXXX 等）
    match = re.search(r'=\s*"(.+)"\s*;?\s*$', text, re.DOTALL)
    if match:
        raw = json.loads('"' + match.group(1) + '"')
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            pass
    raise ValueError("无法从 JSONP 响应中提取 JSON: " + text[:80])


def extract_int(text):
    """从字符串中提取整数，如 '25℃' -> 25、'30%' -> 30；提取不到返回 None。"""
    if not text:
        return None
    match = re.search(r"-?\d+", text)
    return int(match.group(0)) if match else None


def parse_wind_level(text):
    """解析风力等级文本为整数等级。

    天气网页面的风力文本有多种写法，逐个处理：
      '<3级'    -> 2（小于 3 级，等级代表值取 N-1）
      '3级'     -> 3
      '3-4级'/'3~4级'/'3～4级' -> 4（区间取上限，配合 max 统计语义）
      解析不到   -> None

    注意：不能用 extract_int（只取首个数字），否则 '<3级' 会被误存为 3。
    """
    if not text:
        return None
    s = str(text).strip()
    # 区间写法：a-b / a~b / a～b / a到b -> 取上限 b
    match = re.search(r"(\d+)\s*[-~～至到]\s*(\d+)", s)
    if match:
        return int(match.group(2))
    # '小于 N 级'：<N -> N-1
    match = re.search(r"<\s*(\d+)", s)
    if match:
        return max(0, int(match.group(1)) - 1)
    # 单数字写法：N级 / 微风带数字
    match = re.search(r"\d+", s)
    return int(match.group(0)) if match else None


def to_float(text):
    """把字符串转浮点数（支持带小数的温度），失败返回 None。"""
    if not text:
        return None
    try:
        return float(text)
    except (ValueError, TypeError):
        return None


def aqi_level_name(aqi):
    """根据 AQI 数值推断空气质量等级（国家标准）。"""
    if aqi is None:
        return None
    if aqi <= 50:
        return "优"
    if aqi <= 100:
        return "良"
    if aqi <= 150:
        return "轻度污染"
    if aqi <= 200:
        return "中度污染"
    if aqi <= 300:
        return "重度污染"
    return "严重污染"


def parse_realtime(text):
    """解析实时天气 JSONP，返回规范化字段 dict。

    真实 dataSK 字段名（实测）：
      temp 温度 / weather 天气 / WD 风向 / WS 风力 / SD 湿度 /
      qy 气压 / aqi 空气质量指数 / aqi_pm25 PM2.5
    """
    data = extract_jsonp(text)
    aqi = extract_int(data.get("aqi") or data.get("AQI"))
    return {
        "temp_now": to_float(data.get("temp")),
        "weather": data.get("weather"),
        "wind_dir": data.get("WD") or data.get("wind"),
        "wind_level": extract_int(data.get("WS") or data.get("winds")),
        "humidity": extract_int(
            data.get("SD") or data.get("sd") or data.get("humidity")
        ),
        "pressure": extract_int(data.get("qy") or data.get("pressure")),
        "aqi": aqi,
        "aqi_level": aqi_level_name(aqi),
    }


def parse_forecast_html(html, today=None):
    """解析 7 天预报 HTML，返回未来 7 天的预报列表（每天一个 dict）。

    页面结构（www.weather.com.cn/weather/{code}.shtml）：
      <ul class="t clearfix">
        <li>  <h1>14日（今天）</h1>
              <p class="wea">晴</p>
              <p class="tem"><span>31</span>/<i>24℃</i></p>
              <p class="win"><em><span title="南风"></span>...</em><i>2级</i></p>
    """
    if today is None:
        today = date.today()
    soup = BeautifulSoup(html, "html.parser")
    ul = soup.find("ul", class_="t")
    if not ul:
        raise ValueError("未在页面中找到 7 天预报区域（ul.t）")

    forecast = []
    for index, li in enumerate(ul.find_all("li", recursive=False)[:7]):
        # 日期：按"今天 + 索引偏移"推算，最可靠
        the_date = today + timedelta(days=index)

        wea_tag = li.find("p", class_="wea")
        weather = wea_tag.get_text(strip=True) if wea_tag else None

        tem_tag = li.find("p", class_="tem")
        temp_high = temp_low = None
        if tem_tag:
            span = tem_tag.find("span")  # 高温（部分场景可能缺失）
            i_tag = tem_tag.find("i")  # 低温
            temp_high = extract_int(span.get_text()) if span else None
            temp_low = extract_int(i_tag.get_text()) if i_tag else None

        # 风向在 em > span[title] 属性里，风力在 i 标签的文本里
        win_tag = li.find("p", class_="win")
        wind_dir = wind_level = None
        if win_tag:
            em = win_tag.find("em")
            if em:
                span = em.find("span")
                if span and span.has_attr("title"):
                    wind_dir = span["title"]
            i_tag = win_tag.find("i")
            if i_tag:
                # 风力转成整数等级（'<3级' -> 2、'3-4级' -> 4、'3级' -> 3）
                wind_level = parse_wind_level(i_tag.get_text(strip=True))

        forecast.append(
            {
                "date": the_date.isoformat(),
                "weather": weather,
                "temp_high": temp_high,
                "temp_low": temp_low,
                "wind_dir": wind_dir,
                "wind_level": wind_level,
                "rain_prob": None,  # 7 天页不含降水概率，保留字段占位
            }
        )
    return forecast


# ---------- 爬虫主类 ----------


class WeatherSpider:
    """中国天气网爬虫：负责请求接口并返回整理好的数据。"""

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(HEADERS)

    def _get(self, url):
        """发送 GET 请求，失败自动重试；全部失败抛异常。"""
        last_error = None
        for _ in range(RETRY_TIMES):
            try:
                resp = self.session.get(url, timeout=10)
                if resp.status_code == 200:
                    resp.encoding = "utf-8"
                    return resp.text
                last_error = Exception(f"HTTP {resp.status_code}")
            except requests.RequestException as exc:
                last_error = exc
            time.sleep(random.uniform(*REQUEST_INTERVAL))
        raise last_error or Exception("请求失败")

    def _fetch_realtime(self, code):
        """请求实时天气接口，返回规范化字段 dict。"""
        url = BASE_SK_URL.format(code=code, ts=int(time.time() * 1000))
        return parse_realtime(self._get(url))

    def _fetch_forecast(self, code):
        """请求 7 天预报页面，返回未来 7 天预报列表。"""
        url = BASE_FORECAST_URL.format(code=code)
        return parse_forecast_html(self._get(url))

    def fetch_city(self, city):
        """采集单个城市的完整数据。

        返回 dict：
          - 城市基本信息 + collect_time 采集时间
          - realtime：实时天气（含 AQI）
          - forecast：未来 7 天预报列表
        """
        code = city["code"]
        realtime = self._fetch_realtime(code)
        forecast = self._fetch_forecast(code)
        collect_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        result = dict(city)  # 复制城市信息（code/name/province/lon/lat）
        result["collect_time"] = collect_time
        result["realtime"] = realtime
        result["forecast"] = forecast
        return result
