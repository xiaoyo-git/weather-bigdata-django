# -*- coding: utf-8 -*-
"""第一阶段入口脚本：一键采集全国 31 个主要城市天气数据并生成 CSV。

用法（在项目根目录 d:\\DJango 下执行）：
    conda activate weather
    python crawler/run.py                  # 采集全部城市
    python crawler/run.py --cities 北京,上海   # 只采集指定城市
    python crawler/run.py --limit 3         # 只采集前 3 个城市（快速试跑）

输出文件：crawler/output/raw_weather.csv
"""

import argparse
import os
import sys
import time

# 让脚本可以直接运行（不依赖安装）
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crawler.city_list import get_cities, get_city          # noqa: E402
from crawler.data_clean import city_to_rows, save_raw_csv    # noqa: E402
from crawler.spider_weather import WeatherSpider             # noqa: E402

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "crawler", "output")
OUTPUT_CSV = os.path.join(OUTPUT_DIR, "raw_weather.csv")


def main():
    parser = argparse.ArgumentParser(description="采集全国主要城市天气数据")
    parser.add_argument("--cities", type=str, default=None,
                        help="只采集指定城市，用逗号分隔，如：北京,上海")
    parser.add_argument("--limit", type=int, default=None,
                        help="只采集前 N 个城市（快速试跑用）")
    args = parser.parse_args()

    # 确定要采集的城市列表
    if args.cities:
        cities = []
        for name in args.cities.split(","):
            name = name.strip()
            city = get_city(name)
            if city:
                cities.append(city)
            else:
                print(f"[警告] 未找到城市：{name}")
    else:
        cities = get_cities()
    if args.limit:
        cities = cities[:args.limit]

    print(f"开始采集 {len(cities)} 个城市 ...")
    spider = WeatherSpider()

    all_rows = []
    success, failed = 0, []
    for i, city in enumerate(cities, 1):
        try:
            print(f"  [{i}/{len(cities)}] 正在采集 {city['name']} ...")
            city_data = spider.fetch_city(city)
            all_rows.extend(city_to_rows(city_data))
            success += 1
        except Exception as exc:
            print(f"  [失败] {city['name']}：{exc}")
            failed.append(city["name"])
        time.sleep(0.5)   # 城市之间再留一点间隔

    if not all_rows:
        print("没有任何数据被采集成功，请检查网络或稍后重试。")
        sys.exit(1)

    total = save_raw_csv(all_rows, OUTPUT_CSV)
    print(f"\n采集完成：成功 {success} 个城市，失败 {len(failed)} 个（{failed}）")
    print(f"共生成 {total} 行数据，保存到：{OUTPUT_CSV}")


if __name__ == "__main__":
    main()
