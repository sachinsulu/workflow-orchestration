"""Keep the selected workspace in the URL so tabs and pending forms stay independent."""
from django.core.exceptions import PermissionDenied
from django.urls import reverse


def can_switch(user):
    return user.is_authenticated and user.is_superuser and not user.is_demo


def in_demo_route(request):
    return getattr(getattr(request, "resolver_match", None), "namespace", None) == "demo"


def workspace_is_demo(request):
    if in_demo_route(request):
        if not can_switch(request.user):
            raise PermissionDenied("Switching workspaces requires a real workspace superuser.")
        return True
    return request.user.is_demo


def workspace_url(request, name, *args, query=None):
    if in_demo_route(request) and can_switch(request.user):
        name = "demo:" + name
    return reverse(name, args=args, query=query)


def switcher(request):
    if not can_switch(request.user) or not request.resolver_match or request.user.is_first_login:
        return {}
    route = request.resolver_match.url_name
    if route in {"home", "task_list", "kanban_board", "dashboard", "manager_dashboard", "user_list"}:
        target = route
    elif route in {"task_detail", "edit_task", "update_task_status", "delete_task", "retry_assignment"}:
        target = "task_list"
    elif route in {"create_task", "workspace_summary"}:
        target = "home"
    else:
        return {}
    return {
        "scope": "all" if route == "workspace_summary" else "demo" if in_demo_route(request) else "real",
        "real_url": reverse(target),
        "demo_url": reverse("demo:" + target),
    }
