from django.contrib import admin

from .models import Contact


@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = ["id", "name", "active"]

    def get_queryset(self, request):
        return super().get_queryset(request).filter(active=True)
