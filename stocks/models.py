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
    ticker = models.CharField(max_length=20)
    news_title = models.TextField()
    summary = models.TextField(blank=True)
    url = models.URLField(unique=False)
    source = models.CharField(max_length=100)
    time_published = models.DateTimeField()
    
    # ==========================================
    # ANÁLISIS FINAL (el que decides usar)
    # ==========================================
    sentiment_label = models.CharField(
        blank=True,
        max_length=50,
        help_text="Sentiment final decidido: Bullish, Bearish, Neutral"
    )
    sentiment_score = models.FloatField(
        blank=True,
        help_text="Score del sentiment final (-1 a 1)"
    )
    analysis_source = models.CharField(
        blank=True,
        max_length=50,
        help_text="Fuente del análisis: AlphaVantage-Ticker, AlphaVantage-Overall, o FinBERT-Local"
    )
    confidence_score = models.FloatField(
        blank=True,
        help_text="Nivel de confianza del análisis (0 a 1)"
    )
    
    # ==========================================
    # ANÁLISIS DE ALPHA VANTAGE (para comparar)
    # ==========================================
    av_sentiment_label = models.CharField(
        max_length=50, 
        null=True, 
        blank=True,
        help_text="Sentiment específico del ticker según AV"
    )
    av_sentiment_score = models.FloatField(
        null=True, 
        blank=True,
        help_text="Score del ticker según AV"
    )
    av_relevance_score = models.FloatField(
        null=True, 
        blank=True,
        help_text="Relevancia de la noticia para el ticker (0 a 1)"
    )
    av_overall_label = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="Sentiment general de la noticia según AV"
    )
    av_overall_score = models.FloatField(
        null=True,
        blank=True,
        help_text="Score general de la noticia según AV"
    )
    
    # ==========================================
    # ANÁLISIS LOCAL CON FINBERT (para comparar)
    # ==========================================
    local_sentiment_label = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="Sentiment según FinBERT local"
    )
    local_sentiment_score = models.FloatField(
        null=True,
        blank=True,
        help_text="Score según FinBERT local"
    )
    analyzed_text_type = models.CharField(
        max_length=20,
        default='title',
        help_text="Qué se analizó: 'title' o 'summary'"
    )
    
    # ==========================================
    # METADATA
    # ==========================================
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "Sentiment Data"
        verbose_name_plural = "Sentiment Data"
        ordering = ['-time_published']
        # NUEVO: Constraint único por combinación URL + Ticker
        constraints = [
            models.UniqueConstraint(
                fields=['url', 'ticker'],
                name='unique_url_ticker'
            )
        ]

        indexes = [
            models.Index(fields=['ticker', '-time_published']),
            models.Index(fields=['sentiment_label']),
            models.Index(fields=['confidence_score']),
        ]
    
    def __str__(self):
        return f"{self.ticker} - {self.news_title[:50]} ({self.sentiment_label})"
    
    @property
    def sentiment_agreement(self):
        '''
        Compara si AV y FinBERT están de acuerdo.
        Útil para medir la calidad del análisis.
        '''
        if not (self.av_sentiment_label and self.local_sentiment_label):
            return None
        
        av_simple = self._simplify_sentiment(self.av_sentiment_label)
        local_simple = self._simplify_sentiment(self.local_sentiment_label)
        
        return av_simple == local_simple
    
    def _simplify_sentiment(self, label):
        '''Simplifica labels a positive/negative/neutral'''
        if not label:
            return None
        label = label.lower()
        if 'bull' in label or 'positive' in label:
            return 'positive'
        elif 'bear' in label or 'negative' in label:
            return 'negative'
        else:
            return 'neutral'
    
    @property
    def is_high_confidence(self):
        '''Determina si el análisis es de alta confianza'''
        return self.confidence_score >= 0.7
    
    @property
    def is_high_relevance(self):
        '''Determina si la noticia es altamente relevante para el ticker'''
        if not self.av_relevance_score:
            return False
        return self.av_relevance_score >= 0.7
"""

# ==========================================
# MIGRACIÓN PARA AGREGAR LOS CAMPOS
# ==========================================
# Después de modificar el modelo, ejecutar:
# python manage.py makemigrations
# python manage.py migrate


# ==========================================
# QUERIES ÚTILES PARA ANÁLISIS
# ==========================================

"""
"""
# 1. Obtener noticias de alta confianza y relevancia
high_quality_news = SentimentData.objects.filter(
    confidence_score__gte=0.7,
    av_relevance_score__gte=0.7
)

# 2. Comparar precisión de AV vs FinBERT
from django.db.models import Q, Count

agreement_stats = SentimentData.objects.exclude(
    Q(av_sentiment_label__isnull=True) | Q(local_sentiment_label__isnull=True)
).aggregate(
    total=Count('id'),
    # Puedes agregar más métricas aquí
)

# 3. Obtener sentiment agregado por ticker (últimas 24hs)
from datetime import timedelta
from django.utils import timezone
from django.db.models import Avg

ticker_sentiment = SentimentData.objects.filter(
    ticker='AAPL',
    time_published__gte=timezone.now() - timedelta(days=1),
    is_high_confidence=True
).aggregate(
    avg_score=Avg('sentiment_score'),
    count=Count('id')
)

# 4. Obtener noticias donde AV y FinBERT NO coinciden
# (para revisar y mejorar el modelo)
disagreements = SentimentData.objects.filter(
    av_sentiment_label__isnull=False,
    local_sentiment_label__isnull=False
).exclude(
    # Aquí necesitarías lógica custom, mejor usar .filter() con método
)

# 5. Mejores noticias para trading signals
# (alta relevancia + alta confianza + recientes)
trading_signals = SentimentData.objects.filter(
    time_published__gte=timezone.now() - timedelta(hours=6),
    av_relevance_score__gte=0.8,
    confidence_score__gte=0.8
).order_by('-time_published')

# 6. Análisis de cobertura por fuente
from django.db.models import Count
source_coverage = SentimentData.objects.values('source').annotate(
    count=Count('id')
).order_by('-count')
"""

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

class Combinacion2(models.Model):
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

# Modelo actualizado para la vista vw_combinacion_by_symbol
# Ubicación: stocks/models.py

class Combinacion(models.Model):
    """
    Vista SQL que agrega datos de sentiment por símbolo.
    Compatible con el modelo SentimentData actualizado.
    """
    # Campo ID de la vista
    id = models.IntegerField(primary_key=True)
    
    symbol = models.CharField(max_length=10)
    
    # ==========================================
    # SCORES PRINCIPALES
    # ==========================================
    consensus_score = models.FloatField(
        help_text="Score de consenso ponderado por confianza y relevancia (-1 a 1)"
    )
    global_weight_sentiment = models.FloatField(
        help_text="Score ponderado global (tu cálculo original)"
    )
    total_relevance = models.FloatField(
        help_text="Suma de relevancia de todas las noticias"
    )
    overall_sentiment_index = models.FloatField(
        help_text="Índice de sentiment general (tu cálculo original)"
    )
    
    # ==========================================
    # PESOS POR SENTIMENT
    # ==========================================
    bullish_weight = models.FloatField(
        help_text="Proporción de relevancia en noticias bullish"
    )
    bearish_weight = models.FloatField(
        help_text="Proporción de relevancia en noticias bearish"
    )
    
    # ==========================================
    # RELEVANCIA POR SENTIMENT
    # ==========================================
    bullish_relevance = models.FloatField(
        help_text="Relevancia total de noticias bullish"
    )
    bearish_relevance = models.FloatField(
        help_text="Relevancia total de noticias bearish"
    )
    neutral_relevance = models.FloatField(
        help_text="Relevancia total de noticias neutral"
    )
    
    # ==========================================
    # CAMPOS ADICIONALES (nuevos)
    # ==========================================
    total_news = models.IntegerField(
        help_text="Total de noticias analizadas"
    )
    avg_confidence = models.FloatField(
        help_text="Confianza promedio de los análisis"
    )
    avg_relevance = models.FloatField(
        help_text="Relevancia promedio de las noticias"
    )
    high_quality_news = models.IntegerField(
        help_text="Cantidad de noticias de alta calidad (conf>=0.7, rel>=0.6)"
    )
    
    # ==========================================
    # CONTEOS POR SENTIMENT
    # ==========================================
    bullish_count = models.IntegerField(
        help_text="Cantidad de noticias bullish"
    )
    bearish_count = models.IntegerField(
        help_text="Cantidad de noticias bearish"
    )
    neutral_count = models.IntegerField(
        help_text="Cantidad de noticias neutral"
    )
    
    # ==========================================
    # CALIDAD Y METADATA
    # ==========================================
    source_agreement_pct = models.FloatField(
        help_text="Porcentaje de acuerdo entre AlphaVantage y FinBERT"
    )
    last_news_date = models.DateTimeField(
        help_text="Fecha de la última noticia"
    )
    
    # ==========================================
    # INTERPRETACIÓN Y SEÑALES
    # ==========================================
    consensus_interpretation = models.CharField(
        max_length=50,
        help_text="Interpretación del consenso: STRONGLY_BULLISH, BULLISH, NEUTRAL, BEARISH, STRONGLY_BEARISH"
    )
    trading_signal = models.CharField(
        max_length=10,
        help_text="Señal de trading: BUY, SELL, HOLD"
    )
    
    # ==========================================
    # PROPIEDADES CALCULADAS
    # ==========================================
    
    @property
    def composite_score(self):
        """
        Tu cálculo original.
        Retorna el producto de relevance_score y sentiment_score.
        """
        return self.total_relevance * 1.0
    
    @property
    def is_high_confidence(self):
        """Determina si el análisis general es de alta confianza"""
        return self.avg_confidence >= 0.7
    
    @property
    def is_strong_signal(self):
        """Determina si la señal de trading es fuerte"""
        return (
            self.trading_signal in ['BUY', 'SELL'] and
            self.high_quality_news >= 2 and
            abs(self.consensus_score) > 0.5
        )
    
    @property
    def sentiment_distribution(self):
        """
        Retorna un diccionario con la distribución porcentual de sentiments.
        """
        total = self.bullish_count + self.bearish_count + self.neutral_count
        if total == 0:
            return {'bullish': 0, 'bearish': 0, 'neutral': 0}
        
        return {
            'bullish': (self.bullish_count / total) * 100,
            'bearish': (self.bearish_count / total) * 100,
            'neutral': (self.neutral_count / total) * 100
        }
    
    @property
    def quality_score(self):
        """
        Score de calidad general del análisis (0 a 1).
        Combina: confianza, relevancia, cantidad de noticias y acuerdo entre fuentes.
        """
        # Normalizar cantidad de noticias (máximo 10)
        news_factor = min(self.total_news / 10, 1.0)
        
        # Normalizar acuerdo entre fuentes (0-100 a 0-1)
        agreement_factor = self.source_agreement_pct / 100
        
        # Promedio ponderado
        quality = (
            self.avg_confidence * 0.3 +
            self.avg_relevance * 0.3 +
            news_factor * 0.2 +
            agreement_factor * 0.2
        )
        
        return quality
    
    @property
    def emoji_signal(self):
        """Retorna emoji según la señal de trading"""
        if self.trading_signal == 'BUY':
            return '📈'
        elif self.trading_signal == 'SELL':
            return '📉'
        else:
            return '⏸️'
    
    @property
    def emoji_interpretation(self):
        """Retorna emoji según la interpretación del consenso"""
        if 'STRONGLY_BULLISH' in self.consensus_interpretation:
            return '🚀'
        elif 'BULLISH' in self.consensus_interpretation:
            return '✅'
        elif 'BEARISH' in self.consensus_interpretation:
            return '❌'
        elif 'STRONGLY_BEARISH' in self.consensus_interpretation:
            return '🔴'
        else:
            return '➖'
    
    # ==========================================
    # MÉTODOS
    # ==========================================
    
    def __str__(self):
        return f"{self.symbol} - {self.consensus_interpretation} ({self.consensus_score:.3f})"
    
    class Meta:
        managed = False  # Django no intentará crear o modificar esta tabla
        db_table = "vw_combinacion_by_symbol"  # Nombre de la vista en la base de datos
        ordering = ['-consensus_score']
        verbose_name = "Análisis de Sentiment por Símbolo"
        verbose_name_plural = "Análisis de Sentiment por Símbolo"


# ============================================================
# QUERIES DE EJEMPLO PARA USAR EN TUS VIEWS
# ============================================================

"""
# 1. Obtener top 10 símbolos más bullish
top_bullish = Combinacion.objects.filter(
    high_quality_news__gte=2
).order_by('-consensus_score')[:10]

# 2. Obtener señales de trading activas
trading_signals = Combinacion.objects.filter(
    trading_signal__in=['BUY', 'SELL'],
    high_quality_news__gte=2
).order_by('-consensus_score')

# 3. Obtener símbolos con alta calidad pero señal contradictoria
contradictions = Combinacion.objects.filter(
    high_quality_news__gte=3,
    source_agreement_pct__lt=60
).order_by('source_agreement_pct')

# 4. Obtener todos con interpretación incluida
all_symbols = Combinacion.objects.all()
for symbol in all_symbols:
    print(f"{symbol.emoji_interpretation} {symbol.symbol}: {symbol.consensus_interpretation}")
    print(f"  Señal: {symbol.emoji_signal} {symbol.trading_signal}")
    print(f"  Calidad: {symbol.quality_score:.2f}")
    print(f"  Noticias: {symbol.total_news} ({symbol.high_quality_news} de alta calidad)")

# 5. Filtrar solo señales fuertes
strong_signals = [s for s in Combinacion.objects.all() if s.is_strong_signal]

# 6. Obtener distribución de sentiments
symbol = Combinacion.objects.get(symbol='AAPL')
distribution = symbol.sentiment_distribution
print(f"Bullish: {distribution['bullish']:.1f}%")
print(f"Bearish: {distribution['bearish']:.1f}%")
print(f"Neutral: {distribution['neutral']:.1f}%")
"""