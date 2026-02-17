from django import template
from django.utils.safestring import mark_safe
from stocks.models import AnalystData, SentimentData, Combinacion
from datetime import datetime
import math
import logging

from django.core.management.color import color_style
from io import StringIO

# Simular una salida con estilo
style = color_style()
buffer = StringIO()

register = template.Library()

# Filtros existentes
@register.filter
def sub(value, arg): return value - arg

@register.filter
def div(value, arg): return value / arg if arg != 0 else 0

@register.filter
def mul(value, arg):
    """Multiplica value * arg"""
    try:
        return float(value) * float(arg)
    except (ValueError, TypeError):
        return 0

# Nuevos filtros financieros
@register.filter
def financial_ratio(value):
    """Formatea ratios financieros con 2 decimales: 12.34"""
    try:
        return f"{float(value):.2f}" if value is not None else "-"
    except:
        return value

@register.filter
def trend_icon(value):
    """Muestra icono de tendencia según valor positivo/negativo"""
    if value > 0:
        return mark_safe('<i class="bi bi-arrow-up-circle text-success"></i>')
    elif value < 0:
        return mark_safe('<i class="bi bi-arrow-down-circle text-danger"></i>')
    return ''

@register.filter
def volatility_color(value, threshold=0.05):
    """Colorea texto según volatilidad: >5% rojo, <5% verde"""
    try:
        if abs(value) > threshold:
            return 'text-danger'
        return 'text-success'
    except:
        return ''

@register.filter
def market_cap(value):
    """Formatea capitalización de mercado: 1.23B, 4.56M"""
    if not value: return "-"
    value = float(value)
    if value >= 1_000_000_000_000:
        return f"${value/1_000_000_000_000:.2f}T"
    elif value >= 1_000_000_000:
        return f"${value/1_000_000_000:.2f}B"
    elif value >= 1_000_000:
        return f"${value/1_000_000:.2f}M"
    return f"${value:,.2f}"

@register.filter
def annualized_return(initial, final, years):
    """Calcula retorno anualizado: (final/initial)^(1/years) - 1"""
    try:
        if initial == 0: return "0%"
        rate = (float(final) / float(initial)) ** (1/float(years)) - 1
        return f"{rate:.2%}"
    except:
        return "N/A"

@register.filter
def percentage_change(initial, final):
    """Cambio porcentual entre dos valores"""
    try:
        if initial == 0: return "∞"
        change = ((final - initial) / initial) * 100
        return f"{change:+.2f}%"
    except:
        return "N/A"
    
@register.filter
def currency(value):
    return f"${value:,.2f}" if value else "N/A"

@register.filter(name='calc_prom_sentiment')
def calc_prom_sentiment(sentiments):
    """Calcula el promedio de sentimientos"""
    if not sentiments:
        return 0
    total = (int(sentiments)+1)/2
    return total

@register.filter(name='get_latest_analyst')
def get_latest_analyst(symbol):
    """Obtiene el último AnalystData para un símbolo"""
    data = AnalystData.objects.filter(symbol=symbol).order_by('-last_updated').first()
    #data_combinacion = Combinacion.objects.filter(symbol=symbol).first()
    data_combinacion = None
    
    # Escribir en el buffer con estilo
    #buffer.write(style.ERROR("Error en api_response\n"))
    #buffer.write(style.SUCCESS(f"{symbol} - {data_combinacion.rel_sent_score}\n"))

    # Obtener el resultado
    #print(buffer.getvalue())  # Output: Mensaje en rojo (si el terminal soporta colores)

    if data:
        data.price_change_percentage = ((data.analyst_target_price / data.current_price) - 1) * 100
        if data_combinacion:
            data.total_relevance = data_combinacion.total_relevance + 0 * data_combinacion.global_weight_sentiment
            data.overall_sentiment_index = data_combinacion.overall_sentiment_index
        else:
            data.total_relevance = 0
            data.overall_sentiment_index = 0
    return data

@register.filter(name='get_latest_sentiment')
def get_latest_sentiment(symbol):
    """Obtiene el último SentimentData para un símbolo"""
    return SentimentData.objects.filter(ticker=symbol).order_by('-time_published').first()

@register.filter(name='format_currency')
def format_currency(value):
    """Formatea un número como moneda"""
    return f"${value:,.2f}" if value else "N/A"

@register.filter(name='get_latest')
def get_latest(model_class, arg):
    """Obtiene el último registro para un símbolo usando el manager del modelo"""
    print("model_class ===>", model_class)
    symbol, objeto = arg.split(",")
    if objeto == "AnalystData":
        objeto = AnalystData
    elif objeto == "SentimentData":
        objeto = SentimentData
    
    return objeto.objects.filter(symbol=symbol).order_by('-time_published').first()

@register.filter(name="format_date")
def format_date(date_value, format_output):
    if not date_value:  # Si es None o cadena vacía
        return ""
    
    try:
        # Si ya es un objeto datetime, formatea directamente
        if isinstance(date_value, datetime):
            return date_value.strftime(format_output)
        
        # Si es una cadena, intenta parsearla
        elif isinstance(date_value, str):
            # Intenta con formato ISO (incluye timezone y microsegundos)
            date_obj = datetime.fromisoformat(date_value)
            return date_obj.strftime(format_output)
        
        # Otros tipos (ej: date)
        else:
            return date_value.strftime(format_output)
            
    except (ValueError, TypeError, AttributeError) as e:
        logging.warning(f"Error formateando fecha: {e}")
        return str(date_value)  # Devuelve el valor original como string