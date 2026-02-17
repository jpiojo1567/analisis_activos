# stocks/management/commands/create_views.py
from django.core.management.base import BaseCommand
from django.db import connection

class Command(BaseCommand):
    help = 'Elimina todas las vistas SQL'

    def handle(self, *args, **options):
        with connection.cursor() as cursor:
            cursor.execute("DROP VIEW IF EXISTS vw_simbolos;")
            cursor.execute("DROP VIEW IF EXISTS vw_combinacion_by_symbol;")
        self.stdout.write(self.style.SUCCESS('Vistas eliminadas correctamente'))