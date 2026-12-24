from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django_admin_mcp import MCPAdminMixin
from django_admin_mcp.admin import MCPTokenAdmin


class MCPReadableAdmin(MCPAdminMixin, admin.ModelAdmin):
    mcp_expose = True


# Relations such as order -> owner would serve the password hash even when users are not exposed.
# A user admin that does not inherit UserAdmin has to hide the field itself.
UserAdmin.mcp_exclude_fields = ["password"]

MCPTokenAdmin.mcp_expose = False
