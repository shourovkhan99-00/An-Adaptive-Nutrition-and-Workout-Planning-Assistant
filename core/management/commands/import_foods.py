from django.core.management.base import BaseCommand, CommandError

from core import importers
from core.models import Food


class Command(BaseCommand):
    help = (
        "Import a public food dataset into the food database.\n\n"
        "  python manage.py import_foods usda PATH       USDA FoodData Central SR Legacy (folder or .zip of CSV files)\n"
        "  python manage.py import_foods foodnetbd FILE  FoodNetBD CSV file (Bangladeshi foods, Bengali names)\n\n"
        "Safe to run again: existing foods from the same dataset are updated, not duplicated."
    )

    def add_arguments(self, parser):
        parser.add_argument("dataset", choices=["usda", "foodnetbd"])
        parser.add_argument("path", help="Folder or .zip (usda) or .csv file (foodnetbd)")
        parser.add_argument("--limit", type=int, default=None, help="Only import the first N foods (for a quick test)")

    def handle(self, *args, **options):
        dataset, path, limit = options["dataset"], options["path"], options["limit"]
        try:
            if dataset == "usda":
                foods, portions = importers.import_usda(path, limit)
                self.stdout.write(self.style.SUCCESS(f"Imported {foods} USDA foods with {portions} serving sizes."))
            else:
                foods = importers.import_foodnetbd(path, limit)
                self.stdout.write(self.style.SUCCESS(f"Imported {foods} FoodNetBD foods."))
        except importers.ImportErrorMessage as exc:
            raise CommandError(str(exc))
        self.stdout.write(
            f"Food table now holds {Food.objects.filter(owner__isnull=True).count()} built-in foods "
            f"({Food.objects.filter(source='usda').count()} USDA, "
            f"{Food.objects.filter(source='foodnetbd').count()} FoodNetBD)."
        )
