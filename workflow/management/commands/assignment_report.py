from django.core.management.base import BaseCommand
from django.db.models import F

from workflow.ml.evaluation import compare_penalty
from workflow.models import AssignmentObservation


class Command(BaseCommand):
    help = "Compare stored assignment forecasts with completed, dated outcomes by model version."

    def add_arguments(self, parser):
        parser.add_argument("--demo", action="store_true", help="Report synthetic history only.")

    def handle(self, **options):
        if options["demo"]:
            self.stdout.write("Synthetic demo only. These outcomes do not measure real performance.")
        observations = AssignmentObservation.objects.filter(
            task__is_demo=options["demo"], task__assigned_to__is_demo=options["demo"], task__due_date__isnull=False,
        )
        completed = observations.filter(
            task__status="done", task__completed_at__gte=F("recorded_at"),
            task__was_on_time__isnull=False,
        )
        self.stdout.write(f"Observations: {observations.count()}, completed: {completed.count()}")
        if not completed.exists():
            self.stdout.write("No eligible completion outcomes. Accuracy cannot be estimated.")
            return
        for version in completed.values_list("model_version", flat=True).distinct().order_by("model_version"):
            rows = list(completed.filter(model_version=version).values_list(
                "task__was_on_time", "probability", "workload",
            ))
            raw, penalized = compare_penalty(*zip(*rows))
            self.stdout.write(
                f"{version} n={len(rows)} raw Brier={raw:.5f} penalized MSE={penalized:.5f}"
            )
        self.stdout.write("Completed tasks only. These scores cannot establish which routing policy is faster.")
