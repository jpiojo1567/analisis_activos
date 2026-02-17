from django.core.management.base import BaseCommand
from django.conf import settings

from stocks.models import AnalystData, SentimentData
from curl_cffi import requests

import yfinance as yf
import time
import random

from datetime import datetime, timedelta
from stocks.services.services import (
    save_sentiments,
    process_alpha_vantage_response,
    calculate_weighted_sentiment
)

from transformers import pipeline
from typing import List, Dict, Optional


FINNHUB_KEY = settings.API_FINNHUB
ALPHA_KEY = settings.API_ALPHA

# Cargamos el modelo globalmente para no saturar la memoria
print("Iniciando FinBERT...")
nlp = pipeline("sentiment-analysis", model='ProsusAI/finbert')

class Command(BaseCommand):
    help = 'Obtiene datos analíticos y de sentimiento de múltiples fuentes'
    
    def add_arguments(self, parser):
        parser.add_argument('--symbols', 
                         type=str,
                         default='AAPL,MSFT',
                         help='Símbolos a consultar, separados por comas')

    def handle(self, *args, **options):
       
        symbols = options['symbols'].split(',')
        
        #incluir_Y = options["incluir_Y"]
        #incluir_AV = options["incluir_AV"]
        incluir_Y = options.get("incluir_Y", False)
        incluir_AV = options.get("incluir_AV", False)
        # Podés agregar una opción --incluir_FH en add_arguments
        incluir_FH = True 

        # Lógica aquí...
        if incluir_Y: 
            for symbol in symbols:
                try:
                    # Yahoo Finance
                    self.fetch_yahoo_data(symbol)
                    time.sleep(random.uniform(2, 5)) 
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f"Error con {symbol}: {str(e)}"))
                    self.fetch_alpha_vantage_fundamentals(symbol)
                    time.sleep(1) # AV tiene sus propios límites (5 per min en free)
                    # No hacemos nada más, permitimos que la función termine 
                    # y el bucle 'for' pase al siguiente símbolo.
                    #return None 
                            
        if incluir_AV:
            lstSymbols = symbols.copy()
            if symbols == None or len(symbols) == 0:
                lstSymbols = AnalystData.objects.filter(numberOfAnalystOpinions__gt=25, recommendationMean__lte=100.0 ).order_by('-recommendationMean').values_list('symbol', flat=True)

        # 2. NOTICIAS + IA
        for symbol in symbols:
            # Obtener noticias de ambas fuentes
            news_list = []
            # 1. Obtenemos el diccionario de respuesta
            av_response = self.fetch_alpha_vantage_news(symbol)
           
            # 2. Validamos si no hubo error y si 'data' existe
            if isinstance(av_response, dict) and not av_response.get('error'):
                feed = av_response.get('data', [])
                if isinstance(feed, list):
                    news_list.extend(feed) # Ahora sí extendemos con una LISTA de noticias
            else:
                self.stdout.write(self.style.WARNING(f"AV saltado para {symbol}: {av_response.get('message')}"))

            if incluir_FH:
                # Hacer lo mismo para Finnhub si devuelve el mismo formato
                fh_response = self.fetch_finnhub_news(symbol)
                if isinstance(fh_response, dict) and not fh_response.get('error'):
                    news_list.extend(fh_response.get('data', []))
                elif isinstance(fh_response, list): # Por si Finnhub devuelve lista directa
                    news_list.extend(fh_response)

            # PROCESAR CON IA Y GUARDAR
            for news in news_list:
                try:
                    # Extraemos los textos (manejamos si vienen de Finnhub o Alpha Vantage)
                    titulo = news.get('title') or news.get('headline') or "Sin título"
                    resumen = news.get('summary') or news.get('description') or ""
                    
                    # --- PROCESAMIENTO IA ---
                    # Analizamos el TITULO (es más rápido y preciso para FinBERT)
                    prediction_ia = nlp(titulo[:512])[0]
                    
                    # --- GUARDADO EN DB ---
                    SentimentData.objects.update_or_create(
                        url=news.get('url'),
                        defaults={
                            'ticker': symbol,
                            'news_title': titulo,
                            'summary': resumen,  # <--- YA LO TENÉS EN TU MODELO
                            'sentiment_label': news.ticker_sentiment[0].sentiment_label ? news.ticker_sentiment[0].sentiment_label : prediction_ia['label'], # Voto de tu IA local
                            'sentiment_score': prediction_ia['score'],
                            
                            # Guardamos también lo que opina Alpha Vantage para comparar después
                            'relevance_score': news.get('ticker_sentiment')[0].get('relevance_score', 0.0),
                            'source': news.get('source', 'Hybrid-Analysis'),
                            'time_published': news.get('time_published', datetime.now()),
                        }
                    )
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f"Error procesando {symbol}: {str(e)}"))

                                                 
            """
            n = 1
            for symbol in lstSymbols:
                print("symbolo AV", symbol)
                api_response = self.fetch_alpha_vantage_news(symbol)
                #api_response = {data: [contenido de feed]}

                # Abrir (o crear) un archivo en modo escritura ('w')
                self.almacenar_archivo(api_response, symbol)

                if api_response['error']:
                    # Enviar mensaje a template
                    context = {'error_message': f'{api_response['message']} // simbolo: {symbol}'}
                    self.stdout.write(self.style.ERROR(f"Error api_response {api_response['message']}"))
                    continue

                else:
                    # Procesar datos normales
                    # api_response es solo lo que contiene el feed
                    context = {
                        'symbols': symbols,
                        'news_data': api_response
                    }
                
                    processed = process_alpha_vantage_response(api_response, symbol)
                    if processed:
                        self.stdout.write(self.style.SUCCESS(f"Datos de {symbol} agregados a DB"))
                    else:
                        self.stdout.write(self.style.ERROR(f"Datos de {symbol} error al agregar a DB"))
                    n += 1
                    if n == 25:
                        break
            """            

            #return context
    
    def fetch_finnhub_news(self, symbol):
        """ Trae noticias reales de Finnhub para complementar Alpha Vantage """
        api_key = FINNHUB_KEY
        hoy = datetime.now().strftime('%Y-%m-%d')
        ayer = (datetime.now() - timedelta(days=2)).strftime('%Y-%m-%d')
        hace_3_dias = (datetime.now() - timedelta(days=3)).strftime('%Y-%m-%d')
        url = f'https://finnhub.io/api/v1/company-news?symbol={symbol}&from={hace_3_dias}&to={hoy}&token={FINNHUB_KEY}'
        
        try:
            res = requests.get(url)
            data = res.json()
            formatted = []
            for item in data[:10]: # Solo las 10 más importantes
                formatted.append({
                    'title': item['headline'],
                    'url': item['url'],
                    'time_published': datetime.fromtimestamp(item['datetime']),
                    'summary': item['summary'],
                    'source': 'Finnhub'
                })
            return formatted
        except:
            return []
        
    def almacenar_archivo(self, api_response, symbol):
        with open("rtas.txt", "a", encoding="utf-8") as archivo:
            archivo.write(symbol)
            archivo.write(str(api_response))


    def fetch_yahoo_data(self, symbol):
        """
        En Yahoo Finance, el averageAnalystRating suele basarse en una escala numérica donde:
        1.0 – 1.5: Strong Buy (Compra Fuerte).
        1.6 – 2.5: Buy (Compra).
        2.6 – 3.5: Hold (Mantener).
        3.6 – 4.5: Underperform (Rendimiento Inferior).
        4.6 – 5.0: Sell (Vender).
        """
        target_data = None  # <--- Inicializar siempre aquí
        try:
            symbol = symbol.split(":")
            if len(symbol) > 1:
                symbol = symbol[1]
            else:
                symbol = symbol[0]
            self.stdout.write(self.style.WARNING(f"yAHOO Datos de {symbol}"))
            
            #symbol_pure = symbol.split(":")[-1] # Esto toma siempre lo último después de los dos puntos
            #stock = yf.Ticker(symbol_pure)
            session = requests.Session(impersonate="chrome")
            """
            session.headers.update({
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.9',
                'Referer': 'https://finance.yahoo.com'
            })
            """
            print("justo antes stock")
            stock = yf.Ticker(symbol, session=session)
            info = stock.info
            print("================")
            print(info)
            print("================")
            mercado = info.get('fullExchangeName', 'N/A').upper()
            if mercado in ['NASDAQGS','NASDAQCM','NASDAQGM','NASDAQGS']:
                mercado = 'NASDAQ'
            target_data = stock.analyst_price_targets

            reco = self.get_latest_recommendation(stock)
            print("get reco", reco)
            last_updated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")  # Formato Año-Mes-Día Hora:Minuto:Segundo

            if target_data:
                # Lista de columnas que quieres recorrer
                columnas = reco.columns
                # Recorrer las filas del DataFrame
                
                # Inicializar variables de periodo para que siempre existan
                periodo_0 = periodo_1 = periodo_2 = periodo_3 = "" 
                for index, row in reco.iterrows():
                    fila_periodo = {}
                    periodo = []
                    for columna in columnas:
                        valor = row[columna]
                        fila_periodo[columna] = valor  # Agrega clave-valor al diccionario de la fila
                    periodo.append(fila_periodo)  # Agrega el diccionario de la fila a la lista de periodos

                    if index == 0:
                        periodo_0 = periodo if periodo else ''
                    elif index == 1:
                        periodo_1 = periodo if periodo else ''
                    elif index == 2:
                        periodo_2 = periodo if periodo else ''
                    elif index == 3:
                        periodo_3 = periodo if periodo else ''

                AnalystData.objects.update_or_create(
                    symbol=symbol,
                    source='Yahoo Finance',
                    defaults={
                        'mercado': mercado,
                        'analyst_target_price': target_data.get('mean', '0'),
                        'current_price': target_data.get('current','0'),
                        'recommendation': reco,
                        'last_updated': last_updated,
                        'periodo_0': periodo_0,
                        'periodo_1': periodo_1,
                        'periodo_2': periodo_2,
                        'periodo_3': periodo_3,
                        "targetHighPrice": info.get('targetHighPrice', '0'),
                        "targetLowPrice": info.get('targetLowPrice', '0'),
                        "targetMeanPrice": info.get('targetMeanPrice', '0'),
                        "targetMedianPrice": info.get('targetMedianPrice', '0'),
                        "recommendationMean": info.get('recommendationMean', '0'),
                        "recommendationKey": info.get('recommendationKey', 'N/A'),
                        "numberOfAnalystOpinions": info.get('numberOfAnalystOpinions', '0'),
                        "averageAnalystRating": info.get('averageAnalystRating', 'N/A')
                    }
                )
                self.stdout.write(self.style.SUCCESS(f'Datos de Yahoo actualizados para {symbol}'))
                
        except Exception as e:
            if target_data is not None:
              print("td exception:", target_data)
            self.stdout.write(self.style.ERROR(f'Error Yahoo {symbol}: {str(e)}'))
            raise Exception(f"Yahoo Error: {str(e)}")

    def get_latest_recommendation(self, stock):
        try:
            rec = stock.recommendations
            print("rec in get_latest *************", rec)
            return rec.iloc[-1]['Firm'] if not rec.empty else 'N/A'
        except:
            return 'N/A'

    def fetch_alpha_vantage_news(self, symbol="AAPL"):
        try:
            if settings.API_ALPHA == 'demo':
                symbol = 'AAPL'  # Símbolo de prueba

            url = f'https://www.alphavantage.co/query?function=NEWS_SENTIMENT&tickers={symbol}&apikey={settings.API_ALPHA}'
            response = requests.get(url).json()

            print("AV ====>", response)


            # Detectar límite de peticiones u otros errores
            if 'Information' in response:
                error_msg = response['Information']
                self.stdout.write(self.style.ERROR(f"Límite excedido: {error_msg}"))
                return {'error': True, 'message': error_msg}  # Estructura consistente
                
            if 'feed' not in response:
                self.stdout.write(self.style.WARNING(f'Datos no disponibles para {symbol}'))
                return {'error': True, 'message': f'Datos no disponibles para {symbol}'}
            
            self.stdout.write(self.style.SUCCESS(f'Datos descargados de ALPHA para {symbol}'))
            return {'error': False, 'data': response['feed']}

        except Exception as e:
            self.stdout.write(self.style.ERROR(f'Error Alpha Vantage {symbol}: {str(e)}'))
            return [] # <--- SIEMPRE devolver lista, nunca None



    def fetch_alpha_vantage_fundamentals(self, symbol):
        """
        Obtiene datos fundamentales de Alpha Vantage como respaldo de Yahoo.
        """
        try:
            self.stdout.write(self.style.WARNING(f"Intentando Alpha Vantage Fundamentals para {symbol}..."))
            
            # Limpiamos el ticker por las dudas
            symbol_pure = symbol.split(":")[-1]
            
            #url = f'https://www.alphavantage.co{symbol_pure}&apikey={settings.API_ALPHA}'
            url = f'https://www.alphavantage.co/query?function=OVERVIEW&symbol={symbol}&apikey={ALPHA_KEY}'
            response = requests.get(url)
            data = response.json()

            if not data or "Symbol" not in data:
                self.stdout.write(self.style.ERROR(f"No se hallaron datos en AV para {symbol}"))
                return

            last_updated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            # Mapeamos los campos de AV a tu modelo AnalystData
            AnalystData.objects.update_or_create(
                symbol=symbol_pure,
                source='Alpha Vantage (Backup)',
                defaults={
                    'mercado': data.get('Exchange', 'N/A'),
                    'analyst_target_price': data.get('AnalystTargetPrice', '0'),
                    # AV no da el precio actual en OVERVIEW, usamos el Target como referencia
                    'current_price': data.get('AnalystTargetPrice', '0'), 
                    'recommendation': 'N/A', # AV Overview no da la firma específica
                    'last_updated': last_updated,
                    # Los periodos quedan vacíos ya que AV requiere otra función (EARNINGS)
                    'targetHighPrice': '0',
                    'targetLowPrice': '0',
                    'targetMeanPrice': data.get('AnalystTargetPrice', '0'),
                    'targetMedianPrice': '0',
                    'recommendationMean': '0',
                    'recommendationKey': 'N/A',
                    'numberOfAnalystOpinions': '0',
                    'averageAnalystRating': 'N/A'
                }
            )
            self.stdout.write(self.style.SUCCESS(f'Datos de AV Fundamentals actualizados para {symbol}'))

        except Exception as e:
            self.stdout.write(self.style.ERROR(f'Error AV Fundamentals {symbol}: {str(e)}'))

    def fetch_FMP(self, symbol=None):
        api_key = ALPHA_KEY
        url = f'https://www.alphavantage.co/query?function=OVERVIEW&symbol={symbol}&apikey={api_key}'
        
        response = requests.get(url).json()
        target_price = response.get('AnalystTargetPrice', None)


