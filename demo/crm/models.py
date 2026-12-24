from django.db import models


class Contact(models.Model):
    name = models.CharField(max_length=50)
    active = models.BooleanField(default=True)
