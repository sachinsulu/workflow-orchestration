"""Shared application roles. Django staff permissions are separate."""

from django.contrib.auth.hashers import UNUSABLE_PASSWORD_PREFIX
from django.db.models import Q

from .models import CustomUser

APPROVAL_ROLES = (("Member", "Member"), ("Manager", "Manager"))


def task_access(request):
    """Share one request-local decision across views, querysets and templates."""
    if not hasattr(request, "_task_access"):
        user = request.user
        roles = ()
        if user.is_authenticated and not user.is_superuser:
            roles = tuple(user.groups.values_list("name", flat=True))
        request._task_access = {
            "role_names": roles,
            "can_manage_tasks": user.is_authenticated and (user.is_superuser or "Manager" in roles),
        }
    return request._task_access


def can_manage_tasks(request):
    return task_access(request)["can_manage_tasks"]


def assignment_ready():
    # Seeded, non-login demo identities simulate employees without changing login flags.
    return Q(is_first_login=False) | Q(is_demo=True, password__startswith=UNUSABLE_PASSWORD_PREFIX)


def assignment_candidates(*, demo=False):
    return CustomUser.objects.filter(assignment_ready(), is_active=True, is_superuser=False, is_demo=demo).exclude(
        groups__name="Admin",
    )
