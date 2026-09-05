# 第三阶段：Web 可视化（Django）

> 本文档记录第三阶段的目的、结构、进度与运行方法，随开发分波持续更新。
> 当前进度：**Wave 1~3（数据层/API/图表页面）已通过用户验收；Wave 4（定时采集自动化）完成，待用户验收**。

## 1. 本阶段目的

前两阶段已产出全国 31 城天气的 CSV 与统计结果。本阶段把数据变成**可访问、可交互的网站**：Django 提供 Web 服务与 JSON API，ECharts 渲染地图与图表，SQLite 存储用户与天气数据。

与计划文档相比按实际选型收敛（2026-09 与用户确认）：
- 数据形态：**每日定时采集入库，滚动累积历史**（为未来历史趋势/预测留地基）
- 用户系统：**仅登录 / 登出**（不注册、无个人中心，账号经 `createsuperuser`/admin 创建）
- 预测：暂不做（先把展示做扎实）
- 预警：**规则式提示**（不接大模型）

## 2. 架构

```mermaid
flowchart LR
    A[crawler 爬虫<br/>中国天气网] -- collect_daily 定时/手动 --> B[(SQLite<br/>WeatherRecord)]
    C[raw_weather.csv<br/>两阶段产物] -- seed 一次性灌入 --> B
    B --> D[Django myweb]
    D --> E[JSON API]
    E --> F[ECharts 页面]
    D --> G[规则式天气提示]
    F & G --> H[浏览器用户]
```

**历史累积语义**：`WeatherRecord` 以 (城市, 目标日期, 采集批次) 为唯一键。每天执行一次 `collect_daily` = 新增一个批次（31 城 × 未来 7 天），与旧批次并存；**页面展示一律取「每座城市各自的最新采集批次」**——即使某城某天采集失败，其余城市仍显示各自最新数据（不要求全城同批，对采集抖动鲁棒）。

## 3. 目录结构与文件说明（Wave 1）

| 路径 | 作用 |
|------|------|
| `manage.py` | Django 入口（startproject myweb . 生成） |
| `myweb/` | Django 项目配置：`settings.py`（SQLite/中文/时区/登录 URL/静态目录）、`urls.py`、`asgi.py`/`wsgi.py` |
| `app_weather/` | 业务 app（应用目录） |
| `app_weather/models.py` | **City**（31 城静态字典）与 **WeatherRecord**（一次采集一条记录，历史累积核心模型） |
| `app_weather/ingest.py` | 数据入库纯逻辑：CSV 行 / 爬虫采集结果 → WeatherRecord；`save_records` 幂等去重；`upsert_cities` |
| `app_weather/management/commands/seed.py` | 命令：upsert 31 城 + 将 `crawler/output/raw_weather.csv` 作为初始批次灌入（幂等） |
| `app_weather/management/commands/collect_daily.py` | 命令：实时爬取全部城市 → 新批次入库（支持 `--limit`/`--sleep`，测试注入 fake spider） |
| `app_weather/admin.py` | Django admin 注册（城市/记录后台可管） |
| `app_weather/tests.py` | Wave 1 测试（模型约束/解析/seed 幂等/采集链路） |
| `app_weather/migrations/0001_initial.py` | 首版建表迁移 |
| `db.sqlite3` | SQLite 数据库（已 gitignore，不入库） |
| `design-system/weather-viz/MASTER.md` | 页面设计真源（米色风 tokens，Wave 3 使用） |

### Wave 2 新增（登录 + JSON API）

| 路径 | 作用 |
|------|------|
| `app_weather/services.py` | 数据查询服务（**展示取数统一口径**：每城各自最新采集批次）+ 规则式天气提示 |
| `app_weather/views.py` | 视图：Wave 2 JSON API（map/city/rankings/table/cities）+ 首页欢迎页（Wave 3 起为四个页面视图） |
| `app_weather/urls.py` | 路由：页面 `/` `/city/<code>/` `/rankings/` `/table/`；`/login/` `/logout/`；API `/api/map` `/api/city/<code>` `/api/rankings` `/api/table` `/api/cities` |
| `app_weather/templates/app_weather/login.html` | 登录页（米色风） |
| `app_weather/tests_api.py` | Wave 2 测试（登录流 + API 端到端） |

**API 一览（均需登录）**：`/api/map` 每城最新实况点；`/api/city/<城市编码>` 该城最新 7 天序列（含每日规则提示）；`/api/rankings` 均温/AQI 排行；`/api/table?name=北京` 城市明细（可选筛选）；`/api/cities` 城市清单（切换用）。

### Wave 3 新增（图表页面，米色风）

| 路径 | 作用 |
|------|------|
| `app_weather/templates/base.html` | 全站导航框架：logo（花体字标 + 楷体副标）、页面链接、用户与**POST 登出**、页脚 |
| `app_weather/templates/app_weather/index.html` | 首页：三张概览卡（最热/最凉/空气最优）+ **全国地图**（ECharts geo 散点，点击城市进详情） |
| `app_weather/templates/app_weather/city.html` | 城市详情：城市下拉切换 + 今日概览 + **7 天高低温折线** + 逐日卡片（含规则式提示） |
| `app_weather/templates/app_weather/rankings.html` | 全国排行：**均温 / AQI 两个条形图** |
| `app_weather/templates/app_weather/table.html` | 数据表格：服务端分页 + 城市名筛选 |
| `static/css/style.css` | 全局样式（design-system/weather-viz/MASTER.md tokens 落地） |
| `static/js/echarts.min.js` | ECharts 5 本地化（答辩离线可用） |
| `static/js/china.json` | 中国地图 GeoJSON 本地化 |
| `app_weather/tests_pages.py` | Wave 3 页面渲染测试（4 页 200/分页/筛选，5 项） |

### Wave 4 新增（定时采集自动化）

| 路径 | 作用 |
|------|------|
| `app_weather/scheduler.py` | apscheduler 每日采集调度：模块级单例 + `ensure_scheduler_started` 幂等；job 触发时才联网采集，异常不外抛 |
| `app_weather/apps.py` | `AppConfig.ready` 挂载：仅 `SCHEDULER_ENABLED` 开启时启动调度器 |
| `myweb/settings.py` | 开关 `SCHEDULER_ENABLED`（默认关）+ 触发时刻 `SCHEDULER_HOUR/MINUTE`（默认 06:30） |
| `collect_daily.bat` | Windows 任务计划用批处理（调 `manage.py collect_daily`，日志 `collect_daily.log`） |
| `app_weather/tests_scheduler.py` | Wave 4 测试（3 项：默认关锚定/幂等注册/停机重建） |

## 4. 运行与测试方法

所有命令在项目根目录、`weather` conda 环境下执行：

```bash
# 建表（已执行）
python manage.py migrate

# 灌初始数据：31 城 + 现有 CSV 217 条（幂等，可重复）
python manage.py seed

# 实时采集（新增一批历史；需联网，约 1~2 分钟）
python manage.py collect_daily
python manage.py collect_daily --limit 2   # 试跑只采 2 城

# 跑 Wave 1~3 测试（20 项）
python manage.py test app_weather

# 启动网站（Wave 2 起可用）
python manage.py runserver

# 创建登录账号
python manage.py createsuperuser
```

页面一览（登录后）：`/` 全国地图、`/city/101010100/` 城市详情、`/rankings/` 全国排行、`/table/` 数据表格。

> 演示账号（仅本地开发库）：`demo` / `demo12345`（可删，见 §6 Wave 3）。

### 每日自动采集（Wave 4，两种方式任选）

**方式 A · Windows 任务计划（推荐，不依赖服务器常驻）**：项目根 `collect_daily.bat` 已备好，建计划任务每天 06:30 调用：

```bat
schtasks /Create /TN "WeatherDailyCollect" /TR "cmd /c E:\天气数据可视化\weather-bigdata-django\collect_daily.bat" /SC DAILY /ST 06:30
```

**方式 B · apscheduler 内嵌 runserver（可选）**：服务器常驻时每日自动采，开环境变量即可：

```bat
set DJANGO_ENABLE_SCHEDULER=1
python manage.py runserver 0.0.0.0:8000 --noreload
```

默认关闭（防开发/测试静默联网），触发时刻 settings `SCHEDULER_HOUR/MINUTE`（默认 6:30），时区 Asia/Shanghai。

## 5. 设计决策（Wave 1）

1. **历史累积 vs 覆盖**：同一城市同一天会被不同采集日预报多次，全部保留（唯一键含批次时刻），可回溯预报变化、支撑未来偏差分析/预测训练。
2. **实时字段只进"今天"行**：湿度/气压/AQI 是采集瞬间快照，仅 `is_today=True` 记录有值，与 CSV 结构一致。
3. **时区**：`USE_TZ=True` + `TIME_ZONE=Asia/Shanghai`；入库时间均为 aware datetime（CSV 无时区字符串按本地解释）。
4. **批次不必全城统一**：展示层按每城最新批次取数（见 §2），容忍单城采集失败。
5. **种子数据的批次时刻用 CSV 自带 `collect_time`**：忠实还原历史那一次采集。
6. **查询口径落地**：`services.py` 统一实现「每城各自最新批次」（`latest_batch_time_by_city`），首页地图/序列/排行/明细全部走它。
7. **规则式提示为纯函数**：`weather_tips(record)` 按高温/昼夜温差/雨雪/空气质量四类规则产提示，数据驱动、无外部服务；提示随 7 天序列逐日返回（当日卡展示）。
8. **API 需登录**：`@login_required`（页面登录后同会话可直接 fetch）；未登录跳 `/login/?next=...`。
9. **排行方向**：平均气温高在前（热门城市居顶）；AQI **优在前**（空气质量好排前）。
10. **前端资源全部本地化**：echarts.min.js 与 china.json 下载进 `static/`（答辩/演示离线环境可用，不依赖 CDN）。
11. **图表页 JS fetch API + 服务端渲染分工**：页面骨架（导航/卡片/下拉/表格分页）Django 模板渲染；图表数据由页面 JS `fetch /api/*` 拉取（同会话 cookie 免鉴权处理）。表格页因需分页与 URL 语义走**服务端渲染**（Django Paginator）。
12. **地图交互**：`china.json` 注册为 `map` + geo 散点按实时温度配色（低温蓝灰→高温琥珀）；散点点击跳城市详情。
13. **登出必须 POST**：Django 5 安全默认仅接受 POST；全站导航登出用带 csrf 的小表单（非链接）。
14. **四个页面模板需独立 `{% load static %}`**（extends 须为第一个 tag，load 放其后）。
15. **定时采集两途径**：主推 Windows 计划任务调 `collect_daily`（服务无关、最稳）；apscheduler 内嵌为可选项（`SCHEDULER_ENABLED` 开关，默认关防测试/开发静默联网）。
16. **调度器单例幂等**：AppConfig.ready 在 reload/测试会多次调用 → `ensure_scheduler_started` 单例守卫 + `replace_existing=True`；job 触发时再 import 爬虫、异常记日志不外抛（定时任务不带崩进程）。
17. **时区**：调度器显式 `timezone="Asia/Shanghai"`（与 Django 设置一致）。

## 6. Wave 验证记录

### Wave 1
- `python manage.py test app_weather` → **6 tests OK**（约束/解析/seed 幂等/采集链路，fake spider 注入）
- `python manage.py seed` 真实数据 → 31 城、217 条入库；今天行 31 条 AQI/湿度全部有值、高温缺失 0
- 已通过用户验收（test/admin/collect_daily/seed 幂等四项）

### Wave 2
- `python manage.py test app_weather` → **13 tests OK**（Wave1 6 项 + 登录流 2 项 + API 端到端 5 项）
- API 端到端断言「每城取最新批次」（旧批 AQI=999 不被新批 160 覆盖）；规则提示在高温+温差 15℃+雨天+AQI160 记录上触发 4 条
- 真实数据出数探针：map 31 点（温度/AQI 全有值）、city_series 北京 7 天、rankings 31 城（均温首重庆 31.0）、table 31 行 + 城市筛选生效
- **验收修复（2026-09）**：退出登录原为 GET 链接，Django 5 登出仅接受 POST → 改为 POST 表单（csrftoken），新增 GET `/logout/` 返回 405 与渲染断言 2 项测试
- **Wave 2 已通过用户验收**（测试/登录/退出回登录页/四 API JSON 四项）

### Wave 3
- `python manage.py test app_weather` → **20 tests OK**（Wave1 6 + Wave2 9 + 页面渲染 5）
- 页面渲染断言：四页 200、导航/地图容器/城市下拉/排行标题/表格分页与筛选、登出仍为 POST 表单
- 真实 dev server 端到端（python session + demo 账号）：登录 302 → 四页面 200；五个 API 200（map 31/city 7/rankings 31/table 31/cities 31）；静态 style.css/echarts.min.js/china.json 200 可达；未登录访问 API 正确 302 → `/login/?next=`
- 浏览器目视自检受限：本机未装 Playwright chromium，ECharts 图表**最终渲染未在真实浏览器验证**，交由用户验收目视
- 本地开发库新增演示账号 `demo`（密码 `demo12345`），验收用；不需要可删
- **验收修复（2026-09）**：① 城市详情页 fetch 手拼 URL 带尾斜杠 → 404 → 改 Django `{% url %}` 生成无斜杠 API 地址 + 错误提示带 HTTP 状态（**根因：路由 `/api/city/<code>` 无尾斜杠，多加 `/` 致 404**）；② 全国地图散点手写色阶改为 ECharts `visualMap` 连续色阶，地图底部自带温度渐变图注条；③ 用户刷新无效系旧 runserver 进程模板状态陈旧，重启 server 生效
- **地图改省域温度填色（2026-09 验收反馈）**：从「散点标色」升级为「**省份面按温度着色**」——改单 `series map` choropleth（visualMap 驱动省面色阶，31 城按 `province` 聚合温度、每省代表城市、点击省跳 7 天详情）；`/api/map` 点增加 `province` 字段；无数据区域显示浅米色。页面描述/图注同步更新。
- **Playwright 真实浏览器复验**（chromium + 临时脚本）：四页面 0 console error / 0 pageerror / 0 请求失败——index（choropleth 地图 canvas + visualMap 图注）、city（7 天折线 + 7 逐日卡片 + 今日卡可见）、rankings（TOP10 双图）、table（15 行分页）全部渲染正常
- **Wave 3 已通过用户验收**（修复与图注浏览器确认）

### Wave 4
- `python manage.py test app_weather` → **23 tests OK**（新增调度器 3 项）
- 调度器断言：默认 `SCHEDULER_ENABLED=False`（开发/测试不自动联网）；开启后单实例单 job、CronTrigger 每日 06:30、`next_run_time` 校验、幂等重复调用不重复注册、停机后可重建
- 真实联网触发未在本机跑（避免整批采集与依赖 6:30 定时）：job 调用的 `collect_all` 采集链路已在 Wave 1 用 fake spider 测试 + Wave 1 用户验收真实执行过
- **Wave 4 待用户验收**
