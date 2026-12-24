import copy

from django.contrib import admin
from django.core.exceptions import FieldDoesNotExist
from django.db.models.constants import LOOKUP_SEP
from django_admin_mcp.handlers.base import check_related_view_permission, is_field_visible, resolve_related_admin

SEARCH_PREFIXES = "^=@"


class VisibleSearchMixin:
    def get_search_fields(self, request):
        return [path for path in super().get_search_fields(request) if is_search_path_visible(self, path, request)]

    def get_search_results(self, request, queryset, search_term):
        # Skips the admin's own override: it may match hidden columns that get_search_fields() never names.
        return admin.ModelAdmin.get_search_results(self, request, queryset, search_term)


def with_visible_search(model_admin):
    """A copy, because the original instance also serves the admin site, where search stays as it was."""
    model_admin_copy = copy.copy(model_admin)
    admin_class = type(model_admin)
    model_admin_copy.__class__ = type(admin_class.__name__, (VisibleSearchMixin, admin_class), {})
    model_admin_copy.search_fields = [
        path for path in model_admin.search_fields if is_search_path_visible(model_admin, path)
    ]
    return model_admin_copy


def is_search_path_visible(model_admin, path, request=None):
    """Every step must be a field MCP serves; with a request, its user must also see the related models."""
    model = model_admin.model
    parts = path.lstrip(SEARCH_PREFIXES).split(LOOKUP_SEP)
    for position, part in enumerate(parts):
        try:
            field = model._meta.pk if part == "pk" else model._meta.get_field(part)
        except FieldDoesNotExist:
            # A lookup such as __iexact may only follow a field that has already been checked.
            return position > 0
        if not field.is_relation:
            return is_field_visible(model_admin, field.name)
        if field.related_model is None:
            return False
        related_admin = resolve_related_admin(field.related_model)
        if field.auto_created and not field.concrete:
            # MCP never lists reverse relations as fields: the forward side decides.
            if related_admin is None or not is_field_visible(related_admin, field.remote_field.name):
                return False
        elif not is_field_visible(model_admin, field.name):
            return False
        if position + 1 == len(parts):
            return True
        if related_admin is None:
            return False
        if request is not None and not check_related_view_permission(request, related_admin):
            return False
        model, model_admin = field.related_model, related_admin
    return True
