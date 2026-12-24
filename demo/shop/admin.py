from django.contrib import admin

from mcp_access.admin import MCPReadableAdmin

from .models import Contact, Coupon, Order, Payment, Ticket, Vault


@admin.action(description="Wipe titles")
def wipe(modeladmin, request, queryset):
    queryset.update(title="WIPED")


@admin.register(Order)
class OrderAdmin(MCPReadableAdmin):
    mcp_exclude_fields = ["secret"]
    actions = [wipe]

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if request.user.is_superuser:
            return queryset
        return queryset.filter(owner=request.user)


@admin.register(Payment)
class PaymentAdmin(MCPReadableAdmin):
    pass


@admin.register(Ticket)
class TicketAdmin(MCPReadableAdmin):
    mcp_exclude_fields = ["code"]
    search_fields = ["code"]


@admin.register(Vault)
class VaultAdmin(admin.ModelAdmin):
    pass


@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    fieldsets = [(None, {"fields": ["name", "phone", "api_key", "vault", "owner"]})]
    list_display = ["id", "name"]
    search_fields = ["^name", "phone", "note", "vault__pin", "owner__username", "owner__password"]

    def get_search_results(self, request, queryset, search_term):
        if queryset.filter(api_key=search_term).exists():
            return queryset.filter(api_key=search_term), False
        return super().get_search_results(request, queryset, search_term)


@admin.register(Coupon)
class CouponAdmin(MCPReadableAdmin):
    mcp_exclude_fields = ["percent"]
