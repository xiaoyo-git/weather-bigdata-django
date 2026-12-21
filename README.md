# 全国天气数据可视化

从中国天气网抓取 32 个城市的实时天气与 7 天预报 → PySpark 清洗统计 → Django + ECharts 做成交互式网站。

## 系统架构与数据流

```mermaid
flowchart LR
    W["中国天气网<br/>weather.com.cn"]
    CSV["raw_weather.csv<br/>32 城 × 7 天"]
    SPARK["PySpark 清洗统计<br/>spark_job/"]
    OUT["result_statistics.csv"]
    DB[("SQLite<br/>WeatherRecord")]
    WEB["Django 站点<br/>app_weather/"]
    CHART["ECharts 页面"]

    W -->|"crawler/run.py"| CSV
    CSV --> SPARK --> OUT
    CSV -->|"manage.py seed"| DB
    W -.->|"manage.py collect_daily<br/>定时 / 启动补采"| DB
    DB --> WEB -->|"/api/*"| CHART
```

## 功能概览

| 模块 | 内容 |
|---|---|
| 数据采集 | 32 城（31 个省会/直辖市 + 嘉兴）· 实时天气 + 7 天预报 + 空气质量 AQI |
| 数据清洗 | PySpark 本地模式：去空值 → 异常过滤 → 分城统计（均值 / 极值 / 众数天气） |
| 数据存储 | SQLite：`City` + `WeatherRecord`，按 (城市, 目标日期, 采集批次) 累积历史 |
| 网站 | 登录 / 注册 / 登出 · 全国地图 · 城市详情 · 全国排行 · 数据表格 · 后台管理 |
| 自动采集 | 每日 06:30 定时 + 启动时若当天未采则自动补采 |
| 天气提示 | 规则式（高温 / 昼夜温差 / 雨雪 / AQI），纯函数、无外部依赖 |

## 快速开始

前提：Python 3.10；JDK 8/11 仅在跑 PySpark 时需要。

```bash
# 1. 独立环境 + 装依赖
conda create -n weather python=3.10 -y && conda activate weather
pip install -r requirements.txt

# 2. 建表 + 灌初始数据（读 crawler/output/raw_weather.csv，幂等）
python manage.py migrate
python manage.py seed

# 3. 启动
python manage.py runserver
```

浏览器打开 <http://127.0.0.1:8000>；首次使用先在 `/register/` 注册账号，登录后进入全国地图。

> Windows 环境可直接运行 `launch_demo.bat`（已内置当天自动补采开关）。

## 页面与 API

| 页面 | 路径 | 说明 |
|---|---|---|
| 全国地图 | `/` | 省份按实时温度填色；最热 / 最凉 / 空气最优三张卡 |
| 城市详情 | `/city/<城市编码>/` | 7 天高低温折线 + 逐日卡片 + 规则提示（例 `/city/101010100/` 北京） |
| 全国排行 | `/rankings/` | 平均气温 / AQI 两张条形图 |
| 数据表格 | `/table/?name=北京` | 分页明细，可按城市名筛选 |
| 登录 / 注册 | `/login/` `/register/` | 除这两页外，全部页面与 API 都需登录 |
| 后台管理 | `/admin/` | City / WeatherRecord 直接查看与修改 |

| API（均需登录） | 返回 |
|---|---|
| `/api/map` | 32 城最新实况（经纬度 / 温度 / AQI / 湿度） |
| `/api/city/<code>` | 该城最新 7 天序列 + 每日提示 |
| `/api/rankings` | 均温排行 / AQI 排行 |
| `/api/table?name=北京` | 城市明细（可选筛选） |
| `/api/cities` | 城市清单（切换下拉用） |

## 自动采集机制

```mermaid
flowchart TD
    A["runserver 启动<br/>DJANGO_ENABLE_SCHEDULER=1"] --> B{"今天已有采集批次？"}
    B -->|否| C["2 秒后自动采集<br/>32 城 → 新批次入库"]
    B -->|是| D["跳过"]
    E["每日 06:30 定时器"] --> C
    F["手动 / Windows 计划任务<br/>manage.py collect_daily"] --> C
```

| 方式 | 触发场景 | 入口 |
|---|---|---|
| 启动补采（主） | 打开网站时当天还没采 | `launch_demo.bat`（已设开关） |
| 每日定时（辅） | 服务常驻跨天 | 同上，时刻由 `SCHEDULER_HOUR/MINUTE` 控制 |
| 手动 / 计划任务 | 随时补采 | `python manage.py collect_daily [--limit N]` |

> 每次采集 = 新增一个批次。页面永远取「每座城市各自的最新批次」——某城采集失败不影响其余城市展示。

## 三阶段数据流程

| 阶段 | 入口命令 | 产物 |
|---|---|---|
| ① 采集 | `python crawler/run.py` | `crawler/output/raw_weather.csv` |
| ② 清洗统计 | `python spark_job/clean_statistics.py` | `spark_job/output/result_statistics.csv` |
| ③ Web 可视化 | `python manage.py runserver` | 网站（见上） |

- 阶段①：中国天气网公开接口；每请求随机间隔 1~1.5s，失败重试 3 次。
- 阶段②：需设 `JAVA_HOME`（PySpark 自带 Spark 内核，本地模式无需装 Hadoop / Spark 服务端）。

## 目录结构

```
weather-bigdata-django/
├── crawler/                  # ① 爬虫
│   ├── spider_weather.py     #   请求 + 解析（实时 JSONP / 7 天 HTML）
│   ├── data_clean.py         #   整理成 CSV 行
│   ├── city_list.py          #   32 个城市编码 + 经纬度
│   ├── run.py                #   阶段① 入口
│   └── output/raw_weather.csv
├── spark_job/                # ② PySpark 清洗统计
│   ├── clean_statistics.py
│   └── output/result_statistics.csv
├── myweb/                    # Django 项目配置（settings / urls / wsgi）
├── app_weather/              # ③ 业务 app
│   ├── models.py             #   City / WeatherRecord
│   ├── ingest.py             #   入库（幂等）
│   ├── services.py           #   取数口径 + 规则式提示
│   ├── views.py / urls.py    #   页面 + JSON API
│   ├── scheduler.py          #   定时 / 启动补采
│   ├── management/commands/  #   seed / collect_daily
│   └── templates/            #   base + 4 个页面 + 登录/注册
├── static/                   # ECharts / china.json / style.css（全本地化，断网可用）
├── design-system/            # 页面设计规范（配色 / 组件 tokens）
├── 第一阶段_数据采集.md       # 三阶段详细文档
├── 第二阶段_数据清洗统计.md
├── 第三阶段_Web可视化.md
├── launch_demo.bat           # Windows 一键启动（含启动补采）
├── collect_daily.bat         # Windows 计划任务用
├── requirements.txt
└── manage.py
```

## 常见问题

| 现象 | 原因与处理 |
|---|---|
| `ModuleNotFoundError: requests / django` | 没在 weather 环境：`conda activate weather` |
| 页面可访问但无数据 | 先 `python manage.py seed` 灌初始数据 |
| PySpark 卡住 / 报 Java 错误 | 设 `JAVA_HOME` 指向 JDK 8 或 11（实测 jre-1.8 可用） |
| 启动后未触发自动采集 | 环境变量 `DJANGO_ENABLE_SCHEDULER` 未设；`launch_demo.bat` 已内置 |
| `collect_daily.bat` 找不到 python | 打开文件改顶部 `set "PY=..."` 为本机 python 路径 |
| 采集耗时较长 / 个别城市失败 | 32 城 × 1~1.5s 间隔属正常；失败自动重试 3 次，单城失败不影响整批 |
