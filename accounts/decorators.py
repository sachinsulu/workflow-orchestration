from functools import wraps

from django.contrib.auth.decorators import user_passes_test
from django.core.exceptions import PermissionDenied

from .permissions import can_manage_tasks


def manager_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not can_manage_tasks(request):
            raise PermissionDenied("Manager access is required.")
        return view(request, *args, **kwargs)

    return wrapped


def group_required(group_names):
    def in_groups(u):
        if u.is_authenticated:
            if u.is_superuser or u.groups.filter(name__in=group_names).exists():
                return True
        return False
    return user_passes_test(in_groups)
