from django.contrib.auth.models import AbstractUser
from django.db import models, transaction

class CustomUser(AbstractUser):
    REQUIRED_FIELDS = ['email', 'employee_id', 'name']

    employee_id = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100)
    department = models.CharField(max_length=100, blank=True, null=True)  # new
    phone_number = models.CharField(max_length=20, blank=True, null=True)  # new
    is_demo = models.BooleanField(default=False, editable=False)
    is_first_login = models.BooleanField(default=True)

    def save(self, *args, **kwargs):
        # Include the deactivation signal's task updates in the same transaction.
        if self.pk and not self.is_active:
            with transaction.atomic():
                return super().save(*args, **kwargs)
        return super().save(*args, **kwargs)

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
