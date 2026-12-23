from accounts.permissions import can_manage_tasks
from .models import Task


def visible_tasks(request):
    user = request.user
    tasks = Task.objects.select_related("assigned_to")
    if not user.is_authenticated:
        return tasks.none()
    tasks = tasks.filter(is_demo=user.is_demo)
    return tasks if can_manage_tasks(request) else tasks.filter(assigned_to=user)
