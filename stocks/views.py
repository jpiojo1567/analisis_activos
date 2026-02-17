# stocks/views.py
from django.shortcuts import render, redirect
from django.contrib import messages
from django.conf import settings
from django.db.models import FloatField, Value, Avg, Sum, Count, DateTimeField, Q, Max, Min
from django.db.models.functions import Cast, Coalesce
from django.core.cache import cache
from django.core.files.storage import default_storage
from datetime import timedelta
from django.utils import timezone
from django.shortcuts import render, get_object_or_404
from django.utils import timezone

from collections import defaultdict

from pprint import pprint
from .models import AnalystData, SentimentData, Combinacion, Simbolos
from .management.commands.fetch_data import Command
from stocks.services.services import (
    process_alpha_vantage_response,
    calculate_weighted_sentiment,
    get_latest_analyst_data,
    save_sentiments,
    get_ai_sentiment
)
import json
import ast


def home_view(request):
    symbols = cache.get('filtered_symbols')
    # 1. Definimos la función de filtrado para usarla en ambos casos (GET y POST)
    def get_filtered_symbols():
        return list (
            Simbolos.objects
            .values_list('symbol', flat=True)
            .distinct()
        )
    
        # 2. Ahora extraemos solo los nombres de los tickers de ese resultado
        #return [item['ticker'] for item in querySet]

    if not symbols:
        # Ejecuta la query pesada solo si no está en cache
        symbols = get_filtered_symbols() 
        cache.set('filtered_symbols', symbols, 3600) # Guarda por 5 min

    if request.method == 'POST':
        incluir_Y = 'check_Y' in request.POST
        incluir_AV = 'check_AV' in request.POST
        symbol_input = request.POST.get('symbol', '').upper().strip()

        # Determinamos qué símbolos mandar al Command
        if symbol_input:
            symbols_to_fetch = symbol_input
        else:
            symbols_to_fetch = ','.join(symbols) if symbols else ""

        if symbols_to_fetch:
            # Ejecuta el comando (descarga noticias + analiza con IA)
            Command().handle(symbols=symbols_to_fetch, incluir_Y=incluir_Y, incluir_AV=incluir_AV)
            
            # RE-FILTRAR: Ahora que el comando terminó, volvemos a pedir los símbolos.
            # Así, si buscaste uno nuevo (ej: NVDA), ahora que tiene sentimientos, aparecerá.
            symbols = get_filtered_symbols()

    context = {
        'symbols': symbols
    }
    return render(request, 'stocks/home.html', context)



def symbol_detail_view(request, symbol):
    """
    Vista mejorada del detalle de un símbolo con análisis de sentiment multi-fuente.
    
    Incluye:
    - Consenso de sentiment ponderado
    - Distribución de noticias por sentiment
    - Señales de trading basadas en IA
    - Comparación de fuentes (Alpha Vantage vs FinBERT)
    - Detección de cambios significativos
    """
    
    # Datos tradicionales de analistas
    analyst_data = get_object_or_404(AnalystData, symbol=symbol)
    
    # Calcular variación a target
    try:
        current = float(analyst_data.current_price)
        target = float(analyst_data.analyst_target_price)
        variacion_a_target = ((target - current) / current) * 100
    except:
        variacion_a_target = 0
    
    # ============================================================
    # ANÁLISIS DE SENTIMENT (ÚLTIMAS 48 HORAS)
    # ============================================================
    
    hours_window = 48
    min_confidence = 0.5  # Umbral mínimo de confianza
    
    cutoff_time = timezone.now() - timedelta(hours=hours_window)
    
    # Obtener todas las noticias recientes
    all_news = SentimentData.objects.filter(
        ticker=symbol,
        time_published__gte=cutoff_time
    ).order_by('-time_published')
    
    # Noticias de calidad (alta confianza)
    quality_news = all_news.filter(
        confidence_score__gte=min_confidence,
        av_relevance_score__isnull=False
    )
    
    # ============================================================
    # 1. CONSENSO PONDERADO
    # ============================================================
    
    consensus = calculate_weighted_consensus(quality_news)
    
    # ============================================================
    # 2. DISTRIBUCIÓN DE SENTIMENT
    # ============================================================
    
    distribution = calculate_sentiment_distribution(quality_news)
    
    # ============================================================
    # 3. SEÑAL DE TRADING
    # ============================================================
    
    trading_signal = generate_trading_signal(
        consensus,
        distribution,
        quality_news
    )
    
    # ============================================================
    # 4. ACUERDO ENTRE FUENTES
    # ============================================================
    
    source_agreement = calculate_source_agreement(quality_news)
    
    # ============================================================
    # 5. DETECCIÓN DE CAMBIOS
    # ============================================================
    
    sentiment_shift = detect_sentiment_shift(symbol, hours=6)
    
    # ============================================================
    # 6. PREPARAR DATA PARA PERIODOS (TU CÓDIGO ORIGINAL)
    # ============================================================
    
    data_periodos = prepare_period_data(analyst_data)
    
    # ============================================================
    # CONTEXTO PARA EL TEMPLATE
    # ============================================================
    
    context = {
        # Datos tradicionales
        'symbol': symbol,
        'analyst_data': analyst_data,
        'variacion_a_target': variacion_a_target,
        'data_periodos': data_periodos,
        'infoSimbolo': f"NASDAQ:{symbol}",  # Ajustar según mercado
        
        # Análisis de sentiment
        'consensus': consensus,
        'sentiment_distribution': distribution,
        'trading_signal': trading_signal,
        'source_agreement': source_agreement,
        'sentiment_shift': sentiment_shift,
        
        # Noticias
        'news_items': all_news[:50],  # Últimas 50 noticias
        
        # Métricas legacy (si las usás)
        'metrics': {
            'bullish_relevance': distribution['bullish_weighted'],
            'neutral_relevance': distribution['neutral_weighted'],
            'bearish_relevance': distribution['bearish_weighted'],
            'total_relevance': distribution['total_weighted'],
            'positive_news': distribution['bullish_count'],
            'negative_news': distribution['bearish_count'],
        },
        
        # Veredicto legacy
        'ai_verdict': consensus['interpretation'].upper(),
    }
    
    return render(request, 'stocks/symbol_detail_improved.html', context)


# ================================================================
# FUNCIONES AUXILIARES
# ================================================================

def calculate_weighted_consensus(news_queryset):
    """
    Calcula el score de consenso ponderado por confianza y relevancia.
    
    Formula:
    Score = Σ(sentiment_score * confidence * relevance) / Σ(confidence * relevance)
    """
    weighted_sum = 0
    weight_sum = 0
    confidence_sum = 0
    relevance_sum = 0
    count = 0
    
    for news in news_queryset:
        # Peso = confianza * relevancia
        weight = news.confidence_score * (news.av_relevance_score or 0.5)
        
        weighted_sum += news.sentiment_score * weight
        weight_sum += weight
        confidence_sum += news.confidence_score
        relevance_sum += (news.av_relevance_score or 0)
        count += 1
    
    if weight_sum == 0 or count == 0:
        return {
            'score': 0,
            'interpretation': 'INSUFFICIENT_DATA',
            'news_count': 0,
            'avg_confidence': 0,
            'avg_relevance': 0
        }
    
    consensus_score = weighted_sum / weight_sum
    avg_confidence = confidence_sum / count
    avg_relevance = relevance_sum / count
    
    # Interpretar el score
    if consensus_score > 0.5:
        interpretation = "Strongly Bullish"
    elif consensus_score > 0.2:
        interpretation = "Bullish"
    elif consensus_score > -0.2:
        interpretation = "Neutral"
    elif consensus_score > -0.5:
        interpretation = "Bearish"
    else:
        interpretation = "Strongly Bearish"
    
    return {
        'score': consensus_score,
        'interpretation': interpretation,
        'news_count': count,
        'avg_confidence': avg_confidence,
        'avg_relevance': avg_relevance
    }


def calculate_sentiment_distribution(news_queryset):
    """
    Calcula la distribución de noticias por sentiment.
    """
    total = news_queryset.count()
    
    if total == 0:
        return {
            'bullish_count': 0,
            'neutral_count': 0,
            'bearish_count': 0,
            'bullish_pct': 0,
            'neutral_pct': 0,
            'bearish_pct': 0,
            'bullish_weighted': 0,
            'neutral_weighted': 0,
            'bearish_weighted': 0,
            'total_weighted': 0
        }
    
    bullish_count = 0
    neutral_count = 0
    bearish_count = 0
    
    bullish_weighted = 0
    neutral_weighted = 0
    bearish_weighted = 0
    
    for news in news_queryset:
        label = news.sentiment_label.lower()
        weight = news.confidence_score * (news.av_relevance_score or 0.5)
        
        if 'bull' in label or 'positive' in label:
            bullish_count += 1
            bullish_weighted += weight
        elif 'bear' in label or 'negative' in label:
            bearish_count += 1
            bearish_weighted += weight
        else:
            neutral_count += 1
            neutral_weighted += weight
    
    total_weighted = bullish_weighted + neutral_weighted + bearish_weighted
    
    return {
        'bullish_count': bullish_count,
        'neutral_count': neutral_count,
        'bearish_count': bearish_count,
        'bullish_pct': (bullish_count / total * 100) if total > 0 else 0,
        'neutral_pct': (neutral_count / total * 100) if total > 0 else 0,
        'bearish_pct': (bearish_count / total * 100) if total > 0 else 0,
        'bullish_weighted': bullish_weighted,
        'neutral_weighted': neutral_weighted,
        'bearish_weighted': bearish_weighted,
        'total_weighted': total_weighted
    }


def generate_trading_signal(consensus, distribution, news_queryset):
    """
    Genera una señal de trading basada en múltiples factores.
    
    Reglas:
    1. Consenso fuerte (>0.5 o <-0.5) + alta calidad = señal fuerte
    2. Consenso moderado + fuentes coinciden = señal moderada
    3. Datos insuficientes o contradictorios = HOLD
    """
    score = consensus['score']
    news_count = consensus['news_count']
    avg_confidence = consensus['avg_confidence']
    
    # Contar noticias de alta calidad
    high_quality = news_queryset.filter(
        confidence_score__gte=0.7,
        av_relevance_score__gte=0.6
    ).count()
    
    high_relevance = news_queryset.filter(
        av_relevance_score__gte=0.7
    ).count()
    
    # Decisión
    action = "HOLD"
    reason = ""
    
    if news_count < 3:
        action = "HOLD"
        reason = "Datos insuficientes (menos de 3 noticias)"
    
    elif score > 0.5 and high_quality >= 2:
        action = "BUY"
        reason = f"Consenso fuertemente bullish ({score:.3f}) con {high_quality} noticias de alta calidad"
    
    elif score > 0.2 and high_quality >= 3:
        action = "BUY"
        reason = f"Consenso bullish ({score:.3f}) respaldado por múltiples fuentes"
    
    elif score < -0.5 and high_quality >= 2:
        action = "SELL"
        reason = f"Consenso fuertemente bearish ({score:.3f}) con {high_quality} noticias de alta calidad"
    
    elif score < -0.2 and high_quality >= 3:
        action = "SELL"
        reason = f"Consenso bearish ({score:.3f}) respaldado por múltiples fuentes"
    
    else:
        action = "HOLD"
        reason = f"Señal no concluyente (score: {score:.3f}, calidad: {high_quality}/{news_count})"
    
    return {
        'action': action,
        'reason': reason,
        'high_quality_news': high_quality >= 2,
        'high_quality_count': high_quality,
        'high_relevance': high_relevance >= 2,
        'high_relevance_count': high_relevance,
        'sources_agree': avg_confidence > 0.65,
        'recent_shift': False  # Se actualiza en detect_sentiment_shift
    }


def calculate_source_agreement(news_queryset):
    """
    Calcula qué porcentaje de veces Alpha Vantage y FinBERT coinciden.
    """
    comparable = news_queryset.filter(
        av_sentiment_label__isnull=False,
        local_sentiment_label__isnull=False
    )
    
    total = comparable.count()
    
    if total == 0:
        return {
            'rate': 0,
            'agreements': 0,
            'total': 0
        }
    
    agreements = 0
    
    for news in comparable:
        av_simple = simplify_sentiment_label(news.av_sentiment_label)
        local_simple = simplify_sentiment_label(news.local_sentiment_label)
        
        if av_simple == local_simple:
            agreements += 1
    
    rate = (agreements / total * 100) if total > 0 else 0
    
    return {
        'rate': rate,
        'agreements': agreements,
        'total': total
    }


def simplify_sentiment_label(label):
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


def detect_sentiment_shift(ticker, hours=6):
    """
    Detecta cambios significativos en sentiment.
    """
    now = timezone.now()
    
    # Período reciente (últimas 6 horas)
    recent_start = now - timedelta(hours=hours)
    recent_news = SentimentData.objects.filter(
        ticker=ticker,
        time_published__gte=recent_start,
        confidence_score__gte=0.5
    )
    
    # Período anterior (6 horas anteriores)
    previous_start = recent_start - timedelta(hours=hours)
    previous_news = SentimentData.objects.filter(
        ticker=ticker,
        time_published__gte=previous_start,
        time_published__lt=recent_start,
        confidence_score__gte=0.5
    )
    
    recent_avg = recent_news.aggregate(avg=Avg('sentiment_score'))['avg'] or 0
    previous_avg = previous_news.aggregate(avg=Avg('sentiment_score'))['avg'] or 0
    
    shift = recent_avg - previous_avg
    
    return {
        'is_significant': abs(shift) >= 0.3,
        'shift': shift,
        'direction': 'bullish' if shift > 0 else 'bearish',
        'recent_score': recent_avg,
        'previous_score': previous_avg,
        'recent_count': recent_news.count(),
        'previous_count': previous_news.count(),
        'hours': hours
    }


def prepare_period_data(analyst_data):
    """
    Prepara los datos de períodos (tu código original).
    """
    data_periodos = []
    
    # Procesar periodo_0 a periodo_3
    for i in range(4):
        period_attr = f'periodo_{i}'
        periodo = getattr(analyst_data, period_attr, None)
        
        if periodo and isinstance(periodo, list) and len(periodo) > 0:
            period_data = periodo[0]
            
            # Calcular totales
            total = sum([
                period_data.get('strongBuy', 0),
                period_data.get('buy', 0),
                period_data.get('hold', 0),
                period_data.get('sell', 0),
                period_data.get('strongSell', 0)
            ])
            
            if total > 0:
                data_periodos.append({
                    'period': period_data.get('period', f'Período {i}'),
                    'strongBuy': period_data.get('strongBuy', 0),
                    'buy': period_data.get('buy', 0),
                    'hold': period_data.get('hold', 0),
                    'sell': period_data.get('sell', 0),
                    'strongSell': period_data.get('strongSell', 0),
                    'strongBuy_pct': (period_data.get('strongBuy', 0) / total * 100),
                    'buy_pct': (period_data.get('buy', 0) / total * 100),
                    'hold_pct': (period_data.get('hold', 0) / total * 100),
                    'sell_pct': (period_data.get('sell', 0) / total * 100),
                    'strongSell_pct': (period_data.get('strongSell', 0) / total * 100),
                })
    
    return data_periodos


def stock_analysis(request, symbol):
    context = {}
    try:
        # Obtener datos de sentimiento
        #oCommand = Command()
        #raw_data = oCommand.fetch_alpha_vantage_news(symbol)

       
        seis_meses_atras = timezone.now() - timedelta(days=180)
        #processed_data = SentimentData.objects.filter(ticker=symbol).order_by('-time_published')
        # 2. Aplicamos el filtro usando __gte (Greater Than or Equal)
        processed_data = SentimentData.objects.filter(
            ticker=symbol,
            time_published__gte=seis_meses_atras  # Solo lo que sea igual o más reciente que esa fecha
        ).annotate(fecha_real=Cast('time_published', DateTimeField())) \
        .order_by('-fecha_real')

        analyst_data = AnalystData.objects.filter(symbol=symbol).order_by('-last_updated').first()


        # Calcular métricas
        #sentiment_metrics = calculate_weighted_sentiment(processed_data)
        #metrics = Combinacion.objects.filter(symbol=symbol).first()
        metrics = None
        data_periodos = chart_periodos(symbol)

        # Obtener datos de analistas
        current_data = get_latest_analyst_data(symbol)
        print("CD ===>", current_data)
        if current_data:
            analyst_data.current_price = current_data['current_price']
            analyst_data.previous_close = current_data['previous_close']
        if metrics:
            metrics.total_relevance = metrics.bearish_relevance + metrics.bullish_relevance + metrics.neutral_relevance

        variacion_a_target = ((analyst_data.analyst_target_price / analyst_data.current_price)-1)*100
        mercado = analyst_data.mercado
        if mercado in ['NASDAQGS','NASDAQCM','NASDAQGM','NASDAQGS']:
            mercado = 'NASDAQ'

        ## analyst_data no trae noticias 
        ## processed_dta si trae noticias

        infoSimbolo = f"{mercado}:{analyst_data.symbol.upper()}"
        context = {
            'symbol': symbol,
            'infoSimbolo': infoSimbolo,
            'analyst_data': analyst_data,
            'current_data': current_data,
            'metrics': metrics,
            'news_items': processed_data,
            'variacion_a_target': variacion_a_target,
            'data_periodos': data_periodos
        }
        

        
        """
        esto no es necesario porque ya viene con valores de la db
        score_acumulado = 0
        noticias_con_ia = [] # Lista nueva para guardar diccionarios
        for noticia in noticias_db: 
            # Usamos nuestra nueva IA para auditar la noticia
            analisis_ia = get_ai_sentiment(noticia.news_title)  
            # Creamos un objeto híbrido (diccionario) con la data de la DB + la IA
            item_noticia = {
                'news_title': noticia.news_title,
                'time_published': noticia.time_published,
                'url': noticia.url,
                'ai_label': analisis_ia['label'],
                'ai_score': round(analisis_ia['score'] * 100, 1)
            }
            
            noticias_con_ia.append(item_noticia)
            
            # Lógica de peso para el veredicto final
            if item_noticia['ai_label'] == 'positive': score_acumulado += 1
            elif item_noticia['ai_label'] == 'negative': score_acumulado -= 1
        """

        # Veredicto de Consenso (IA + Alpha Vantage)
        #context['ai_verdict'] = "BULLISH" if score_acumulado > 2 else ("BEARISH" if score_acumulado < -2 else "NEUTRAL")
        #context['news_items'] = noticias_db


    except Exception as e:
        messages.error(request, f"Error stock_analysis: {str(e)}")
        return redirect('home')


    return render(request, f'stocks/analisis.html', context)

def stock_detail(request, symbol):
    # Obtener el parámetro de filtro
    sentiment_filter = request.GET.get('sentiment', '').lower()
    
    try:
        # Obtener datos históricos
        analyst_data = AnalystData.objects.filter(symbol=symbol).order_by('-last_updated')
        #analyst_data = analyst_data[:50]
        
        # Obtener últimos sentimientos
        sentiments = SentimentData.objects.filter(ticker=symbol).order_by('-relevance_score')

        bullish_count = sentiments.filter(sentiment_label='Bullish').count()
        bearish_count = sentiments.filter(sentiment_label='Bearish').count()
        somewhat_Bullish_count = sentiments.filter(sentiment_label='Somewhat-Bullish').count()
        somewhat_Bearish_count = sentiments.filter(sentiment_label='Somewhat-Bearish').count()

        average_sentiment = SentimentData.objects.filter(ticker=symbol).aggregate(
            avg=Avg('sentiment_score')
        )

        """
        total_relevance = Combinacion.objects.filter(ticker=symbol).aggregate(
            total=Sum('relevance_score')
        )
        """
        total_relevance = Combinacion.objects.filter(ticker=symbol).values_list('total_relevance', flat=True).first()
        print("Total relevance for", symbol, ":", total_relevance['total'])
        #'combined_score': sentiments.relevance_score * sentiments.sentiment_score,
        context = {
            'symbol': symbol,
            'analyst_history': analyst_data,
            'sentiments': sentiments,
            'super_bullish_count': somewhat_Bullish_count,
            'bullish_count': bullish_count,
            'super_bearish_count': somewhat_Bearish_count,
            'bearish_count': bearish_count,
            'current_filter': sentiment_filter if sentiment_filter in ['bullish', 'bearish'] else None,
            'avg_sentiment': average_sentiment['avg'],
            'total_relevance': total_relevance
        }
        
    except Exception as e:
        messages.error(request, f"Error al obtener detalles: {str(e)}")
        return redirect('home')
    
    return render(request, 'stocks/stock_detail.html', context)

def compara_competidores():
    competitors = ['AAPL', 'MSFT', 'GOOGL']
    competitor_data = {}
    for ticker in competitors:
        avg_sentiment = SentimentData.objects.filter(ticker=ticker).aggregate(
            avg_sentiment=Avg('ticker_sentiment_score')
        )['avg_sentiment']
        total_relevance = SentimentData.objects.filter(ticker=ticker).aggregate(
            total_relevance=Sum('relevance_score')
        )['total_relevance']
        competitor_data[ticker] = {
            'avg_sentiment': avg_sentiment,
            'total_relevance': total_relevance
        }
    print("Competitor analysis:", competitor_data)


def upload_file(request):
    """
    if request.method == 'POST' and request.FILES['file']:
        uploaded_file = request.FILES['file']
        file_path = default_storage.save(uploaded_file.name, uploaded_file)
        return render(request, 'home.html', {'file_path': file_path})
    return render(request, 'upload.html')
    """

    if request.method == 'POST' and request.FILES.get('file'):
        next_url = request.POST.get('next', '/')  # Obtiene la URL de redirección

        symbols = list(Simbolos.objects.values_list('symbol', flat=True))
        uploaded_file = request.FILES['file']

        # Verifica que el archivo sea un JSON
        if not uploaded_file.name.endswith('.json'):
            messages.error(request, "El archivo debe ser un archivo JSON.")
            context = {
                "symbols": symbols,
                "error_message": "El archivo debe ser un archivo JSON."
            }    
            return render(request, 'stocks/home.html', context)


        # Procesa el archivo JSON
        try:
            decoded_file = uploaded_file.read().decode('utf-8')
            data = json.loads(decoded_file)

            
            rta = save_sentiments(data.get('feed', []))
            if rta:
                messages.success(request, "Datos cargados exitosamente.")  # Mensaje de éxito
                #return redirect('home', {"success_message": "Datos subidos y almacenados correctamente"})  # Redirige a la página principal
                context = {
                    "symbols": symbols,
                    "success_message": "Datos subidos y almacenados correctamente"
                }
                if next_url:
                    return redirect(next_url, context)

        except Exception as e:
            messages.error(request, f"Error al procesar el archivo: {str(e)}")
            #return redirect('home', {'error_message': str(e)})
            context = {
                "symbols": symbols,
                "error_message": f"Error al procesar el archivo: {str(e)}"
            }
        
        # Redirige a la página desde donde se hizo clic en "Subir"
        
        

        return render(request, 'stocks/home.html', context)


def uploaded_files(request):
    return render(request, 'stocks/uploaded_files.html')


# chart view
def calculate_percentages(data):
    for item in data:
        print("item", item)
        period = item
        # Calcular el total excluyendo el campo 'period'
        total = sum(value for key, value in period.items() if key != 'period')

        period["strongBuy_pct"] = (period["strongBuy"] / total) * 100
        period["buy_pct"] = (period["buy"] / total) * 100
        period["hold_pct"] = (period["hold"] / total) * 100
        period["sell_pct"] = (period["sell"] / total) * 100
        period["strongSell_pct"] = (period["strongSell"] / total) * 100
    return data

def chart_periodos(symbol):
    analyst_data = AnalystData.objects.filter(symbol=symbol).first()

    # Convertir a lista de diccionarios
    # analyst_data = json.loads()
    
    # Convertir todas las cadenas a listas de diccionarios
    #datos_convertidos = [ast.literal_eval(cadena) for cadena in cadenas]

    # analyst_data.periodo_0 es un str
    # analyst_data.periodo_0[1:-1])  elimina los corchetes
    # ast.literal_eval(analyst_data.periodo_0[1:-1])  convierte la cadena en un diccionario
    #print(json.loads(ast.literal_eval(analyst_data.periodo_0[1:-1])))


    # Definir un valor predeterminado para los datos procesados
    """
    default_processed_data = [
        {
            "symbol": "",
            "period_0": 0.0,
            "period_1": 0.0,
            "period_2": 0.0,
            "period_3": 0.0,
            "strongBuy_pct": 0.0,
            "buy_pct": 0.0,
            "hold_pct": 0.0,
            "sell_pct": 0.0,
            "strongSell_pct": 0.0
        }
    ]
    """

    print("==== ad", analyst_data.periodo_0)
    # Si no hay datos de analista, devolver los valores predeterminados


    processed_data = None
    if analyst_data.periodo_0:
        periodo_0 = ast.literal_eval(analyst_data.periodo_0[1:-1])
        periodo_1 = ast.literal_eval(analyst_data.periodo_1[1:-1])
        periodo_2 = ast.literal_eval(analyst_data.periodo_2[1:-1])
        periodo_3 = ast.literal_eval(analyst_data.periodo_3[1:-1])
        # este orden provoca que se vea en el gráfico mas a la derecha el periodo_3
        raw_data = [
            periodo_3,
            periodo_2,
            periodo_1,
            periodo_0
        ]
        processed_data = calculate_percentages(raw_data)
    return processed_data
# fin chart view


# views.py
import plotly.graph_objects as go

def plotly_chart_view(request):
    periods = ["0m", "-1m", "-2m", "-3m"]
    strong_buy = [7, 8, 8, 8]
    buy = [21, 21, 24, 24]
    hold = [14, 13, 12, 12]
    sell = [2, 2, 1, 1]
    strong_sell = [2, 2, 2, 2]

    fig = go.Figure(data=[
        go.Bar(name='Strong Buy', x=periods, y=strong_buy, marker_color='rgba(0, 128, 0, 0.6)'),
        go.Bar(name='Buy', x=periods, y=buy, marker_color='rgba(144, 238, 144, 0.6)'),
        go.Bar(name='Hold', x=periods, y=hold, marker_color='rgba(255, 255, 0, 0.6)'),
        go.Bar(name='Sell', x=periods, y=sell, marker_color='rgba(255, 99, 71, 0.6)'),
        go.Bar(name='Strong Sell', x=periods, y=strong_sell, marker_color='rgba(255, 0, 0, 0.6)')
    ])

    fig.update_layout(
        barmode='stack',
        title='Recomendaciones por Período',
        xaxis_title='Períodos',
        yaxis_title='Cantidad',
    )

    # Convertir el gráfico a HTML
    chart_html = fig.to_html(full_html=False)
    return render(request, 'stocks/plotly_chart.html', {'chart_html': chart_html})

def chart_view2(request):
    #con chart.js
    data = {
        "labels": ["0m", "-1m", "-2m", "-3m"],
        "datasets": [
            {"label": "Strong Buy", "data": [7, 8, 8, 8], "backgroundColor": "rgba(0, 128, 0, 0.6)"},
            {"label": "Buy", "data": [21, 21, 24, 24], "backgroundColor": "rgba(144, 238, 144, 0.6)"},
            {"label": "Hold", "data": [14, 13, 12, 12], "backgroundColor": "rgba(255, 255, 0, 0.6)"},
            {"label": "Sell", "data": [2, 2, 1, 1], "backgroundColor": "rgba(255, 99, 71, 0.6)"},
            {"label": "Strong Sell", "data": [2, 2, 2, 2], "backgroundColor": "rgba(255, 0, 0, 0.6)"},
        ]
    }
    return render(request, 'stocks/chart.html', {'chart_data': json.dumps(data)})


def fox_view(request):
    return render(request, 'stocks/fox.html')