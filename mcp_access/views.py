import json
import re
from pathlib import Path

from asgiref.sync import sync_to_async
from django.contrib import admin
from django.db import transaction
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from django.urls import NoReverseMatch, reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST
from django_admin_mcp.handlers.base import (
    attach_messages_storage,
    check_module_permission,
    check_permission,
    get_exposed_models,
    get_model_admin,
)
from django_admin_mcp.models import MCPToken
from django_admin_mcp.tools import call_tool, get_find_models_tool, get_model_tools
from django_admin_mcp.views import authenticate_token

from mcp_access.text import mask_record_text

# An allowlist: an operation added by a new django-admin-mcp stays closed until it is listed here.
READ_OPERATIONS = {"find", "list", "get", "describe", "related", "history", "autocomplete"}
SEARCH_ARGUMENTS = {"list": "search", "autocomplete": "term"}
# A record may have its own "error" field, so the key alone does not mean a failed call.
ERROR_PAYLOAD_KEYS = {"error", "code", "invalid_fields", "readonly_fields"}
TOKEN_NAME = "personal-mcp"


def is_read_tool(name):
    return isinstance(name, str) and name.split("_", 1)[0] in READ_OPERATIONS


def result(request_id, data):
    return JsonResponse({"jsonrpc": "2.0", "id": request_id, "result": data})


def error(request_id, code, message):
    return JsonResponse({"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}})


def visible_tools(request):
    yield get_find_models_tool()
    for key, model_admin in get_exposed_models():
        if not (check_module_permission(request, model_admin) and check_permission(request, model_admin, "view")):
            continue
        tools = get_model_tools(model_admin.model, model_admin)
        model_name = model_admin.model._meta.model_name
        if key == model_name:
            yield from tools
            continue
        # Descriptions name sibling tools ("Use describe_contact ...") and also fields such as main_contact.
        operations = "|".join(tool.name.removesuffix(f"_{model_name}") for tool in tools)
        tool_name = re.compile(rf"\b({operations})_{model_name}\b")
        for tool in tools:
            yield tool.model_copy(
                update={
                    "name": tool_name.sub(rf"\1_{key}", tool.name),
                    "description": tool_name.sub(rf"\1_{key}", tool.description or ""),
                }
            )


def list_read_tools(request):
    return [
        {
            "name": tool.name,
            "description": tool.description,
            "inputSchema": tool.inputSchema,
            "annotations": {"readOnlyHint": True},
        }
        for tool in visible_tools(request)
        if is_read_tool(tool.name)
    ]


def search_refusal(name, arguments, request):
    """Without a visible search field Django ignores the term and returns every row, which reads as a match."""
    operation, _, model_name = name.partition("_")
    argument = SEARCH_ARGUMENTS.get(operation)
    if argument is None or not arguments.get(argument):
        return None
    _model, model_admin = get_model_admin(model_name)
    if model_admin is None or not check_permission(request, model_admin, "view"):
        return None
    if operation == "autocomplete" and not model_admin.search_fields:
        return None  # the library then searches the visible text fields
    if model_admin.get_search_fields(request):
        return None
    return {"error": f"{model_name} has no searchable fields you can see, use filters"}


def is_error_payload(payload):
    return "error" in payload and payload.keys() <= ERROR_PAYLOAD_KEYS


@csrf_exempt
@require_POST
@transaction.non_atomic_requests
async def mcp_readonly(request):
    token = await authenticate_token(request)
    if token is None or not token.user.is_active or not token.user.is_staff:
        response = JsonResponse({"error": "Invalid token"}, status=401)
        response["WWW-Authenticate"] = "Bearer"
        return response

    try:
        body = json.loads(request.body)
    except ValueError:
        return error(None, -32700, "Parse error")
    if not isinstance(body, dict) or not isinstance(body.get("method"), str):
        return error(None, -32600, "Invalid request")
    if "id" not in body:  # a notification gets no reply
        return HttpResponse(status=202)

    request_id, method = body["id"], body["method"]
    params = body.get("params") or {}
    if not isinstance(params, dict):
        return error(request_id, -32602, "Invalid params")

    # The real user, not the library's TokenUser: get_queryset() must see the same user as in the admin.
    admin_request = HttpRequest()
    admin_request.method = "GET"
    admin_request.user = token.user
    attach_messages_storage(admin_request)

    if method == "initialize":
        return result(
            request_id,
            {
                "protocolVersion": "2025-11-25",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "django-admin-readonly", "version": "1.0.0"},
            },
        )
    if method == "ping":
        return result(request_id, {})
    if method == "tools/list":
        return result(request_id, {"tools": await sync_to_async(list_read_tools)(admin_request)})
    if method == "tools/call":
        name, arguments = params.get("name"), params.get("arguments") or {}
        if not is_read_tool(name) or not isinstance(arguments, dict):
            return error(request_id, -32602, "Unknown or read-only restricted tool")
        payload = await sync_to_async(search_refusal)(name, arguments, admin_request)
        if payload is None:
            payload = json.loads((await call_tool(name, arguments, admin_request))[0].text)
            operation, _, model_name = name.partition("_")
            payload = await sync_to_async(mask_record_text)(operation, model_name, payload, admin_request)
        return result(
            request_id,
            {
                "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
                "isError": is_error_payload(payload),
            },
        )
    return error(request_id, -32601, "Method not found")


@never_cache
@require_http_methods(["GET", "POST"])
def my_token(request):
    plaintext = None
    tokens = MCPToken.objects.filter(user=request.user, name=TOKEN_NAME)
    if request.method == "POST":
        with transaction.atomic():
            tokens.delete()
            if request.POST.get("action") == "issue":
                token = MCPToken.objects.create(user=request.user, name=TOKEN_NAME)
                plaintext = token.get_plaintext_token()
    return render(
        request,
        "mcp_access/my_token.html",
        {
            **admin.site.each_context(request),
            "title": "Мой MCP-токен",
            "plaintext": plaintext,
            "token": tokens.first(),
            "mcp_url": request.build_absolute_uri("/mcp/"),
            "desktop_config": desktop_config(request, plaintext) if plaintext else None,
            "bridge_url": bridge_script_url(),
        },
    )


def bridge_script_url():
    try:
        return reverse("mcp_bridge_script")
    except NoReverseMatch:
        return None


def desktop_config(request, plaintext):
    server = {
        "command": "python3",
        "args": ["/ABSOLUTE/PATH/TO/mcp_bridge.py"],
        "env": {"MCP_ACCESS_URL": request.build_absolute_uri("/mcp/"), "MCP_ACCESS_TOKEN": plaintext},
    }
    return json.dumps({"mcpServers": {"django-admin": server}}, indent=2, ensure_ascii=False)


def bridge_script(request):
    source = (Path(__file__).with_name("bridge.py")).read_text(encoding="utf-8")
    response = HttpResponse(source, content_type="text/x-python; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="mcp_bridge.py"'
    return response
