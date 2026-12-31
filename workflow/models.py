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
    discussion_revision = models.PositiveBigIntegerField(default=0, editable=False)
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

    original_deadline_known = models.BooleanField(default=False, editable=False)
    original_due_date = models.DateField(null=True, editable=False)
    original_was_on_time = models.BooleanField(null=True, editable=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    was_on_time = models.BooleanField(null=True, blank=True)  # Unknown, undated or still open

    def save(self, *args, **kwargs):
        # All forms, including Django admin, use the same completion rules.
        fields = kwargs.get("update_fields")
        if self._state.adding:
            self.original_deadline_known = True
            self.original_due_date = self.due_date
            self.auto_assign_pending = self.assigned_to_id is None
        elif fields is not None and "assigned_to" in fields:
            # Manual assignment (including clearing it) disables automatic selection.
            self.auto_assign_pending = False
            self.workload = 0
            fields = set(fields) | {"auto_assign_pending", "workload"}
            kwargs["update_fields"] = fields
        if fields is None or "status" in fields:
            if self.status != "done":
                self.completed_at = self.was_on_time = self.original_was_on_time = None
            elif self.completed_at is None:
                self.completed_at = timezone.now()
                day = timezone.localdate(self.completed_at)
                self.was_on_time = day <= self.due_date if self.due_date else None
                self.original_was_on_time = day <= self.original_due_date if self.original_due_date else None
            if fields is not None:
                kwargs["update_fields"] = set(fields) | {"completed_at", "was_on_time", "original_was_on_time"}
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title

    class Meta:
        ordering = ['due_date', 'priority']
        indexes = [
            models.Index(fields=["status", "is_demo", "priority", "due_date"], name="task_lane_sort_idx"),
            models.Index(fields=["status", "is_demo", "assigned_to"], name="task_owner_scope_idx"),
            models.Index(fields=["status", "-completed_at", "-id"], name="task_status_completed_idx"),
        ]

class TaskEvent(models.Model):
    """Immutable snapshots keep attribution when an employee leaves."""
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(max_length=16, choices=[
        ("deadline", "Deadline changed"), ("completed", "Completed"), ("reopened", "Reopened"),
        ("assigned", "Assigned"), ("reassigned", "Reassigned"), ("released", "Unassigned"),
        ("started", "Started"), ("returned", "Returned to To Do"),
        ("legacy", "Recorded completion before history tracking"),
    ])
    occurred_at = models.DateTimeField(default=timezone.now)
    actor_label = models.CharField(max_length=160, blank=True)
    owner_label = models.CharField(max_length=160, blank=True)
    previous_owner_label = models.CharField(max_length=160, blank=True)
    reason = models.CharField(max_length=80, blank=True)
    previous_due_date = models.DateField(null=True)
    due_date = models.DateField(null=True)
    was_on_time = models.BooleanField(null=True)
    original_was_on_time = models.BooleanField(null=True)

    class Meta:
        ordering = ["-occurred_at", "-pk"]


class DeletedSubmission(models.Model):
    """Only the opaque key survives deletion, for replay detection."""
    key = models.UUIDField(primary_key=True, editable=False)


class Comment(models.Model):
    submission_key = models.UUIDField(null=True, unique=True, editable=False)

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


class SavedTaskView(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    is_demo = models.BooleanField()
    name = models.CharField(max_length=60)
    filters = models.JSONField(default=dict)
    is_default = models.BooleanField(default=False)

    class Meta:
        ordering = ["name", "pk"]
        constraints = [
            models.UniqueConstraint(
                models.functions.Lower("name"), "user", "is_demo", name="unique_task_view_name",
            ),
            models.UniqueConstraint(
                fields=["user", "is_demo"], condition=models.Q(is_default=True), name="one_default_task_view",
            ),
        ]
