from django.apps import apps
from django.conf import settings
from django.contrib import admin
from django.contrib.admin.utils import flatten, flatten_fieldsets
from django.core.exceptions import ImproperlyConfigured
from django.utils.module_loading import import_string
from django_admin_mcp import MCPAdminMixin

from mcp_access.search import with_visible_search

FIELD_LAYOUT_HOOKS = ("get_fields", "get_fieldsets", "get_exclude")


def expose_configured_models(site=admin.site):
    hidden_classes = tuple(import_string(path) for path in getattr(settings, "MCP_ACCESS_HIDDEN_FIELD_CLASSES", []))
    exposed = set()
    for label, options in getattr(settings, "MCP_ACCESS_MODELS", {}).items():
        model = apps.get_model(label)
        model_admin = site._registry.get(model)
        if model_admin is None:
            raise ImproperlyConfigured(f"MCP_ACCESS_MODELS: {label} has no admin on {site.name}")
        options = options or {}
        fields = options.get("fields") or admin_form_fields(model_admin, label)
        exclude = set(getattr(model_admin, "mcp_exclude_fields", None) or ())
        exclude |= set(options.get("exclude", ()))
        exclude |= {field.name for field in model._meta.get_fields() if isinstance(field, hidden_classes)}
        _check_known_fields(model, label, [*fields, *options.get("exclude", ())])
        model_admin.mcp_expose = True
        model_admin.mcp_fields = [name for name in fields if name not in exclude]
        model_admin.mcp_exclude_fields = sorted(exclude)
        exposed.add(model)

    for model, model_admin in site._registry.items():
        # django-constance registers a stand-in class without a primary key: there are no rows to serve.
        if not hasattr(model._meta, "pk"):
            continue
        if model not in exposed and not getattr(model_admin, "mcp_expose", False):
            # Relations reach admins that are not exposed; without this they would serve
            # every column, secrets included, to anyone with view permission.
            model_admin.mcp_expose = False
            model_admin.mcp_fields = [model._meta.pk.name]

    # MCP serves the default admin site only; the registry is one per process.
    if site is admin.site:
        register_exposed_admins(site)


def register_exposed_admins(site):
    by_name = {}
    for model, model_admin in site._registry.items():
        if getattr(model_admin, "mcp_expose", False):
            by_name.setdefault(model._meta.model_name, []).append((model, model_admin))

    # django-admin-mcp keeps one model per model_name and drops the rest. Every colliding model gets
    # the app prefix, the first one included, so a tool name never depends on the import order.
    registry = MCPAdminMixin._registered_models
    registry.clear()
    for name, entries in by_name.items():
        for model, model_admin in entries:
            key = name if len(entries) == 1 else f"{model._meta.app_label}_{name}"
            registry[key] = {"model": model, "admin": with_visible_search(model_admin)}


def admin_form_fields(model_admin, label):
    for hook in FIELD_LAYOUT_HOOKS:
        owner = next(klass for klass in type(model_admin).__mro__ if hook in vars(klass))
        if not owner.__module__.startswith("django."):
            raise ImproperlyConfigured(
                f"MCP_ACCESS_MODELS: {label} admin overrides {hook}(); give its visible fields as 'fields'"
            )
    model = model_admin.model
    if model_admin.fieldsets:
        shown = flatten_fieldsets(model_admin.fieldsets)
    elif model_admin.fields:
        shown = flatten(model_admin.fields)
    else:
        excluded = set(model_admin.exclude or ())
        shown = [
            field.name
            for field in [*model._meta.concrete_fields, *model._meta.many_to_many]
            if field.editable and not field.auto_created and field.name not in excluded
        ]
        shown += list(model_admin.readonly_fields)
    shown = {model._meta.pk.name, *shown, *(name for name in model_admin.list_display if isinstance(name, str))}
    return [field.name for field in model._meta.get_fields() if field.name in shown and _is_data_field(field)]


def _is_data_field(field):
    return field.concrete or (field.many_to_many and not field.auto_created)


def _check_known_fields(model, label, names):
    known = {field.name for field in model._meta.get_fields()}
    unknown = sorted(set(names) - known)
    if unknown:
        raise ImproperlyConfigured(f"MCP_ACCESS_MODELS: {label} has no fields {unknown}")
