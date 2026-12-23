"""Replay an isolated fictional team's work through the application services."""
import random
from datetime import datetime, time, timedelta
from heapq import heappop, heappush
from itertools import count, product
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from accounts.models import CustomUser, SignupRequest
from workflow.ml import inference
from workflow.models import Comment, Task
from workflow.services import recalculate_task_priority, save_and_score

TEAM = [
    ("Mira Shrestha", "Delivery"),
    ("Aayush Karki", "Product Engineering"),
    ("Riya Gurung", "Product Engineering"),
    ("Prabin Thapa", "Product Engineering"),
    ("Sneha Joshi", "Quality Engineering"),
    ("Kiran Rai", "Quality Engineering"),
    ("Anisha Shah", "Product Engineering"),
    ("Sujan Maharjan", "Product Engineering"),
]
AREAS = (
    "invoice approvals", "expense claims", "vendor onboarding", "renewal reminders",
    "payout reconciliation", "refund requests", "customer statements", "billing contacts",
    "purchase orders", "account invitations", "tax reports", "warehouse transfers",
    "order cancellations", "return authorizations", "discount rules", "credit notes",
    "support escalations", "delivery exceptions", "inventory adjustments", "shipment tracking",
    "payment disputes", "contract amendments", "subscription changes", "trial extensions",
    "stock alerts", "quote revisions", "service requests", "audit exports",
    "order fulfillment", "customer onboarding", "account closures", "product imports",
)
# Title, acceptance criteria, planned working days, review note.
WORK = (
    ("Prevent duplicate submissions", "Retry a timed-out save without creating a second record.", 4,
     "A second click during a slow response still needs a regression check."),
    ("Correct the date range filter", "Include records from both boundary dates in Kathmandu time.", 2,
     "Please include a record saved just before midnight."),
    ("Add a change history panel", "Show who changed each field and sort the latest event first.", 7,
     "Include changes from accounts that have since been deactivated."),
    ("Fix mobile table overflow", "Keep row actions reachable at 360 px without clipping the last column.", 2,
     "Check the smallest screen with a long customer name."),
    ("Investigate missing notifications", "Trace the delivery log and resend only events without a receipt.", 3,
     "The staging mailbox now has a delayed delivery example."),
    ("Preserve filters during pagination", "Keep search text and sort direction after opening the next page.", 2,
     "Test a search containing an ampersand."),
    ("Improve empty state guidance", "Distinguish no matches from a new account with no records.", 1,
     "Use different wording when a filter is active."),
    ("Reconcile dashboard totals", "Compare dashboard counts with the underlying records for the same period.", 3,
     "Please check archived rows separately."),
    ("Add bulk review actions", "Preview the selection and report individual validation failures.", 8,
     "Confirm the selection survives moving to the next page."),
    ("Reduce list load time", "Measure the slowest query and compare it with a 5,000-row fixture.", 5,
     "The larger sample is available in staging."),
    ("Verify role restrictions", "Check read-only and manager access after changing team membership.", 2,
     "Repeat the scenario after switching teams."),
    ("Handle expired sessions", "Preserve unsaved input through sign-in and resume editing safely.", 5,
     "Please include a session expiry during submission."),
    ("Repair CSV formatting", "Keep leading zeros, quoted commas and non-English names intact.", 2,
     "Added an example with a comma in the company name."),
    ("Add saved views", "Restore filters by user and support renaming a saved selection.", 7,
     "Confirm two users can choose the same view name."),
    ("Review notification wording", "Include the reference number and a link to the affected record.", 1,
     "Make the subject line readable on small screens."),
    ("Fix stale status badges", "Refresh the detail panel after a status change without a full reload.", 3,
     "Check the list badge as well as the detail panel."),
    ("Test recovery after a failed save", "Simulate a rejected update and ensure the last saved values remain visible.", 3,
     "Include a retry after the validation error is fixed."),
    ("Document the support handoff", "Add reproduction steps, expected behavior and the escalation owner.", 1,
     "Link the troubleshooting checklist in the handoff."),
)
BLOCKERS = (
    "Waiting for a representative sample from support before final verification.",
    "Review found another edge case. Moving this back to implementation.",
    "The staging refresh is delayed. Verification will resume after the environment is available.",
    "The product owner requested a change to the acceptance criteria.",
)


def workday(day, offset):
    while offset:
        day += timedelta(days=1)
        if day.weekday() < 5:
            offset -= 1
    return day


class Command(BaseCommand):
    help = "Seed fictional development history once, without resetting existing data."

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=420)
        parser.add_argument("--seed", type=int, default=20261223)

    @transaction.atomic
    def handle(self, **options):
        if settings.ENVIRONMENT != "development" or connection.vendor != "sqlite":
            raise CommandError("This seed requires development settings and SQLite.")
        if Task.objects.filter(is_demo=True).exists():
            self.stdout.write("Demo history already exists. No changes made.")
            return
        if Task.objects.exists() or CustomUser.objects.filter(is_superuser=False).exists() or SignupRequest.objects.exists():
            raise CommandError("Use an empty development workspace. Existing records were left intact.")
        if not (inference.ML_AVAILABLE and inference.ASSIGNMENT_ML_AVAILABLE):
            raise CommandError("Both trusted model bundles must be available.")
        size = options["count"]
        if not 1 <= size <= len(AREAS) * len(WORK):
            raise CommandError(f"Choose between 1 and {len(AREAS) * len(WORK)} tasks.")

        rng = random.Random(options["seed"])
        now = timezone.localtime()
        first = now.date() - timedelta(days=182)
        team = []
        for i, (name, department) in enumerate(TEAM):
            username = "demo.manager" if i == 0 else "demo." + name.split()[0].lower()
            user = CustomUser.objects.create_user(
                username=username, is_demo=True, name=name, department=department, employee_id=f"DEMO-{i+1:03}",
                email=f"{username}@example.invalid", password=None,
                date_joined=now - timedelta(days=rng.randint(200, 650)),
            )
            group, _ = Group.objects.get_or_create(name="Manager" if i == 0 else "Member")
            user.groups.add(group)
            team.append(user)

        events, sequence = [], count()

        def schedule(when, action, *args):
            if when <= now:
                heappush(events, (when, next(sequence), action, args))

        def at(day, start, end):
            return datetime.combine(day, time(rng.randrange(start, end), rng.randrange(60)), tzinfo=now.tzinfo)

        days = [first + timedelta(days=i) for i in range(182) if (first + timedelta(days=i)).weekday() < 5]
        # Intake is heavier at sprint starts and lighter on Fridays.
        weights = [(1.5 if d.weekday() == 0 else 0.7 if d.weekday() == 4 else 1)
                   * (1.4 if d.isocalendar().week % 2 == 0 else 1) for d in days]
        items = rng.sample(list(product(AREAS, WORK)), size)
        planning = [d for d in days if d.weekday() == 0 and d.isocalendar().week % 2 == 0]
        # Quarterly launches and a recent release bring heavier batches of review work.
        release_days = [planning[2], planning[8], planning[-2]]
        intake = planning + release_days * 6
        arrivals = sorted(
            (at(rng.choice(intake), 9, 12), True) if rng.random() < 0.50 else (at(d, 9, 16), False)
            for d in rng.choices(days, weights=weights, k=size)
        )
        for number, ((when, planned), (area, work)) in enumerate(zip(arrivals, items), 1001):
            schedule(when, "create", number, area, work, planned)

        while events:
            when, _, action, args = heappop(events)
            # This standalone process replays events in order. Django's timestamps,
            # localdate, scoring and completion logic all see the same event time.
            with patch("django.utils.timezone.now", new=lambda: when):
                if action == "create":
                    number, area, (title, criteria, effort, note), planned = args
                    day = when.date()
                    # Planned work queues behind the current sprint. Support issues start sooner.
                    lead = rng.randint(1, 7) if planned else 0
                    due = workday(day, lead + effort) if rng.random() > 0.07 else None
                    owner = None
                    if rng.random() < 0.28:
                        owner = rng.choice(team[4:6] if title.startswith(("Test", "Verify")) else team)
                    task = Task(
                        title=f"DEMO-{number} | {title} for {area}",
                        description=f"Area: {area.capitalize()}.\nAcceptance criteria: {criteria}",
                        due_date=due, assigned_to=owner, is_demo=True,
                    )
                    save_and_score(task)
                    wait = lead + rng.choices([0, 1, 2], weights=[65, 28, 7])[0] + task.workload // 4
                    start_day = workday(day, wait)
                    start = at(start_day, 9, 13) if wait else when + timedelta(minutes=rng.randint(10, 70))
                    schedule(start, "start", task)
                    delay = rng.random() < 0.13
                    duration = max(0, round(effort * rng.triangular(0.25, 1.35, 0.65)) - 1)
                    finish_day = workday(start_day, duration + (rng.randint(2, 5) if delay else 0))
                    finish = at(finish_day, 13, 18)
                    if finish <= start + timedelta(minutes=45):
                        finish = at(workday(finish_day, 1), 10, 15)
                    if delay:
                        schedule(at(workday(start_day, 1), 10, 16), "comment", task, task.assigned_to, rng.choice(BLOCKERS))
                    elif rng.random() < 0.48:
                        reviewer = rng.choice([u for u in team if u.pk != task.assigned_to_id])
                        schedule(start + timedelta(minutes=30), "comment", task, reviewer, note)
                    schedule(finish, "finish", task)
                elif action == "comment":
                    task, author, text = args
                    Comment.objects.create(task=task, author=author, text=text)
                else:
                    task, = args
                    task.status = "done" if action == "finish" else "in_progress"
                    save_and_score(task, fields={"status"})

        for task in Task.objects.filter(is_demo=True).exclude(status="done"):
            recalculate_task_priority(task)
        self.stdout.write(self.style.SUCCESS(f"Created {size} synthetic tasks for {len(team)} demo users."))
