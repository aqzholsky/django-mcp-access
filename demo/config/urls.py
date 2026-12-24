from django.contrib import admin
from django.urls import path

from mcp_access.views import bridge_script, mcp_readonly, my_token

urlpatterns = [
    path("admin/mcp-token/", admin.site.admin_view(my_token), name="my_mcp_token"),
    path("admin/mcp-token/mcp_bridge.py", admin.site.admin_view(bridge_script), name="mcp_bridge_script"),
    path("admin/", admin.site.urls),
    path("mcp/", mcp_readonly),
]
