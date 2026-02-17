from django.db import models

# Create your models here.

class AnalystData(models.Model):
    symbol = models.CharField(max_length=10, default="N/A")
    mercado = models.CharField(max_length=10, blank=True, null=True)
    source = models.CharField(max_length=50, blank=True, null=True)
    analyst_target_price = models.FloatField(default=0.0, null=True)
    current_price = models.FloatField(default=0.0, null=True)  # Nuevo campo requerido
    recommendation = models.CharField(max_length=50, blank=True, null=True)
    last_updated = models.DateTimeField(auto_now=True, null=True)
    targetHighPrice = models.FloatField(default=0.0, null=True)  # Nuevo campo requerido
    targetLowPrice = models.FloatField(default=0.0, null=True)  # Nuevo campo requerido
    targetMeanPrice = models.FloatField(default=0.0, null=True)  # Nuevo campo requerido
    targetMedianPrice = models.FloatField(default=0.0, null=True)  # Nuevo campo requerido
    recommendationMean = models.FloatField(default=0.0, null=True)  # Nuevo campo requerido
    recommendationKey = models.CharField(max_length=10,default="N/A", null=True)  # Nuevo campo requerido
    numberOfAnalystOpinions = models.FloatField(default=0.0, null=True)  # Nuevo campo requerido
    averageAnalystRating = models.CharField(max_length=50, default="N/A", null=True)  # Nuevo campo requerido
    periodo_0 = models.CharField(max_length=50, blank=True, null=True)
    periodo_1 = models.CharField(max_length=50, blank=True, null=True)
    periodo_2 = models.CharField(max_length=50, blank=True, null=True)
    periodo_3 = models.CharField(max_length=50, blank=True, null=True)


    def __str__(self):
        return f"{self.symbol} - {self.source}"

class SentimentData(models.Model):
    ticker = models.CharField(max_length=10)
    sentiment_label = models.CharField(max_length=20)
    sentiment_score = models.FloatField()
    relevance_score = models.FloatField()  # Nombre actualizado para coincidir con el campo
    news_title = models.TextField()
    source = models.CharField(max_length=100)
    time_published = models.DateTimeField()  # Nombre actualizado
    url = models.TextField(max_length=100)
    # En models.py agregás:
    summary = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"{self.ticker} - {self.sentiment_label}"

class LstSimbolos(models.Model):
    symbol = models.CharField(max_length=10)
    name = models.CharField(max_length=50)
    mercado = models.CharField(max_length=10)

    def __str__(self):
        return f"{self.mercado}:{self.symbol} - {self.name}"

class Simbolos(models.Model):
    symbol = models.CharField(max_length=10, db_column='symbol') 
    name = models.CharField(max_length=50)
    exchange = models.CharField(max_length=50)
    sector = models.CharField(max_length=50)

    def __str__(self):
        return f"{self.exchange}:{self.symbol}/{self.name}/{self.sector}"

    class Meta:
        managed = False  # Django no intentará crear o modificar esta tabla
        db_table = "vw_simbolos"  # Nombre de la vista en la base de datos

class Combinacion(models.Model):
    symbol = models.CharField(max_length=10)
    global_weight_sentiment = models.FloatField()
    total_relevance = models.FloatField()
    overall_sentiment_index = models.FloatField()
    bullish_weight = models.FloatField()
    bearish_weight = models.FloatField()
    bullish_relevance = models.FloatField()
    bearish_relevance = models.FloatField()
    neutral_relevance = models.FloatField()

    # Campo calculado (no se almacena en la base de datos)
    @property
    def composite_score(self):
        """Retorna el producto de relevance_score y sentiment_score."""
        return self.total_relevance * 1.0

    def __str__(self):
        return f"{self.symbol} - {self.total_relevance}"

    class Meta:
        managed = False  # Django no intentará crear o modificar esta tabla
        db_table = "vw_combinacion_by_symbol"  # Nombre de la vista en la base de datos