from django import template

from accounts.workspaces import workspace_url

register = template.Library()


@register.simple_tag(takes_context=True)
def workspace_link(context, name, *args):
    return workspace_url(context["request"], name, *args)
