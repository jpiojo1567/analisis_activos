"""
SCRIPT DE ANÁLISIS DE SENTIMENT PARA TRADING

Este script te ayuda a:
1. Identificar señales de trading basadas en sentiment
2. Comparar la precisión de AV vs FinBERT
3. Detectar cambios significativos en sentiment
4. Generar alertas automáticas

USO:
python manage.py shell < sentiment_analysis.py
"""

from stocks.models import SentimentData
from django.db.models import Avg, Count, Q, Max, Min
from django.utils import timezone
from datetime import timedelta
from collections import defaultdict
import json


class SentimentAnalyzer:
    """Analiza datos de sentiment para generar señales de trading"""
    
    def __init__(self, ticker=None):
        self.ticker = ticker
        
    def get_recent_sentiment(self, hours=24, min_confidence=0.6):
        """
        Obtiene el sentiment agregado reciente para un ticker.
        
        IMPORTANTE: Solo considera noticias de alta confianza para evitar ruido.
        """
        queryset = SentimentData.objects.filter(
            time_published__gte=timezone.now() - timedelta(hours=hours),
            confidence_score__gte=min_confidence
        )
        
        if self.ticker:
            queryset = queryset.filter(ticker=self.ticker)
        
        results = queryset.values('ticker').annotate(
            avg_score=Avg('sentiment_score'),
            count=Count('id'),
            avg_confidence=Avg('confidence_score'),
            avg_relevance=Avg('av_relevance_score'),
            bullish_count=Count('id', filter=Q(sentiment_label__icontains='bull')),
            bearish_count=Count('id', filter=Q(sentiment_label__icontains='bear')),
        ).order_by('-avg_score')
        
        return list(results)
    
    def get_sentiment_trend(self, ticker, periods=4, hours_per_period=6):
        """
        Analiza la tendencia del sentiment en periodos de tiempo.
        
        Útil para detectar:
        - Cambios bruscos (posibles catalizadores)
        - Tendencias sostenidas (momentum)
        - Divergencias (señales contradictorias)
        """
        now = timezone.now()
        trend_data = []
        
        for i in range(periods):
            end_time = now - timedelta(hours=i * hours_per_period)
            start_time = end_time - timedelta(hours=hours_per_period)
            
            period_data = SentimentData.objects.filter(
                ticker=ticker,
                time_published__gte=start_time,
                time_published__lt=end_time,
                confidence_score__gte=0.6
            ).aggregate(
                avg_score=Avg('sentiment_score'),
                count=Count('id'),
                max_relevance=Max('av_relevance_score')
            )
            
            trend_data.append({
                'period': i,
                'start': start_time,
                'end': end_time,
                **period_data
            })
        
        return trend_data
    
    def detect_sentiment_shift(self, ticker, threshold=0.3):
        """
        Detecta cambios significativos en sentiment.
        
        Un cambio de >0.3 en el score promedio en 6 horas puede indicar:
        - Noticias importantes
        - Eventos corporativos
        - Cambios en la percepción del mercado
        """
        trend = self.get_sentiment_trend(ticker, periods=2, hours_per_period=6)
        
        if len(trend) < 2:
            return None
        
        recent = trend[0]['avg_score'] or 0
        previous = trend[1]['avg_score'] or 0
        
        shift = recent - previous
        
        return {
            'ticker': ticker,
            'shift': shift,
            'is_significant': abs(shift) >= threshold,
            'direction': 'bullish' if shift > 0 else 'bearish',
            'recent_score': recent,
            'previous_score': previous,
            'recent_count': trend[0]['count'],
            'previous_count': trend[1]['count']
        }
    
    def compare_sources(self, ticker=None, days=7):
        """
        Compara la precisión de Alpha Vantage vs FinBERT.
        
        CLAVE: Esto te permite decidir en qué fuente confiar más.
        """
        queryset = SentimentData.objects.filter(
            time_published__gte=timezone.now() - timedelta(days=days),
            av_sentiment_label__isnull=False,
            local_sentiment_label__isnull=False
        )
        
        if ticker:
            queryset = queryset.filter(ticker=ticker)
        
        total = queryset.count()
        
        # Comparar labels simplificados
        agreements = 0
        for item in queryset:
            av_simple = self._simplify_label(item.av_sentiment_label)
            local_simple = self._simplify_label(item.local_sentiment_label)
            if av_simple == local_simple:
                agreements += 1
        
        agreement_rate = (agreements / total * 100) if total > 0 else 0
        
        # Estadísticas por fuente
        av_stats = queryset.aggregate(
            avg_score=Avg('av_sentiment_score'),
            avg_relevance=Avg('av_relevance_score')
        )
        
        local_stats = queryset.aggregate(
            avg_score=Avg('local_sentiment_score'),
        )
        
        return {
            'total_compared': total,
            'agreements': agreements,
            'agreement_rate': agreement_rate,
            'alpha_vantage': av_stats,
            'finbert_local': local_stats
        }
    
    def get_trading_signals(self, min_confidence=0.7, min_relevance=0.7, hours=24):
        """
        Genera señales de trading basadas en:
        - Alta confianza en el análisis
        - Alta relevancia de la noticia
        - Sentiment extremo (muy bullish o muy bearish)
        
        REGLAS:
        - Bullish signal: score > 0.5, high confidence, high relevance
        - Bearish signal: score < -0.5, high confidence, high relevance
        """
        recent = SentimentData.objects.filter(
            time_published__gte=timezone.now() - timedelta(hours=hours),
            confidence_score__gte=min_confidence,
            av_relevance_score__gte=min_relevance
        )
        
        signals = defaultdict(lambda: {'bullish': [], 'bearish': [], 'neutral': []})
        
        for item in recent:
            signal_type = None
            if item.sentiment_score > 0.5:
                signal_type = 'bullish'
            elif item.sentiment_score < -0.5:
                signal_type = 'bearish'
            else:
                signal_type = 'neutral'
            
            signals[item.ticker][signal_type].append({
                'title': item.news_title,
                'score': item.sentiment_score,
                'confidence': item.confidence_score,
                'relevance': item.av_relevance_score,
                'source': item.source,
                'time': item.time_published.isoformat(),
                'url': item.url
            })
        
        return dict(signals)
    
    def get_consensus_score(self, ticker, hours=24, min_confidence=0.6):
        """
        Calcula un score de consenso ponderado.
        
        Fórmula:
        Score = Σ(sentiment_score * confidence * relevance) / Σ(confidence * relevance)
        
        Esto da más peso a noticias de alta confianza y relevancia.
        """
        news = SentimentData.objects.filter(
            ticker=ticker,
            time_published__gte=timezone.now() - timedelta(hours=hours),
            confidence_score__gte=min_confidence,
            av_relevance_score__isnull=False
        )
        
        weighted_sum = 0
        weight_sum = 0
        
        for item in news:
            weight = item.confidence_score * (item.av_relevance_score or 0.5)
            weighted_sum += item.sentiment_score * weight
            weight_sum += weight
        
        if weight_sum == 0:
            return None
        
        consensus = weighted_sum / weight_sum
        
        return {
            'ticker': ticker,
            'consensus_score': consensus,
            'news_count': news.count(),
            'interpretation': self._interpret_consensus(consensus)
        }
    
    def _simplify_label(self, label):
        """Simplifica labels a positive/negative/neutral"""
        if not label:
            return None
        label = label.lower()
        if 'bull' in label or 'positive' in label:
            return 'positive'
        elif 'bear' in label or 'negative' in label:
            return 'negative'
        else:
            return 'neutral'
    
    def _interpret_consensus(self, score):
        """Interpreta el score de consenso"""
        if score > 0.5:
            return "Strongly Bullish"
        elif score > 0.2:
            return "Bullish"
        elif score > -0.2:
            return "Neutral"
        elif score > -0.5:
            return "Bearish"
        else:
            return "Strongly Bearish"


# ==========================================
# EJEMPLOS DE USO
# ==========================================

def run_analysis():
    """Ejecuta un análisis completo"""
    
    print("=" * 80)
    print("ANÁLISIS DE SENTIMENT - ÚLTIMAS 24 HORAS")
    print("=" * 80)
    
    analyzer = SentimentAnalyzer()
    
    # 1. Sentiment general por ticker
    print("\n1. SENTIMENT GENERAL (últimas 24hs)")
    print("-" * 80)
    recent = analyzer.get_recent_sentiment(hours=24, min_confidence=0.6)
    for item in recent[:10]:  # Top 10
        print(f"{item['ticker']:6} | Score: {item['avg_score']:+.3f} | "
              f"Count: {item['count']:3} | "
              f"Bullish: {item['bullish_count']:2} | Bearish: {item['bearish_count']:2}")
    
    # 2. Señales de trading
    print("\n2. SEÑALES DE TRADING (alta confianza + relevancia)")
    print("-" * 80)
    signals = analyzer.get_trading_signals(min_confidence=0.7, min_relevance=0.7, hours=24)
    
    for ticker, signal_data in list(signals.items())[:5]:  # Top 5
        bullish = len(signal_data['bullish'])
        bearish = len(signal_data['bearish'])
        
        if bullish > 0 or bearish > 0:
            print(f"\n{ticker}:")
            print(f"  Bullish signals: {bullish}")
            print(f"  Bearish signals: {bearish}")
            
            if bullish > bearish:
                print(f"  → RECOMENDACIÓN: BULLISH")
            elif bearish > bullish:
                print(f"  → RECOMENDACIÓN: BEARISH")
    
    # 3. Detectar cambios significativos
    print("\n3. CAMBIOS SIGNIFICATIVOS EN SENTIMENT")
    print("-" * 80)
    
    # Obtener tickers activos
    active_tickers = SentimentData.objects.filter(
        time_published__gte=timezone.now() - timedelta(hours=12)
    ).values_list('ticker', flat=True).distinct()
    
    for ticker in list(active_tickers)[:10]:
        shift = analyzer.detect_sentiment_shift(ticker, threshold=0.3)
        if shift and shift['is_significant']:
            print(f"{ticker:6} | Cambio: {shift['shift']:+.3f} ({shift['direction']}) | "
                  f"Score actual: {shift['recent_score']:+.3f}")
    
    # 4. Comparación de fuentes
    print("\n4. PRECISIÓN DE FUENTES (últimos 7 días)")
    print("-" * 80)
    comparison = analyzer.compare_sources(days=7)
    print(f"Total comparado: {comparison['total_compared']}")
    print(f"Acuerdos: {comparison['agreements']} ({comparison['agreement_rate']:.1f}%)")
    print(f"Alpha Vantage avg score: {comparison['alpha_vantage']['avg_score']:.3f}")
    print(f"FinBERT avg score: {comparison['finbert_local']['avg_score']:.3f}")
    
    print("\n" + "=" * 80)


# EJECUTAR SI SE CORRE DIRECTAMENTE
if __name__ == "__main__":
    run_analysis()


# ==========================================
# QUERIES ESPECÍFICAS ÚTILES
# ==========================================

"""
# Encontrar tickers con sentiment extremo
extreme_sentiment = SentimentData.objects.filter(
    time_published__gte=timezone.now() - timedelta(hours=24),
    confidence_score__gte=0.7
).filter(
    Q(sentiment_score__gte=0.7) | Q(sentiment_score__lte=-0.7)
).values('ticker').annotate(
    avg_score=Avg('sentiment_score'),
    count=Count('id')
).order_by('-avg_score')

# Noticias con alta relevancia pero sentiments contradictorios
contradictions = SentimentData.objects.filter(
    av_relevance_score__gte=0.7,
    av_sentiment_label__isnull=False,
    local_sentiment_label__isnull=False
).exclude(
    av_sentiment_label__icontains=F('local_sentiment_label')
)

# Alertas de cambios drásticos (más de 0.5 en 6 horas)
# Esto requiere lógica de comparación temporal que puedes implementar
"""