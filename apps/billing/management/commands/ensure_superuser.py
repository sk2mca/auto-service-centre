import os
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand

class Command(BaseCommand):
    def handle(self, *args, **options):
        name, password = os.environ.get("DJANGO_SUPERUSER_USERNAME"), os.environ.get("DJANGO_SUPERUSER_PASSWORD")
        if name and password and not User.objects.filter(username=name).exists():
            User.objects.create_superuser(name, "", password)
            self.stdout.write(f"Created superuser {name}")
