from django.conf import settings
from django.core import checks
from django.core.management.base import BaseCommand, CommandError

from workflow.ml.inference import model_warnings


class Command(BaseCommand):
    help = "Check production configuration and both model bundles before release."
    requires_system_checks = []

    def handle(self, **options):
        if settings.ENVIRONMENT != "production":
            raise CommandError("Run check_release with DJANGO_ENV=production.")
        # Neither subdomain policy nor browser preload enrollment is assumed.
        advisory = {"security.W005", "security.W021"}
        failures = list(model_warnings())
        for issue in checks.run_checks(include_deployment_checks=True):
            if issue.level == checks.WARNING and issue.id in advisory:
                self.stdout.write(f"Advisory {issue.id}: {issue.msg}")
            elif issue.is_serious(checks.WARNING):
                failures.append(str(issue))
        if failures:
            raise CommandError("\n".join(failures))
        self.stdout.write("Production checks passed. Both model bundles loaded.")
