"""Shared application roles. Django staff permissions are separate."""

from .models import CustomUser

APPROVAL_ROLES = (("Member", "Member"), ("Manager", "Manager"))


def can_manage_tasks(user):
    return user.is_authenticated and (user.is_superuser or user.groups.filter(name="Manager").exists())


def assignment_candidates():
    return CustomUser.objects.filter(is_active=True, is_superuser=False).exclude(groups__name="Admin")
