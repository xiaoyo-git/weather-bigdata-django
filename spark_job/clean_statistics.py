# -*- coding: utf-8 -*-
"""第二阶段：PySpark 清洗统计。

读取第一阶段生成的 raw_weather.csv，做三步处理：
  1. 去空值   —— 丢弃缺少温度（temp_high/temp_low）的行（每天必须有高低温）
  2. 异常过滤 —— 温度/湿度/气压/AQI/风力 超出合理范围的行剔除
  3. 分组统计 —— 按城市算出均值/最大/最小值等，写 result_statistics.csv

运行方式（项目根目录，weather 环境）：
    python spark_job/clean_statistics.py                     # 处理默认输入，输出到 spark_job/output/
    python spark_job/clean_statistics.py --input 自定义.csv --output 输出.csv

说明：
  - 全程 master("local[*]") 本地模式，不依赖 Hadoop/HDFS/Spark 服务端
  - pyspark 自带 JVM 与 Spark 内核，无需单独安装 Spark
"""

import argparse
import os
import sys

# 让脚本可以直接运行（不依赖安装）
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pyspark.sql import SparkSession, Window          # noqa: E402
from pyspark.sql import functions as F                # noqa: E402

# ---------- 路径配置 ----------
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_INPUT = os.path.join(BASE_DIR, "crawler", "output", "raw_weather.csv")
DEFAULT_OUTPUT = os.path.join(BASE_DIR, "spark_job", "output", "result_statistics.csv")

# ---------- 合理范围常量（异常过滤用） ----------
TEMP_RANGE = (-60.0, 60.0)          # 气温（℃）：中国极端 -52.3（漠河）~ 49.6（吐鲁番）
HUMIDITY_RANGE = (0.0, 100.0)       # 相对湿度（%）
PRESSURE_RANGE = (500.0, 1100.0)    # 气压（hPa）：高原低压 ~ 高压
AQI_RANGE = (0.0, 500.0)            # 空气质量指数：国标 0~500
WIND_LEVEL_RANGE = (0.0, 17.0)      # 风力等级：蒲福风级 0~17

# ---------- 结果 CSV 字段（顺序固定） ----------
RESULT_COLUMNS = [
    "city_code", "city_name",
    "avg_temp", "max_temp", "min_temp",
    "avg_humidity", "avg_aqi", "max_wind_level",
    "dominant_weather", "sample_count",
]


def get_spark_session(app_name="weather-clean-statistics"):
    """创建本地模式 SparkSession（local[*]，不依赖任何集群）。"""
    return (SparkSession.builder
            .master("local[*]")
            .appName(app_name)
            .config("spark.sql.shuffle.partitions", "4")   # 小数据，减少 shuffle 分区
            .config("spark.ui.enabled", "false")           # 本地脚本无需 Web UI
            .getOrCreate())


def _strip_bom_columns(df):
    """去掉因 utf-8-sig BOM 带来的首列名前缀（\\ufeff）。"""
    for old in df.columns:
        new = old.lstrip("﻿")
        if new != old:
            df = df.withColumnRenamed(old, new)
    return df


def load_raw_csv(spark, path):
    """读取第一阶段生成的 raw_weather.csv（utf-8-sig）。"""
    df = (spark.read
          .option("header", True)
          .option("inferSchema", True)
          .csv(path))
    df = _strip_bom_columns(df)
    # 数值列统一转 double，避免 int/double 混用导致聚合出错
    for col_name in ("temp_high", "temp_low", "wind_level", "rain_prob",
                     "temp_now", "humidity", "pressure", "aqi"):
        if col_name in df.columns:
            df = df.withColumn(col_name, F.col(col_name).cast("double"))
    return df


def clean_data(df):
    """去空值 + 异常过滤。

    规则：
      1. 温度（temp_high/temp_low）缺失的行直接丢弃 —— 每天必须有高低温
      2. 温度超出 TEMP_RANGE 的行丢弃
      3. 湿度/气压/AQI/风力：只有"有值但超出合理范围"才丢弃；
         空值保留（非今天的行这些字段本来就为空，属正常）
    """
    # 1. 去空值：统计基础字段必须有值
    df = df.dropna(subset=["temp_high", "temp_low"])

    # 2. 温度范围过滤
    df = df.filter(
        F.col("temp_high").between(*TEMP_RANGE)
        & F.col("temp_low").between(*TEMP_RANGE)
    )

    # 3. 其他字段：空值保留，仅过滤"有值但异常"
    for col_name, (low, high) in (
        ("humidity", HUMIDITY_RANGE),
        ("pressure", PRESSURE_RANGE),
        ("aqi", AQI_RANGE),
        ("wind_level", WIND_LEVEL_RANGE),
    ):
        if col_name in df.columns:
            df = df.filter(
                F.col(col_name).isNull()
                | F.col(col_name).between(low, high)
            )
    return df


def _dominant_weather(df):
    """统计每个城市出现次数最多的天气（众数）。

    用窗口函数按出现次数排序取第一条；次数相同时按天气名升序保证确定性。
    """
    counted = (df.filter(F.col("weather").isNotNull())
                 .groupBy("city_code", "city_name", "weather")
                 .agg(F.count("*").alias("cnt")))
    window = (Window.partitionBy("city_code", "city_name")
              .orderBy(F.col("cnt").desc(), F.col("weather").asc()))
    return (counted.withColumn("rn", F.row_number().over(window))
                   .filter(F.col("rn") == 1)
                   .select("city_code", "city_name",
                           F.col("weather").alias("dominant_weather")))


def compute_statistics(df):
    """按城市分组统计，返回结果 DataFrame（列顺序见 RESULT_COLUMNS）。"""
    # 每日平均气温 = (最高温 + 最低温) / 2，再对样本求平均
    df = df.withColumn("temp_avg", (F.col("temp_high") + F.col("temp_low")) / 2)

    stats = df.groupBy("city_code", "city_name").agg(
        F.round(F.avg("temp_avg"), 2).alias("avg_temp"),
        F.max("temp_high").alias("max_temp"),
        F.min("temp_low").alias("min_temp"),
        F.round(F.avg("humidity"), 2).alias("avg_humidity"),
        F.round(F.avg("aqi"), 2).alias("avg_aqi"),
        F.max("wind_level").alias("max_wind_level"),
        F.count("*").alias("sample_count"),
    )

    result = stats.join(_dominant_weather(df),
                        on=["city_code", "city_name"], how="left")
    return result.select(*RESULT_COLUMNS).orderBy("city_code")


def save_statistics(df, output_path):
    """把统计结果写成 CSV（utf-8-sig，Excel 打开不乱码，与第一阶段一致）。

    结果数据量小（约 31 城市），用 toPandas 写单文件并带 BOM。
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    pdf = df.toPandas()
    pdf.to_csv(output_path, index=False, encoding="utf-8-sig")
    return len(pdf)


def main():
    parser = argparse.ArgumentParser(description="PySpark 清洗统计第一阶段天气数据")
    parser.add_argument("--input", type=str, default=DEFAULT_INPUT,
                        help="输入 CSV 路径（默认 crawler/output/raw_weather.csv）")
    parser.add_argument("--output", type=str, default=DEFAULT_OUTPUT,
                        help="输出 CSV 路径（默认 spark_job/output/result_statistics.csv）")
    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f"[错误] 输入文件不存在：{args.input}")
        sys.exit(1)

    spark = get_spark_session()
    try:
        print(f"读取数据：{args.input}")
        raw = load_raw_csv(spark, args.input)
        raw_count = raw.count()
        print(f"  原始行数：{raw_count}")

        print("清洗数据（去空值 + 异常过滤）...")
        cleaned = clean_data(raw)
        cleaned_count = cleaned.count()
        print(f"  清洗后行数：{cleaned_count}（剔除 {raw_count - cleaned_count} 行）")

        print("按城市分组统计 ...")
        result = compute_statistics(cleaned)
        n = save_statistics(result, args.output)
        print(f"\n统计完成：共 {n} 个城市，结果保存到 {args.output}")
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
