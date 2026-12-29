from django import template

from workflow.lifecycle import choices

register = template.Library()
register.simple_tag(choices, name="status_choices")
