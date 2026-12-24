import json

from django_admin_mcp.handlers.base import get_admin_queryset, get_model_admin, is_field_visible

MASK = "[hidden]"


def mask_record_text(operation, model_name, payload, request):
    """autocomplete and history send str(object), and a __str__ may print a field hidden from MCP."""
    if operation == "autocomplete" and "results" in payload:
        texts = visible_texts(model_name, [row["id"] for row in payload["results"]], request)
        for row in payload["results"]:
            row["text"] = texts.get(str(row["id"]), MASK)
    elif operation == "history" and "history" in payload:
        text = visible_texts(model_name, [payload["object_id"]], request).get(str(payload["object_id"]), MASK)
        payload["current_repr"] = text
        for entry in payload["history"]:
            entry["object_repr"] = text
            entry["change_message"] = without_object_names(entry["change_message"])
    return payload


def visible_texts(model_name, ids, request):
    model, model_admin = get_model_admin(model_name)
    hidden = [
        field.attname
        for field in model._meta.concrete_fields
        if not field.primary_key and not field.is_relation and not is_field_visible(model_admin, field.name)
    ]
    records = get_admin_queryset(model, model_admin, request).filter(pk__in=ids)
    return {str(record.pk): _visible_text(record, hidden) for record in records}


def _visible_text(record, hidden):
    for name in hidden:
        setattr(record, name, MASK)
    try:
        return str(record)
    except Exception:  # a __str__ may format a masked number or date
        return f"{record._meta.verbose_name} {record.pk}"


def without_object_names(change_message):
    """The admin logs inline changes with str() of the inline object."""
    try:
        changes = json.loads(change_message)
    except ValueError:
        return change_message
    if not isinstance(changes, list):
        return change_message
    for change in changes:
        for details in change.values() if isinstance(change, dict) else ():
            if isinstance(details, dict):
                details.pop("object", None)
    return json.dumps(changes, ensure_ascii=False)
