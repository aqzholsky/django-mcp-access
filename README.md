# django-mcp-access

Read-only MCP over Django admin, built on the unmodified
[django-admin-mcp](https://github.com/7tg/django-admin-mcp) from PyPI.

- A staff member connects an MCP client with a personal token and sees what they can view in the admin:
  the same permissions, `get_queryset()` and models.
- Only `find`, `list`, `get`, `describe`, `related`, `history` and `autocomplete` are served.
  Everything else is rejected, for superusers too.
- Models and fields are chosen in settings, without touching the admin classes.

## Install

```python
INSTALLED_APPS = [
    "django.contrib.admin",
    # ...
    "django_admin_mcp",
    "mcp_access",  # after django.contrib.admin
]

MCP_ACCESS_MODELS = {
    "shop.Order": {},  # the fields of the admin form and list_display
    "shop.Contact": {"exclude": ["phone"]},  # the same without some
    "shop.Invoice": {"fields": ["id", "total"]},  # required when the admin overrides get_fields() and the like
}
MCP_ACCESS_HIDDEN_FIELD_CLASSES = ["shop.fields.EncryptedField"]  # hidden in every model
```

```python
from mcp_access.views import bridge_script, mcp_readonly, my_token

urlpatterns = [
    path("admin/mcp-token/", admin.site.admin_view(my_token), name="my_mcp_token"),
    path("admin/mcp-token/mcp_bridge.py", admin.site.admin_view(bridge_script), name="mcp_bridge_script"),
    path("admin/", admin.site.urls),
    path("mcp/", mcp_readonly),
]
```

Run `migrate`, then issue a token at `/admin/mcp-token/`. The page shows ready configs for Claude Code and
Claude Desktop. Do not include `django_admin_mcp.urls`: that endpoint can write.

Claude Desktop calls remote connectors from Anthropic's cloud, so a server behind a VPN needs `mcp_bridge.py`,
a local stdio bridge the token page offers for download.

## What is hidden

- An unknown field, a model without an admin or an admin with a dynamic form stops the start-up
  instead of exposing something by accident.
- `{}` exposes the whole admin form. A field added to the form later becomes visible in MCP, so keep a test
  in the project that checks the exposed names.
- A model that is not listed serves only its primary key through relations.
- `filters`, `order_by` and search work on visible fields only. Custom `get_search_results()` overrides are not
  used by MCP. Search in the admin site itself does not change.
- `autocomplete` and `history` show `str(object)` with the hidden fields of that object masked. A `__str__` that
  prints a hidden field of a *related* object is not covered: hide such models or change the `__str__`.

Models that share a name in several apps are served as `<app_label>_<model>`, for example `list_shop_contact`
and `list_crm_contact`.

## Development

```bash
uv venv && uv pip install -e ".[dev]"
env -u DJANGO_SETTINGS_MODULE .venv/bin/python demo/manage.py test tests
```

`django-admin-mcp` is pinned exactly because the package uses its internals. Run the tests before raising the pin.
