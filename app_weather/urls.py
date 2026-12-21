# -*- coding: utf-8 -*-
"""app_weather 路由：页面 + JSON API。"""
from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    # 页面（Wave 3）
    path("", views.home, name="home"),
    path("city/<str:code>/", views.city_page, name="city"),
    path("rankings/", views.rankings_page, name="rankings"),
    path("table/", views.table_page, name="table"),
    # 登录/注册/登出
    path("login/", auth_views.LoginView.as_view(template_name="app_weather/login.html"),
         name="login"),
    path("register/", views.register, name="register"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    # JSON API
    path("api/map", views.api_map, name="api-map"),
    path("api/city/<str:code>", views.api_city_series, name="api-city"),
    path("api/rankings", views.api_rankings, name="api-rankings"),
    path("api/table", views.api_table, name="api-table"),
    path("api/cities", views.api_cities, name="api-cities"),
]
