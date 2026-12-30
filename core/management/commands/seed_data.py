from django.core.management.base import BaseCommand

from core.seed import seed
from core.models import Exercise, Food


class Command(BaseCommand):
    help = "Load (or refresh) the built-in food and exercise libraries."

    def handle(self, *args, **options):
        seed()
        self.stdout.write(
            self.style.SUCCESS(
                f"Done: {Food.objects.filter(owner__isnull=True).count()} foods, "
                f"{Exercise.objects.count()} exercises."
            )
        )
