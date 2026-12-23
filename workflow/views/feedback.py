from django.shortcuts import render


def status_fragment(request, template, task, previous_status):
    """Confirm the status only after the transactional service returns."""
    response = render(request, template, {"task": task})
    header = "X-Task-Unchanged" if previous_status == task.status else "X-Task-Saved"
    response[header] = str(task.pk)
    response["X-Task-Status"] = task.get_status_display()
    return response
