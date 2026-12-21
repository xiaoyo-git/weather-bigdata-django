# -*- coding: utf-8 -*-
"""城市列表：全国 31 个主要城市（省会 + 直辖市）的天气网城市编码和经纬度。

城市编码来自中国天气网（www.weather.com.cn），
例如北京 101010100，用于拼接天气接口 URL。
经纬度用于 ECharts 地图标注位置。
"""

# 字段：城市编码 code、城市名 name、省份 province、经度 lon、纬度 lat
CITIES = [
    {"code": "101010100", "name": "北京", "province": "北京", "lon": 116.41, "lat": 39.90},
    {"code": "101020100", "name": "上海", "province": "上海", "lon": 121.47, "lat": 31.23},
    {"code": "101030100", "name": "天津", "province": "天津", "lon": 117.19, "lat": 39.08},
    {"code": "101040100", "name": "重庆", "province": "重庆", "lon": 106.55, "lat": 29.56},
    {
        "code": "101050101",
        "name": "哈尔滨",
        "province": "黑龙江",
        "lon": 126.53,
        "lat": 45.80,
    },
    {"code": "101060101", "name": "长春", "province": "吉林", "lon": 125.32, "lat": 43.82},
    {"code": "101070101", "name": "沈阳", "province": "辽宁", "lon": 123.43, "lat": 41.80},
    {
        "code": "101080101",
        "name": "呼和浩特",
        "province": "内蒙古",
        "lon": 111.75,
        "lat": 40.84,
    },
    {"code": "101090101", "name": "石家庄", "province": "河北", "lon": 114.51, "lat": 38.04},
    {"code": "101100101", "name": "太原", "province": "山西", "lon": 112.55, "lat": 37.87},
    {"code": "101110101", "name": "西安", "province": "陕西", "lon": 108.94, "lat": 34.34},
    {"code": "101120101", "name": "济南", "province": "山东", "lon": 117.12, "lat": 36.65},
    {"code": "101130101", "name": "乌鲁木齐", "province": "新疆", "lon": 87.62, "lat": 43.82},
    {"code": "101140101", "name": "拉萨", "province": "西藏", "lon": 91.13, "lat": 29.65},
    {"code": "101150101", "name": "西宁", "province": "青海", "lon": 101.78, "lat": 36.62},
    {"code": "101160101", "name": "兰州", "province": "甘肃", "lon": 103.83, "lat": 36.06},
    {"code": "101170101", "name": "银川", "province": "宁夏", "lon": 106.28, "lat": 38.49},
    {"code": "101180101", "name": "郑州", "province": "河南", "lon": 113.63, "lat": 34.75},
    {"code": "101190101", "name": "南京", "province": "江苏", "lon": 118.80, "lat": 32.06},
    {"code": "101200101", "name": "武汉", "province": "湖北", "lon": 114.31, "lat": 30.52},
    {"code": "101210101", "name": "杭州", "province": "浙江", "lon": 120.15, "lat": 30.28},
    {"code": "101220101", "name": "合肥", "province": "安徽", "lon": 117.28, "lat": 31.86},
    {"code": "101230101", "name": "福州", "province": "福建", "lon": 119.30, "lat": 26.08},
    {"code": "101240101", "name": "南昌", "province": "江西", "lon": 115.86, "lat": 28.68},
    {"code": "101250101", "name": "长沙", "province": "湖南", "lon": 112.94, "lat": 28.23},
    {"code": "101260101", "name": "贵阳", "province": "贵州", "lon": 106.71, "lat": 26.57},
    {"code": "101270101", "name": "成都", "province": "四川", "lon": 104.07, "lat": 30.67},
    {"code": "101280101", "name": "广州", "province": "广东", "lon": 113.26, "lat": 23.13},
    {"code": "101290101", "name": "昆明", "province": "云南", "lon": 102.83, "lat": 24.88},
    {"code": "101300101", "name": "南宁", "province": "广西", "lon": 108.37, "lat": 22.82},
    {"code": "101310101", "name": "海口",   "province": "海南",   "lon": 110.33, "lat": 20.03},
    # 常驻城市：嘉兴（浙江地级市，用户所在地）
    {"code": "101210301", "name": "嘉兴",   "province": "浙江",   "lon": 120.75, "lat": 30.75},
]


def get_cities():
    """返回全部城市列表的副本。"""
    return list(CITIES)


def get_city(name):
    """按城市名查找城市，找不到返回 None。"""
    for city in CITIES:
        if city["name"] == name:
            return city
    return None
