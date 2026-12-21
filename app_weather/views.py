# -*- coding: utf-8 -*-
"""视图：页面（Wave 3，模板渲染）+ JSON API + 首页/登录。

页面：/（全国地图）、/city/<code>/（城市详情）、/rankings/（排行）、/table/（明细表）
数据经 services 统一取数；图表页用 JS fetch /api/* 渲染（ECharts 本地化）。
"""
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET

from . import services


def register(request):
    """注册：POST 有效表单 → 建用户并自动登录跳首页。"""
    if request.method == "POST":
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect("/")
    else:
        form = UserCreationForm()
    return render(request, "app_weather/register.html", {"form": form})


def _err(msg, status=404):
    return JsonResponse({"error": msg}, status=status)


# ============ 页面 ============

@login_required
def home(request):
    """首页：全国地图 + 概览统计卡。"""
    pts = services.map_points()
    with_temp = [p for p in pts if p["temp_now"] is not None]
    with_aqi = [p for p in pts if p["aqi"] is not None]
    ctx = {"city_count": len(pts)}
    if with_temp:
        ctx["hottest"] = max(with_temp, key=lambda p: p["temp_now"])
        ctx["coolest"] = min(with_temp, key=lambda p: p["temp_now"])
    if with_aqi:
        ctx["cleanest"] = min(with_aqi, key=lambda p: p["aqi"])
    return render(request, "app_weather/index.html", ctx)


@login_required
def city_page(request, code):
    """城市详情：7 天序列图表 + 城市切换（数据由 /api/city/<code> 提供）。"""
    ctx = {"code": code, "cities": services.city_options()}
    return render(request, "app_weather/city.html", ctx)


@login_required
def rankings_page(request):
    """全国排行：均温 / AQI 柱状（数据 /api/rankings）。"""
    return render(request, "app_weather/rankings.html")


@login_required
def table_page(request):
    """数据表格：服务端分页 + 城市名筛选。"""
    name = (request.GET.get("name") or "").strip() or None
    rows = services.table_rows(city_name=name)
    paginator = Paginator(rows, 15)
    page = paginator.get_page(request.GET.get("page"))
    ctx = {"name": name or "", "page": page, "count": len(rows)}
    return render(request, "app_weather/table.html", ctx)


# ============ JSON API ============

@login_required
@require_GET
def api_map(request):
    return JsonResponse({"count": len(services.map_points()),
                         "points": services.map_points()})


@login_required
@require_GET
def api_city_series(request, code):
    data = services.city_series(code)
    if data is None:
        return _err(f"未找到城市 {code} 或其数据")
    return JsonResponse(data)


@login_required
@require_GET
def api_rankings(request):
    return JsonResponse(services.rankings())


@login_required
@require_GET
def api_table(request):
    name = (request.GET.get("name") or "").strip() or None
    rows = services.table_rows(city_name=name)
    return JsonResponse({"count": len(rows), "rows": rows})


@login_required
@require_GET
def api_cities(request):
    return JsonResponse({"count": len(services.city_options()),
                         "cities": services.city_options()})
