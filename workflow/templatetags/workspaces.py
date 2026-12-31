from django import template

from accounts.workspaces import task_navigation, workspace_url

register = template.Library()


@register.simple_tag(takes_context=True)
def workspace_link(context, name, *args):
    return workspace_url(context["request"], name, *args)


@register.simple_tag(takes_context=True)
def task_return(context):
    url, label, _ = task_navigation(context["request"])
    return {"url": url, "label": label}


@register.simple_tag(takes_context=True)
def nav_state(context, route):
    request = context["request"]
    current = getattr(request.resolver_match, "url_name", None)
    if route == current:
        return "page"
    if current in {"task_detail", "edit_task", "update_task_status"}:
        parent = {"home": "home", "board": "kanban_board"}.get(request.GET.get("source"), "task_list")
    else:
        parent = {"profile_edit": "profile", "change_password": "profile", "create_user_from_request": "pending_requests"}.get(current)
    return "location" if route == parent else ""
