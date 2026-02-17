"""
Custom template tags para análisis de sentiment.

Ubicación: stocks/templatetags/sentiment_filters.py
"""

from django import template

register = template.Library()


@register.filter
def sentiment_color(label):
    """
    Retorna la clase de color Bootstrap según el sentiment.
    
    Uso: {{ noticia.sentiment_label|sentiment_color }}
    """
    if not label:
        return 'secondary'
    
    label = str(label).lower()
    
    if 'bull' in label or 'positive' in label:
        return 'success'
    elif 'bear' in label or 'negative' in label:
        return 'danger'
    else:
        return 'secondary'


@register.filter
def confidence_level(score):
    """
    Retorna un texto descriptivo del nivel de confianza.
    
    Uso: {{ noticia.confidence_score|confidence_level }}
    """
    try:
        score = float(score)
        if score >= 0.8:
            return 'Muy Alta'
        elif score >= 0.7:
            return 'Alta'
        elif score >= 0.5:
            return 'Media'
        elif score >= 0.3:
            return 'Baja'
        else:
            return 'Muy Baja'
    except:
        return 'N/A'


@register.filter
def relevance_level(score):
    """
    Retorna un texto descriptivo del nivel de relevancia.
    
    Uso: {{ noticia.av_relevance_score|relevance_level }}
    """
    try:
        score = float(score)
        if score >= 0.8:
            return 'Crítica'
        elif score >= 0.6:
            return 'Alta'
        elif score >= 0.4:
            return 'Media'
        elif score >= 0.2:
            return 'Baja'
        else:
            return 'Irrelevante'
    except:
        return 'N/A'


@register.filter
def consensus_interpretation(score):
    """
    Interpreta el score de consenso.
    
    Uso: {{ consensus.score|consensus_interpretation }}
    """
    try:
        score = float(score)
        if score > 0.5:
            return "🚀 Strongly Bullish"
        elif score > 0.2:
            return "📈 Bullish"
        elif score > -0.2:
            return "➡️ Neutral"
        elif score > -0.5:
            return "📉 Bearish"
        else:
            return "🔴 Strongly Bearish"
    except:
        return "❓ Unknown"


@register.filter
def percentage(value, total):
    """
    Calcula porcentaje de forma segura.
    
    Uso: {{ count|percentage:total }}
    """
    try:
        value = float(value)
        total = float(total)
        if total == 0:
            return 0
        return (value / total) * 100
    except:
        return 0


@register.filter
def trading_signal_icon(action):
    """
    Retorna el ícono apropiado para la señal de trading.
    
    Uso: {{ trading_signal.action|trading_signal_icon }}
    """
    action = str(action).upper()
    
    if action == 'BUY':
        return '📈'
    elif action == 'SELL':
        return '📉'
    else:
        return '⏸️'


@register.filter
def trading_signal_color(action):
    """
    Retorna el color apropiado para la señal de trading.
    
    Uso: {{ trading_signal.action|trading_signal_color }}
    """
    action = str(action).upper()
    
    if action == 'BUY':
        return 'success'
    elif action == 'SELL':
        return 'danger'
    else:
        return 'secondary'


@register.filter
def source_badge_color(source):
    """
    Retorna color distintivo por fuente.
    
    Uso: {{ noticia.source|source_badge_color }}
    """
    source = str(source).lower()
    
    if 'alphavantage' in source:
        return 'primary'
    elif 'finnhub' in source:
        return 'info'
    elif 'finbert' in source:
        return 'warning'
    else:
        return 'secondary'


@register.filter
def analysis_source_icon(source):
    """
    Retorna ícono según la fuente del análisis.
    
    Uso: {{ noticia.analysis_source|analysis_source_icon }}
    """
    source = str(source).lower()
    
    if 'alphavantage' in source:
        return '🌐'
    elif 'finbert' in source:
        return '🤖'
    else:
        return '📊'


@register.filter
def time_ago(datetime_obj):
    """
    Muestra hace cuánto fue publicada la noticia.
    
    Uso: {{ noticia.time_published|time_ago }}
    """
    from django.utils import timezone
    from datetime import timedelta
    
    if not datetime_obj:
        return 'N/A'
    
    now = timezone.now()
    diff = now - datetime_obj
    
    if diff < timedelta(hours=1):
        minutes = int(diff.total_seconds() / 60)
        return f'Hace {minutes}m'
    elif diff < timedelta(days=1):
        hours = int(diff.total_seconds() / 3600)
        return f'Hace {hours}h'
    elif diff < timedelta(days=7):
        days = diff.days
        return f'Hace {days}d'
    else:
        return datetime_obj.strftime('%d/%m/%y')


@register.filter
def is_fresh_news(datetime_obj, hours=6):
    """
    Determina si una noticia es reciente.
    
    Uso: {% if noticia.time_published|is_fresh_news:6 %}
    """
    from django.utils import timezone
    from datetime import timedelta
    
    if not datetime_obj:
        return False
    
    cutoff = timezone.now() - timedelta(hours=hours)
    return datetime_obj >= cutoff


@register.filter
def sentiment_emoji(label):
    """
    Retorna emoji según sentiment.
    
    Uso: {{ noticia.sentiment_label|sentiment_emoji }}
    """
    if not label:
        return '❓'
    
    label = str(label).lower()
    
    if 'bull' in label or 'positive' in label:
        if 'strong' in label or 'very' in label:
            return '🚀'
        return '✅'
    elif 'bear' in label or 'negative' in label:
        if 'strong' in label or 'very' in label:
            return '🔴'
        return '❌'
    else:
        return '➖'


@register.filter
def quality_score(news_obj):
    """
    Calcula un score de calidad general de la noticia.
    
    Uso: {{ noticia|quality_score }}
    """
    try:
        confidence = float(news_obj.confidence_score or 0)
        relevance = float(news_obj.av_relevance_score or 0)
        
        # Promedio ponderado: 60% confianza, 40% relevancia
        quality = (confidence * 0.6) + (relevance * 0.4)
        
        return quality
    except:
        return 0


@register.filter
def is_high_quality(news_obj):
    """
    Determina si es una noticia de alta calidad.
    
    Uso: {% if noticia|is_high_quality %}
    """
    try:
        confidence = float(news_obj.confidence_score or 0)
        relevance = float(news_obj.av_relevance_score or 0)
        
        return confidence >= 0.7 and relevance >= 0.6
    except:
        return False


@register.simple_tag
def sentiment_trend_arrow(current, previous):
    """
    Muestra flecha de tendencia entre dos valores.
    
    Uso: {% sentiment_trend_arrow recent_score previous_score %}
    """
    try:
        current = float(current)
        previous = float(previous)
        
        diff = current - previous
        
        if diff > 0.1:
            return '⬆️ Mejorando'
        elif diff < -0.1:
            return '⬇️ Empeorando'
        else:
            return '➡️ Estable'
    except:
        return '❓'


@register.filter
def agreement_badge(agreement_rate):
    """
    Badge de acuerdo entre fuentes.
    
    Uso: {{ source_agreement.rate|agreement_badge }}
    """
    try:
        rate = float(agreement_rate)
        
        if rate >= 80:
            return 'success'
        elif rate >= 60:
            return 'warning'
        else:
            return 'danger'
    except:
        return 'secondary'


@register.filter
def multiply_safe(value, arg):
    """
    Multiplicación segura para templates.
    
    Uso: {{ score|multiply_safe:100 }}
    """
    try:
        return float(value) * float(arg)
    except:
        return 0
