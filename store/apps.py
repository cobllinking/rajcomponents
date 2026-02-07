from django.apps import AppConfig


class StoreConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'store'

    def ready(self):
        from django.contrib.auth.models import User
        from django.db.utils import OperationalError

        try:
            if not User.objects.filter(username="admin").exists():
                User.objects.create_superuser(
                    username="rajgarande",
                    email="rajkumargarande12@gmail.com",
                    password="Raj@0712"
                )
        except OperationalError:
            # Database tables not ready yet
            pass
