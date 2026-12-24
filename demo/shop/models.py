from django.conf import settings
from django.db import models

from .fields import SecretField


class Order(models.Model):
    title = models.CharField(max_length=50)
    secret = models.CharField(max_length=50, default="TOPSECRET")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)


class Payment(models.Model):
    amount = models.IntegerField()
    error = models.CharField(max_length=50, blank=True)


class Vault(models.Model):
    pin = models.CharField(max_length=10, default="0000")


class Contact(models.Model):
    name = models.CharField(max_length=50)
    phone = models.CharField(max_length=20, default="+100")
    note = models.CharField(max_length=50, default="HIDDEN-IN-ADMIN")
    api_key = SecretField(max_length=50, default="SECRET-KEY")
    vault = models.ForeignKey(Vault, null=True, on_delete=models.SET_NULL)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)


class Ticket(models.Model):
    title = models.CharField(max_length=50)
    code = models.CharField(max_length=50)

    def __str__(self):
        return f"{self.title} ({self.code})"


class Coupon(models.Model):
    percent = models.DecimalField(max_digits=5, decimal_places=2)

    def __str__(self):
        return f"{self.percent:.1f}%"
