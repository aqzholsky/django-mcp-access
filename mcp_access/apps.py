from django.apps import AppConfig, apps
from django.core.exceptions import ImproperlyConfigured


class MCPAccessConfig(AppConfig):
    name = "mcp_access"

    def ready(self):
        names = [config.name for config in apps.get_app_configs()]
        # The admin registry is filled by django.contrib.admin's ready(); ours must run after it.
        if names.index("django.contrib.admin") > names.index(self.name):
            raise ImproperlyConfigured("Put mcp_access after django.contrib.admin in INSTALLED_APPS")
        from mcp_access.registry import expose_configured_models  # noqa: PLC0415

        expose_configured_models()
