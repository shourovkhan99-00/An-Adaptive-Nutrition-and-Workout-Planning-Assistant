from django.apps import AppConfig
from django.db.utils import OperationalError, ProgrammingError


def _seed_after_migrate(sender, **kwargs):
    """Load / refresh the built-in food and exercise libraries after migrations."""
    from .seed import seed_builtin

    try:
        seed_builtin()
    except (OperationalError, ProgrammingError):
        pass


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"

    def ready(self):
        from django.db.models.signals import post_migrate

        post_migrate.connect(_seed_after_migrate, sender=self)
