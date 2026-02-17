# stocks/services.py
from curl_cffi import requests
import yfinance as yf
from django.db.models import Avg, Count
from django.db import IntegrityError, DatabaseError
from stocks.models import AnalystData, SentimentData
from django.utils import timezone
# stocks/services/ai_sentiment.py
from transformers import pipeline
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

def process_alpha_vantage_response(api_response, symbol, min_relevance=0.01):
    """
    Procesa la respuesta de la API y filtra por relevancia mínima
    """
    processed = []
    
    # Obtener últimos sentimientos
    #api_response = SentimentData.objects.filter(ticker=symbol).order_by('-time_published')[:50]

    """
        symbol_sentiment = next(
            (ts for ts in news.get('ticker_sentiment', []) 
                if ts['ticker'] == symbol 
                and float(ts['relevance_score']) >= min_relevance),
            None
        )

    """
    #for news in api_response[0].get('feed', []):

    # api_response = {error: False, data: {news}}
    for news in api_response.get('data', []):
        """
        symbol_sentiment = next(
            (ts for ts in news.get('ticker_sentiment', []) 
                if float(ts['relevance_score']) >= min_relevance),
            None
        )
        """
        ticker_sentiment = news['ticker_sentiment']
        symbol_sentiment = list(
            filter(
                lambda ts: float(ts['relevance_score']) >= min_relevance,
                ticker_sentiment
            )
        )

        # Si quieres que sea None cuando no hay resultados:
        symbol_sentiment = symbol_sentiment if symbol_sentiment else None

        if symbol_sentiment:
            for info in symbol_sentiment:
                processed.append({
                    'ticker': info['ticker'],
                    'title': news.get('title', ''),
                    'source': news.get('source', ''),
                    'time_published': news.get('time_published', ''),
                    'relevance_score': float(info['relevance_score']),
                    'sentiment_score': float(info['ticker_sentiment_score']),
                    'sentiment_label': info['ticker_sentiment_label'],
                    'url': news.get('url','')
                })
    if processed != []:
        save_sentiments(processed)
    return processed

def calculate_weighted_sentiment(processed_data):
    """
    Calcula métricas de sentimiento ponderado y simple
    Devuelve un diccionario con múltiples KPI financieros
    """
    if not processed_data:
        return None
    
    total_weight = 0.0
    weighted_sum = 0.0
    simple_sum = 0.0
    positive_count = 0
    negative_count = 0
    
    for item in processed_data:
        weight = item.relevance_score
        sentiment = item.sentiment_score
        
        # Cálculos ponderados
        weighted_sum += sentiment * weight
        total_weight += weight
        
        # Cálculos simples
        simple_sum += sentiment
        
        # Conteo direccional CORREGIDO
        if sentiment > 0:
            positive_count += 1
        elif sentiment < 0:
            negative_count += 1  # <- Aquí estaba el error (antes sumaba 0)
    
    # ... resto del código ...
    
    avg_relevance = total_weight / len(processed_data) if processed_data else 0
    
    return {
        'weighted': weighted_sum / total_weight if total_weight != 0 else 0,
        'simple': simple_sum / len(processed_data),
        'positive': positive_count,
        'negative': negative_count,
        'total': len(processed_data),
        'relevance_ratio': avg_relevance,
        'bullish_ratio': positive_count / len(processed_data) if processed_data else 0
    }

def get_latest_analyst_data(symbol):
    """Obtiene el último análisis de Yahoo Finance"""
    # no usar porque peticiona cada vez a la API
    try:
        symbol = symbol.split(":")
        if len(symbol) > 1:
            symbol = symbol[1]
        else:
            symbol = symbol[0]
        
        #session = requests.Session()
        session = requests.Session(impersonate="chrome")
        # Configurar reintentos automáticos
        retry_strategy = Retry(
            total=3,
            backoff_factor=2,  # Espera 2, 4, 8 segundos
            status_forcelist=[429, 500, 502, 503, 504],
        )
        
        #adapter = HTTPAdapter(max_retries=retry_strategy)
        #session.mount("http://", adapter)
        #session.mount("https://", adapter)
        #'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
        # Headers completos
        """
        session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'DNT': '1',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'none',
            'Cache-Control': 'max-age=0',
            'Referer': 'https://finance.yahoo.com'
        })
        """
        
        print("stock get_latest_analyst")
        stock = yf.Ticker(symbol, session=session)

        #if not stock:
        #    return None
                
        # ✅ SOLUCIÓN: Acceder a .info UNA SOLA VEZ
        print("prev stock.info", stock)
        info = stock.info  # ← UNA SOLA petición HTTP aquí
        print("info", info)
        context = {
            'current_price': info.get('currentPrice', 0),
            'previous_close': info.get('previousClose', 0),
            'target_price': info.get('targetMeanPrice', 'N/A'),
            'recommendation': info.get('recommendationKey', 'N/A').title()
        }

        rta = AnalystData.objects.update_or_create(
            symbol=symbol, # Campo de búsqueda
            defaults={
                'current_price': context['current_price'],
            }
        )
                                                   
        return context
    except Exception as e:
        raise Exception(f"ErrorX Yahoo Finance: {str(e)}")
    return None


def save_sentiments(news):
    """
    Procesa y guarda cada ítem de noticias.
    Devuelve un diccionario con mensajes de éxito y errores.
    """
    success_messages = []
    error_messages = []
    print("news ***", news)
    for sentiment in news:
        print(" sentiment ===", sentiment)

        #for tk_sentiment in sentiment['ticker_sentiment']:
        try:
            # Intenta guardar o actualizar el registro en la base de datos
            obj, created = SentimentData.objects.update_or_create(
                news_title=sentiment.get('title', '')[:200],  # Ajustar a longitud del modelo
                ticker=sentiment.get('ticker', ''),    # Campos de búsqueda
                defaults={
                    'source': sentiment.get('source', 'Desconocido')[:100],
                    'time_published': parse_alpha_vantage_time(sentiment.get('time_published', '')),
                    'sentiment_score': sentiment.get('sentiment_score', 0),
                    'sentiment_label': sentiment.get('sentiment_label', 0),
                    'relevance_score': sentiment.get('relevance_score', 0),
                    'url': sentiment.get('url', 'Desconocido')[:200]
                }
            )

            if created:
                success_messages.append(f"Noticia '{obj.news_title}' guardada exitosamente.")
            else:
                success_messages.append(f"Noticia '{obj.news_title}' actualizada exitosamente.")

        except IntegrityError as e:
            error_messages.append(f"Error de integridad al procesar '{sentiment.get('title', '')}': {str(e)}")
        except DatabaseError as e:
            error_messages.append(f"Error de base de datos al procesar '{sentiment.get('title', '')}': {str(e)}")
        except KeyError as e:
            error_messages.append(f"Falta un campo requerido en los datos: {str(e)}")
        except Exception as e:
            error_messages.append(f"Error inesperado al procesar '{sentiment.get('title', '')}': {str(e)}")

    # Devuelve un resumen de los mensajes
    return {
        'success_messages': success_messages,
        'error_messages': error_messages
    }

def save_sentiments3(news):
    """Procesa y guarda cada ítem de noticias"""
    for sentiment in news:
        #if sentiment['ticker_sentiment']:
        SentimentData.objects.update_or_create(
            news_title=sentiment.get('title','')[:200],  # Ajustar a longitud del modelo
            ticker=sentiment.get('ticker',''),
            defaults={
                'source': sentiment.get('source', 'Desconocido')[:100],
                'time_published': parse_alpha_vantage_time(sentiment.get('time_published','')),
                'sentiment_score': sentiment.get('sentiment_score',0),
                'sentiment_label': sentiment.get('sentiment_label',0),
                'relevance_score': sentiment.get('relevance_score',0),
                'url': sentiment.get('url','Desconocido')[:200]
            }
        )
    

def save_sentiments2(processed_data, symbol):
    for item in processed_data:
        SentimentData.objects.update_or_create(
            news_title=item['title'][:200],
            ticker=symbol,
            defaults={
                'source': item['source'][:50],
                'time_published': item['time_published'],  # Usar campo renombrado
                'sentiment_score': item['sentiment_score'],
                'sentiment_label': item['sentiment_label'],
                'relevance_score': item['relevance']  # Usar campo renombrado
            }
        )

def parse_alpha_vantage_time(time_str):
    """Convierte 20250213T192000 a datetime"""
    from django.utils.dateparse import parse_datetime
    naive_datetime = parse_datetime(f"{time_str[:4]}-{time_str[4:6]}-{time_str[6:8]}T{time_str[9:11]}:{time_str[11:13]}:{time_str[13:15]}")
    aware_datetime = timezone.make_aware(naive_datetime, timezone.get_current_timezone())
    return aware_datetime
    #return parse_datetime(f"{time_str[:4]}-{time_str[4:6]}-{time_str[6:11]}:{time_str[11:13]}:{time_str[13:15]}")


# Cargamos el modelo una sola vez al iniciar el servidor
print("Cargando FinBERT en el servidor Django...")
nlp_classifier = pipeline("sentiment-analysis", model='ProsusAI/finbert')

def get_ai_sentiment(text):
    try:
        result = nlp_classifier(text[:512]) # FinBERT tiene un límite de caracteres
        return result[0] # Retorna {'label': 'positive', 'score': 0.98}
    except Exception as e:
        return {'label': 'neutral', 'score': 0.0}
