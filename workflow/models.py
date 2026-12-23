from django.db import models
from django.conf import settings
from django.utils import timezone

class Task(models.Model):
    STATUS_CHOICES = [
        ('todo', 'To Do'),
        ('in_progress', 'In Progress'),
        ('done', 'Done'),
    ]

    PRIORITY_CHOICES = [
        ('Low', 'Low'),
        ('Medium', 'Medium'),
        ('High', 'High'),
    ]

    revision = models.PositiveBigIntegerField(default=0, editable=False)
    submission_id = models.UUIDField(null=True, unique=True, editable=False)
    is_demo = models.BooleanField(default=False, editable=False)
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='todo')
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default='Medium')
    auto_assign_pending = models.BooleanField(default=True, editable=False)
    workload = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    due_date = models.DateField(null=True, blank=True)

    completed_at = models.DateTimeField(null=True, blank=True)
    was_on_time = models.BooleanField(null=True, blank=True)  # None = not yet completed

    def save(self, *args, **kwargs):
        # All forms, including Django admin, use the same completion rules.
        fields = kwargs.get("update_fields")
        if self._state.adding:
            self.auto_assign_pending = self.assigned_to_id is None
        elif fields is not None and "assigned_to" in fields:
            # Manual assignment (including clearing it) disables automatic selection.
            self.auto_assign_pending = False
            self.workload = 0
            fields = set(fields) | {"auto_assign_pending", "workload"}
            kwargs["update_fields"] = fields
        if fields is None or "status" in fields:
            if self.status != "done":
                self.completed_at = self.was_on_time = None
            elif self.completed_at is None:
                self.completed_at = timezone.now()
                self.was_on_time = (
                    self.due_date is None or timezone.localdate(self.completed_at) <= self.due_date
                )
            if fields is not None:
                kwargs["update_fields"] = set(fields) | {"completed_at", "was_on_time"}
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title

    class Meta:
        ordering = ['due_date', 'priority']
        indexes = [
            models.Index(fields=["status", "-completed_at", "-id"], name="task_status_completed_idx"),
        ]

class DeletedSubmission(models.Model):
    """Only the opaque key survives deletion, for replay detection."""
    key = models.UUIDField(primary_key=True, editable=False)


class Comment(models.Model):
    @property
    def author_label(self):
        if self.author and self.task.is_demo and not self.author.is_demo:
            return "Workspace administrator"
        return self.author.display_name if self.author else "Former employee"

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='comments')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Comment by {self.author} on {self.task.title}"


class AssignmentObservation(models.Model):
    """Inputs captured before completion, independent of later priority refreshes."""

    task = models.OneToOneField(Task, on_delete=models.CASCADE, related_name="assignment_observation")
    recorded_at = models.DateTimeField(auto_now_add=True)
    model_version = models.CharField(max_length=32)
    days_to_due = models.PositiveIntegerField()
    workload = models.PositiveIntegerField()
    initial_priority = models.CharField(max_length=10, choices=Task.PRIORITY_CHOICES)
    probability = models.FloatField()
