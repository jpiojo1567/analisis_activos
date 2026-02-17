from django.core.management.base import BaseCommand
from django.conf import settings
from stocks.models import AnalystData, SentimentData
from curl_cffi import requests
import yfinance as yf
import time
import random
from datetime import datetime, timedelta
from transformers import pipeline
from typing import List, Dict, Optional
import traceback
from stocks.services.proxies import get_working_proxies

FINNHUB_KEY = settings.API_FINNHUB
ALPHA_KEY = settings.API_ALPHA[1]
nALPHA_KEY = 0

# Cargamos el modelo globalmente para no saturar la memoria
print("Iniciando FinBERT...")
nlp = pipeline("sentiment-analysis", model='ProsusAI/finbert')



class Command(BaseCommand):
    help = 'Obtiene datos analíticos y de sentimiento de múltiples fuentes'
    
    def add_arguments(self, parser):
        parser.add_argument(
            '--symbols', 
            type=str,
            default='AAPL,MSFT',
            help='Símbolos a consultar, separados por comas'
        )
        parser.add_argument(
            '--incluir_Y',
            action='store_true',
            help='Incluir datos de Yahoo Finance'
        )
        parser.add_argument(
            '--incluir_AV',
            action='store_true',
            help='Incluir datos fundamentales de Alpha Vantage'
        )
        parser.add_argument(
            '--incluir_FH',
            action='store_true',
            default=True,
            help='Incluir noticias de Finnhub'
        )
        parser.add_argument(
            '--debug',
            action='store_true',
            help='Modo debug: muestra más información'
        )

    def handle(self, *args, **options):
        tmpLstProxies = get_working_proxies()
        self.lstProxies = []
        for k in tmpLstProxies.keys():
            self.lstProxies.append(k)



        symbols = [s.strip() for s in options['symbols'].split(',')]
        incluir_Y = options.get("incluir_Y", False)
        incluir_AV = options.get("incluir_AV", False)
        incluir_FH = options.get("incluir_FH", True)
        self.debug = options.get("debug", False)
        
        self.stdout.write(self.style.SUCCESS(f"\n{'='*60}"))
        self.stdout.write(self.style.SUCCESS(f"Procesando {len(symbols)} símbolos"))
        self.stdout.write(self.style.SUCCESS(f"Yahoo: {incluir_Y} | AlphaVantage: {incluir_AV} | Finnhub: {incluir_FH}"))
        self.stdout.write(self.style.SUCCESS(f"{'='*60}\n"))

        # 1. DATOS FUNDAMENTALES
        if incluir_Y:
            self._process_yahoo_data(symbols)
                            
        if incluir_AV:
            self._process_alpha_vantage_fundamentals(symbols)

        # 2. NOTICIAS + ANÁLISIS DE SENTIMENT
        self._process_news_sentiment(symbols, incluir_FH)
        
        self.stdout.write(self.style.SUCCESS(f"\n{'='*60}"))
        self.stdout.write(self.style.SUCCESS(f"Proceso completado"))
        self.stdout.write(self.style.SUCCESS(f"{'='*60}\n"))

    # ============================================================================
    # SECCIÓN: PROCESAMIENTO DE NOTICIAS Y SENTIMENT
    # ============================================================================

    def _process_news_sentiment(self, symbols: List[str], include_finnhub: bool):
        """
        Procesa noticias de múltiples fuentes y las analiza con IA.
        Esta es la función principal que orquesta todo el proceso.
        """
        for symbol in symbols:
            self.stdout.write(f"\n{'-'*60}")
            self.stdout.write(f"📰 Procesando noticias para {symbol}")
            self.stdout.write(f"{'-'*60}")
            
            # Recolectar noticias de todas las fuentes
            all_news = self._collect_news(symbol, include_finnhub)
            
            if not all_news:
                self.stdout.write(self.style.WARNING(f"No se encontraron noticias para {symbol}"))
                continue
            
            self.stdout.write(f"Encontradas {len(all_news)} noticias en total")
            
            # Procesar cada noticia
            saved_count = 0
            error_count = 0
            
            for news_item in all_news:
                if self._process_and_save_news(symbol, news_item):
                    saved_count += 1
                else:
                    error_count += 1
            
            self.stdout.write(
                self.style.SUCCESS(f"✓ {symbol}: {saved_count} guardadas, {error_count} errores")
            )

    def _collect_news(self, symbol: str, include_finnhub: bool) -> List[Dict]:
        """
        Centraliza la recolección de noticias de todas las fuentes.
        Retorna una lista unificada con formato normalizado.
        """
        news_list = []
        
        # Alpha Vantage
        av_news = self._get_alpha_vantage_news(symbol)
        if av_news:
            news_list.extend(av_news)
            if self.debug:
                self.stdout.write(f"  • Alpha Vantage: {len(av_news)} noticias")
        
        # Finnhub (opcional)
        if include_finnhub:
            fh_news = self._get_finnhub_news(symbol)
            if fh_news:
                news_list.extend(fh_news)
                if self.debug:
                    self.stdout.write(f"  • Finnhub: {len(fh_news)} noticias")
        
        # Eliminar duplicados por URL
        seen_urls = set()
        unique_news = []
        for news in news_list:
            url = news.get('url')
            if url and url not in seen_urls:
                seen_urls.add(url)
                unique_news.append(news)
        
        return unique_news

    def _get_alpha_vantage_news(self, symbol: str) -> List[Dict]:
        """
        Obtiene y normaliza noticias de Alpha Vantage.
        Extrae el sentiment que AV ya calculó (¡esto es oro!).
        """
        try:
            response = self.fetch_alpha_vantage_news(symbol)
            
            # Validar respuesta
            if not isinstance(response, dict):
                return []
                
            if response.get('error'):
                self.stdout.write(
                    self.style.WARNING(f"  ⚠ AV: {response.get('message', 'Error desconocido')}")
                )
                return []
            
            feed = response.get('data', [])
            if not isinstance(feed, list):
                return []
            
            # Normalizar formato Alpha Vantage
            normalized_news = []
            for item in feed:
                try:
                    normalized = {
                        'titulo': item.get('title', 'Sin título'),
                        'resumen': item.get('summary', ''),
                        'url': item.get('url'),
                        'source': item.get('source', 'AlphaVantage'),
                        'time_published': self._parse_av_time(item.get('time_published')),
                        'av_sentiment': self._extract_av_sentiment(item, symbol),
                        'av_overall_sentiment': {
                            'label': item.get('overall_sentiment_label'),
                            'score': float(item.get('overall_sentiment_score', 0))
                        }
                    }
                    normalized_news.append(normalized)
                except Exception as e:
                    if self.debug:
                        self.stdout.write(f"  ⚠ Error normalizando item AV: {str(e)}")
                    continue
            
            return normalized_news
            
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f"  ✗ Error obteniendo AV news para {symbol}: {str(e)}")
            )
            if self.debug:
                self.stdout.write(traceback.format_exc())
            return []

    def _extract_av_sentiment(self, news_item: Dict, symbol: str) -> Optional[Dict]:
        """
        Extrae el análisis de sentiment que Alpha Vantage ya calculó.
        
        IMPORTANTE: Alpha Vantage analiza el sentiment para CADA ticker mencionado
        en la noticia. Buscamos específicamente el análisis para nuestro símbolo.
        """
        try:
            ticker_sentiments = news_item.get('ticker_sentiment', [])
            
            if not ticker_sentiments:
                return None
            
            # Buscar el sentiment específico de nuestro ticker
            for ts in ticker_sentiments:
                if ts.get('ticker') == symbol:
                    return {
                        'label': ts.get('ticker_sentiment_label', 'Neutral'),
                        'score': float(ts.get('ticker_sentiment_score', 0)),
                        'relevance': float(ts.get('relevance_score', 0))
                    }
            
            # Si no encontramos el ticker exacto, usar el primero (es mejor que nada)
            first = ticker_sentiments[0]
            return {
                'label': first.get('ticker_sentiment_label', 'Neutral'),
                'score': float(first.get('ticker_sentiment_score', 0)),
                'relevance': float(first.get('relevance_score', 0))
            }
            
        except Exception as e:
            if self.debug:
                self.stdout.write(f"  ⚠ Error extrayendo AV sentiment: {str(e)}")
            return None

    def _get_finnhub_news(self, symbol: str) -> List[Dict]:
        """
        Obtiene y normaliza noticias de Finnhub.
        """
        try:
            response = self.fetch_finnhub_news(symbol)
            
            if not response or not isinstance(response, list):
                return []
            
            # Normalizar formato Finnhub
            normalized_news = []
            for item in response:
                try:
                    normalized = {
                        'titulo': item.get('title', item.get('headline', 'Sin título')),
                        'resumen': item.get('summary', ''),
                        'url': item.get('url'),
                        'source': 'Finnhub',
                        'time_published': item.get('time_published'),
                        'av_sentiment': None,  # Finnhub no trae sentiment pre-calculado
                        'av_overall_sentiment': None
                    }
                    normalized_news.append(normalized)
                except Exception as e:
                    if self.debug:
                        self.stdout.write(f"  ⚠ Error normalizando item Finnhub: {str(e)}")
                    continue
            
            return normalized_news
            
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f"  ✗ Error obteniendo Finnhub news para {symbol}: {str(e)}")
            )
            if self.debug:
                self.stdout.write(traceback.format_exc())
            return []

    def _process_and_save_news(self, symbol: str, news: Dict) -> bool:
        """
        Analiza con IA y guarda en DB.
        
        ESTRATEGIA DE ANÁLISIS:
        1. Si Alpha Vantage tiene sentiment con alta relevancia (>0.5), usarlo
        2. Si no, analizar con FinBERT local
        3. Guardar AMBOS análisis para comparar después y mejorar el modelo
        
        MEJORA CRÍTICA: Analiza el RESUMEN, no solo el título.
        Los títulos son clickbait, el resumen tiene contexto real.
        """
        try:
            # Preparar texto para análisis
            titulo = news['titulo']
            resumen = news['resumen']
            
            # DECISIÓN: ¿Qué analizamos con FinBERT?
            # Idealmente el resumen, pero si está vacío usamos el título
            texto_para_analisis = resumen if resumen.strip() else titulo
            texto_truncado = texto_para_analisis[:512]  # Límite de FinBERT
            
            # Análisis con IA local (FinBERT)
            local_prediction = nlp(texto_truncado)[0]
            
            # DECISIÓN INTELIGENTE: ¿Qué sentiment usamos como final?
            av_sent = news.get('av_sentiment')
            av_overall = news.get('av_overall_sentiment')
            
            # Lógica de decisión
            if av_sent and av_sent['relevance'] > 0.5:
                # Alpha Vantage tiene alta relevancia para este ticker
                final_label = av_sent['label']
                final_score = av_sent['score']
                analysis_source = 'AlphaVantage-Ticker'
                confidence = av_sent['relevance']
            elif av_overall and av_overall['label']:
                # Usar sentiment general de AV si no hay ticker-specific
                final_label = av_overall['label']
                final_score = av_overall['score']
                analysis_source = 'AlphaVantage-Overall'
                confidence = 0.5  # Confianza media
            else:
                # Usar FinBERT local
                final_label = local_prediction['label']
                final_score = local_prediction['score']
                analysis_source = 'FinBERT-Local'
                confidence = local_prediction['score']
            
            # Guardar en DB
            obj, created = SentimentData.objects.update_or_create(
                url=news['url'],
                defaults={
                    'ticker': symbol,
                    'news_title': news['titulo'],
                    'summary': resumen,
                    
                    # Sentiment FINAL (el que decidimos usar)
                    'sentiment_label': final_label,
                    'sentiment_score': final_score,
                    'analysis_source': analysis_source,
                    'confidence_score': confidence,
                    
                    # Análisis de Alpha Vantage (para comparar)
                    'av_sentiment_label': av_sent['label'] if av_sent else None,
                    'av_sentiment_score': av_sent['score'] if av_sent else None,
                    'av_relevance_score': av_sent['relevance'] if av_sent else None,
                    'av_overall_label': av_overall['label'] if av_overall else None,
                    'av_overall_score': av_overall['score'] if av_overall else None,
                    
                    # Análisis local con FinBERT (para comparar)
                    'local_sentiment_label': local_prediction['label'],
                    'local_sentiment_score': local_prediction['score'],
                    'analyzed_text_type': 'summary' if resumen.strip() else 'title',
                    
                    # Metadata
                    'source': news['source'],
                    'time_published': news['time_published'] or datetime.now(),
                }
            )
            
            action = "creada" if created else "actualizada"
            if self.debug:
                self.stdout.write(
                    f"  {'✓' if confidence > 0.6 else '~'} {news['titulo'][:60]}... "
                    f"({final_label}, conf: {confidence:.2f}) [{action}]"
                )
            
            return True
            
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f"  ✗ Error procesando noticia: {str(e)}")
            )
            if self.debug:
                self.stdout.write(f"     URL: {news.get('url')}")
                self.stdout.write(traceback.format_exc())
            return False

    # ============================================================================
    # SECCIÓN: FUNCIONES AUXILIARES
    # ============================================================================

    def _parse_av_time(self, time_str: str) -> datetime:
        """
        Parsea el formato de tiempo de Alpha Vantage.
        Formato: '20240115T130000' -> datetime
        """
        try:
            if not time_str:
                return datetime.now()
            # Formato: YYYYMMDDTHHmmss
            return datetime.strptime(time_str, '%Y%m%dT%H%M%S')
        except:
            return datetime.now()

    # ============================================================================
    # SECCIÓN: PROCESAMIENTO DE DATOS FUNDAMENTALES
    # ============================================================================

    def _process_yahoo_data(self, symbols: List[str]):
        """Procesa datos fundamentales de Yahoo Finance"""
        self.stdout.write(f"\n{'='*60}")
        self.stdout.write("📊 Procesando datos de Yahoo Finance")
        self.stdout.write(f"{'='*60}")
        
        for symbol in symbols:
            try:
                self.fetch_yahoo_data(symbol)
                time.sleep(random.uniform(2, 5))
            except Exception as e:
                self.stdout.write(
                    self.style.ERROR(f"✗ Error con {symbol}: {str(e)}")
                )
                # Intentar backup con Alpha Vantage
                """
                try:
                    self.fetch_alpha_vantage_fundamentals(symbol)
                    time.sleep(1)
                except Exception as e2:
                    self.stdout.write(
                        self.style.ERROR(f"✗ Error backup AV para {symbol}: {str(e2)}")
                    )
                """

    def _process_alpha_vantage_fundamentals(self, symbols: List[str]):
        global ALPHA_KEY, nALPHA_KEY  # ← Declarar como globales
        """Procesa datos fundamentales de Alpha Vantage"""
        self.stdout.write(f"\n{'='*60}")
        self.stdout.write("📊 Procesando datos fundamentales de Alpha Vantage")
        self.stdout.write(f"{'='*60}")
        
        # Si no hay símbolos específicos, obtener de la DB
        if not symbols or len(symbols) == 0:
            symbols = AnalystData.objects.filter(
                numberOfAnalystOpinions__gt=25,
                recommendationMean__lte=100.0
            ).order_by('-recommendationMean').values_list('symbol', flat=True)[:25]
        
        proxie = {}
        API = ALPHA_KEY[nALPHA_KEY]
        proxiesUsados = []
        for symbol in symbols:
            if symbol > "AMAT":
                while True:
                    try:
                        print("API", API)
                        print("prox ", proxie)
                        rta = self.fetch_alpha_vantage_fundamentals(symbol, API, proxie)
                        if rta == None:
                            break

                        encontroProx = False
                        for prox in self.lstProxies:
                            if not prox in proxiesUsados:
                                proxie = {
                                    "http": f"{prox}",
                                    "https": f"{prox}"
                                }
                                proxiesUsados.append(prox)
                                encontroProx = True
                                break
                        time.sleep(random.uniform(12, 15))  # AV free tier: 5 requests/min

                    except Exception as e:
                        self.stdout.write(
                            self.style.ERROR(f"✗ Error AV fundamentals {symbol}: {str(e)}")
                        )

    # ============================================================================
    # SECCIÓN: FUNCIONES ORIGINALES (MANTENIDAS)
    # ============================================================================

    def fetch_finnhub_news(self, symbol):
        """Trae noticias reales de Finnhub para complementar Alpha Vantage"""
        try:
            hoy = datetime.now().strftime('%Y-%m-%d')
            hace_3_dias = (datetime.now() - timedelta(days=3)).strftime('%Y-%m-%d')
            url = (
                f'https://finnhub.io/api/v1/company-news?'
                f'symbol={symbol}&from={hace_3_dias}&to={hoy}&token={FINNHUB_KEY}'
            )
            
            res = requests.get(url, timeout=10)
            data = res.json()
            
            if not isinstance(data, list):
                return []
            
            formatted = []
            for item in data[:10]:  # Solo las 10 más recientes
                formatted.append({
                    'title': item.get('headline', 'Sin título'),
                    'url': item.get('url'),
                    'time_published': datetime.fromtimestamp(item.get('datetime', 0)),
                    'summary': item.get('summary', ''),
                    'source': 'Finnhub'
                })
            return formatted
            
        except Exception as e:
            if self.debug:
                self.stdout.write(f"Error Finnhub API: {str(e)}")
            return []

    def fetch_alpha_vantage_news(self, symbol="AAPL"):
        
        """Obtiene noticias de Alpha Vantage"""
        try:
            if settings.API_ALPHA == 'demo':
                symbol = 'AAPL'

            url = (
                f'https://www.alphavantage.co/query?'
                f'function=NEWS_SENTIMENT&tickers={symbol}&apikey={settings.API_ALPHA}'
            )
            response = requests.get(url, timeout=10).json()

            # Detectar límite de peticiones
            if 'Information' in response or 'Note' in response:
                error_msg = response.get('Information') or response.get('Note')
                return {'error': True, 'message': error_msg}
                
            if 'feed' not in response:
                return {'error': True, 'message': f'Sin datos para {symbol}'}
            
            return {'error': False, 'data': response['feed']}

        except Exception as e:
            return {'error': True, 'message': str(e)}

    def fetch_yahoo_data(self, symbol):
        """Obtiene datos de Yahoo Finance"""
        try:
            # Limpiar símbolo
            if isinstance(symbol, str) and ":" in symbol:
                symbol = symbol.split(":")[-1]
            
            # Crear sesión con curl_cffi
            session = requests.Session(impersonate="chrome")
            stock = yf.Ticker(symbol, session=session)
            info = stock.info
            
            # Normalizar mercado
            mercado = info.get('fullExchangeName', 'N/A').upper()
            if mercado in ['NASDAQGS', 'NASDAQCM', 'NASDAQGM']:
                mercado = 'NASDAQ'
            
            target_data = stock.analyst_price_targets
            reco = self.get_latest_recommendation(stock)
            last_updated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            if target_data:
                # Procesar recomendaciones por periodo
                columnas = reco.columns if hasattr(reco, 'columns') else []
                periodo_0 = periodo_1 = periodo_2 = periodo_3 = ""
                
                if hasattr(reco, 'iterrows'):
                    for index, row in reco.iterrows():
                        fila_periodo = {}
                        for columna in columnas:
                            fila_periodo[columna] = row[columna]
                        
                        if index == 0:
                            periodo_0 = [fila_periodo]
                        elif index == 1:
                            periodo_1 = [fila_periodo]
                        elif index == 2:
                            periodo_2 = [fila_periodo]
                        elif index == 3:
                            periodo_3 = [fila_periodo]

                AnalystData.objects.update_or_create(
                    symbol=symbol,
                    source='Yahoo Finance',
                    defaults={
                        'mercado': mercado,
                        'analyst_target_price': target_data.get('mean', '0'),
                        'current_price': target_data.get('current', '0'),
                        'recommendation': str(reco) if reco is not None else 'N/A',
                        'last_updated': last_updated,
                        'periodo_0': periodo_0,
                        'periodo_1': periodo_1,
                        'periodo_2': periodo_2,
                        'periodo_3': periodo_3,
                        'targetHighPrice': info.get('targetHighPrice', '0'),
                        'targetLowPrice': info.get('targetLowPrice', '0'),
                        'targetMeanPrice': info.get('targetMeanPrice', '0'),
                        'targetMedianPrice': info.get('targetMedianPrice', '0'),
                        'recommendationMean': info.get('recommendationMean', '0'),
                        'recommendationKey': info.get('recommendationKey', 'N/A'),
                        'numberOfAnalystOpinions': info.get('numberOfAnalystOpinions', '0'),
                        'averageAnalystRating': info.get('averageAnalystRating', 'N/A')
                    }
                )
                self.stdout.write(
                    self.style.SUCCESS(f'✓ Yahoo actualizado para {symbol}')
                )
                
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f'✗ Error Yahoo {symbol}: {str(e)}')
            )
            raise

    def get_latest_recommendation(self, stock):
        """Obtiene la última recomendación"""
        try:
            rec = stock.recommendations
            if rec is None or rec.empty:
                return 'N/A'
            return rec.iloc[-4:]  # Últimas 4 recomendaciones
        except:
            return 'N/A'

    def fetch_alpha_vantage_fundamentals(self, symbol, API, proxie=None):
        """Obtiene datos fundamentales de Alpha Vantage como respaldo"""
        try:
            symbol_pure = symbol.split(":")[-1] if ":" in symbol else symbol
            url = (
                f'https://www.alphavantage.co/query?'
                f'function=OVERVIEW&symbol={symbol_pure}&apikey={API}'
            )
            
            if proxie:
                response = requests.get(url, proxies=proxie, timeout=10)
            else:
                response = requests.get(url, timeout=10)
            data = response.json()

            if not data or "Symbol" not in data:
                self.stdout.write(
                    self.style.WARNING(f"Sin datos AV para {symbol_pure}")
                )
                return "tope_25"

            last_updated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            AnalystData.objects.update_or_create(
                symbol=symbol_pure,
                source='Alpha Vantage (Backup)',
                defaults={
                    'mercado': data.get('Exchange', 'N/A'),
                    'analyst_target_price': data.get('AnalystTargetPrice', '0'),
                    'current_price': data.get('AnalystTargetPrice', '0'),
                    'recommendation': 'N/A',
                    'last_updated': last_updated,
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
            self.stdout.write(
                self.style.SUCCESS(f'✓ AV Fundamentals actualizado para {symbol}')
            )

        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f'✗ Error AV Fundamentals {symbol}: {str(e)}')
            )