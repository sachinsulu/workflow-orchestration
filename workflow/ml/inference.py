import logging

from django.db.models import Count, Max, Q

from . import artifacts

logger = logging.getLogger(__name__)


def _load(loader, name, version):
    try:
        return loader(artifacts.ROOT / name / version)
    except Exception as error:
        logger.error("%s %s unavailable (%s)", name, version, type(error).__name__)
        return None


priority_bundle = _load(artifacts.load_priority, "priority", artifacts.PRIORITY_VERSION)
assignment_bundle = _load(artifacts.load_assignment, "assignment", artifacts.ASSIGNMENT_VERSION)
ML_AVAILABLE = priority_bundle is not None
ASSIGNMENT_ML_AVAILABLE = assignment_bundle is not None
assignment_model, le_assign_priority = assignment_bundle or (None, None)
_priority_failed = False
_assignment_failed = False


def model_warnings():
    """Process-local health, including the last attempted prediction."""
    warnings = []
    if not ML_AVAILABLE:
        warnings.append("Priority model unavailable. New scores default to Medium.")
    elif _priority_failed:
        warnings.append("The latest priority prediction failed. Check application logs.")
    if not ASSIGNMENT_ML_AVAILABLE or _assignment_failed:
        warnings.append("Assignment predictions unavailable. Workload balancing remains active.")
    return warnings


def predict_task_priority(status, days_to_due, pending_tasks):
    global _priority_failed
    if not ML_AVAILABLE or days_to_due is None:
        return "Medium"
    if status not in artifacts.STATUSES:
        status = "todo"
    try:
        priority = artifacts.predict_priority(*priority_bundle, status, days_to_due, pending_tasks)
    except Exception:
        _priority_failed = True
        raise  # Required scoring failed. The enclosing write must roll back.
    _priority_failed = False
    return priority


def predict_best_assignee(users, days_to_due, priority):
    """Choose by open work and recency. Model estimates are for evaluation only."""
    from workflow.models import Task

    global _assignment_failed
    if not users:
        return None, {}
    stats = {
        row["assigned_to_id"]: (row["open_count"], row["latest"])
        for row in Task.objects.filter(assigned_to_id__in=[u.pk for u in users], is_demo=users[0].is_demo)
        .order_by().values("assigned_to_id").annotate(
            open_count=Count("pk", filter=Q(status__in=("todo", "in_progress"))),
            latest=Max("pk"),
        )
    }
    # Include completed tasks in recency so ties rotate even when work closes immediately.
    def rank(user):
        return (*stats.get(user.pk, (0, 0)), user.pk)

    chosen = min(users, key=rank)
    workloads = [rank(user)[0] for user in users]
    estimates = [None] * len(users)
    if ASSIGNMENT_ML_AVAILABLE and days_to_due is not None:
        try:
            encoded = le_assign_priority.transform([priority])[0]
            inputs = artifacts.assignment_inputs(days_to_due, workloads, encoded)
            estimates = artifacts.probabilities(assignment_model, inputs)
        except Exception as error:
            _assignment_failed = True
            logger.warning("Assignment estimate unavailable (%s)", type(error).__name__)
        else:
            _assignment_failed = False

    return chosen, {
        user.username: {"current_workload": load, "success_prob": None if prob is None else float(prob)}
        for user, load, prob in zip(users, workloads, estimates)
    }
