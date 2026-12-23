from django.contrib.auth.models import AbstractUser
from django.db import models

class CustomUser(AbstractUser):
    REQUIRED_FIELDS = ['email', 'employee_id', 'name']

    employee_id = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100)
    department = models.CharField(max_length=100, blank=True, null=True)  # new
    phone_number = models.CharField(max_length=20, blank=True, null=True)  # new
    is_first_login = models.BooleanField(default=True)

    @property
    def display_name(self):
        return self.name.strip() or self.get_full_name() or self.username

    def __str__(self):
        return f"{self.username}"


class SignupRequest(models.Model):
    name = models.CharField(max_length=100)
    employee_id = models.CharField(max_length=20, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.employee_id})"
