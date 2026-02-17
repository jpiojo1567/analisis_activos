# stocks/management/commands/create_views.py
from django.core.management.base import BaseCommand
from django.db import connection

class Command(BaseCommand):
    help = 'Actualiza todas las vistas SQL'

    def handle(self, *args, **options):
        with connection.cursor() as cursor:
            cursor.execute("""
                CREATE VIEW vw_simbolos AS
                SELECT 
                    ROW_NUMBER() OVER () AS id,
                    symbol
                FROM (
                    SELECT symbol FROM stocks_analystdata
                    UNION
                    SELECT ticker as symbol FROM stocks_sentimentdata
                    ORDER BY ticker  -- Ordena antes de asignar los números
                );
            """)               
            cursor.execute("""
                CREATE VIEW vw_combinacion_by_symbol AS
                 select  ROW_NUMBER() OVER () AS id, ticker as symbol, 
                    SUM(sentiment_score * relevance_score) AS global_weight_sentiment,
                    SUM(relevance_score) AS total_relevance,
                    CASE 
                        WHEN SUM(relevance_score) > 0 THEN SUM(sentiment_score * relevance_score) / SUM(relevance_score)
                        ELSE 0
                    END AS overall_sentiment_index,
                    -- Agregar normalización por frecuencia
                    SUM(CASE 
                            WHEN sentiment_label = 'Bullish' or sentiment_label = 'Somewhat-Bullish' THEN relevance_score 
                            ELSE 0 
                        END) / NULLIF(SUM(relevance_score), 0) AS bullish_weight,
                    SUM(CASE 
                            WHEN sentiment_label = 'Bearish' or sentiment_label = 'Somewhat-Bearish' THEN relevance_score 
                            ELSE 0 
                        END) / NULLIF(SUM(relevance_score), 0) AS bearish_weight,
                    sum(case 
                            when sentiment_score < -0.15 then relevance_score else 0
                        end) as 'bearish_relevance',
                    sum(case 
                            when sentiment_score > 0.15 then relevance_score else 0
                        end) as 'bullish_relevance',
                    sum(case 
                            when sentiment_score <= 0.15 and sentiment_score >= -0.15 then relevance_score else 0
                        end) as 'neutral_relevance';
            """)
        self.stdout.write(self.style.SUCCESS('Vistas actualizadas correctamente'))




