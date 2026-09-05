from django.apps import AppConfig


class AppWeatherConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "app_weather"

    def ready(self):
        """runserver 常驻且开启开关时，挂载每日定时采集（默认关闭）。"""
        from django.conf import settings
        if getattr(settings, "SCHEDULER_ENABLED", False):
            from .scheduler import ensure_scheduler_started
            ensure_scheduler_started(
                hour=getattr(settings, "SCHEDULER_HOUR", 6),
                minute=getattr(settings, "SCHEDULER_MINUTE", 30),
            )
