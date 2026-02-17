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

# ============================================================================
# CONFIGURACIÓN GLOBAL DE KEYS Y PROXIES
# ============================================================================

# settings.API_ALPHA debe ser una LISTA: ['key1', 'key2', 'key3', ...]
# settings.API_FINNHUB puede ser string o lista

FINNHUB_KEY = settings.API_FINNHUB
ALL_ALPHA_KEYS = settings.API_ALPHA  # Lista de keys

print("Iniciando FinBERT...")
nlp = pipeline("sentiment-analysis", model='ProsusAI/finbert')


class KeyRotator:
    """
    Maneja la rotación de API keys de forma limpia.
    Reemplaza las variables globales que tenías.
    """
    def __init__(self, keys: list, name: str):
        # Si recibe un string en vez de lista, lo convierte
        if isinstance(keys, str):
            keys = [keys]
        self.keys = keys
        self.name = name
        self._index = 0
        self._failed = set()

    def get(self) -> str:
        """Devuelve la key activa actual"""
        available = [k for k in self.keys if k not in self._failed]
        if not available:
            print(f"⚠️  Todas las keys de {self.name} fallaron, reseteando...")
            self._failed.clear()
            available = self.keys
        return available[self._index % len(available)]

    def mark_failed(self) -> str:
        """Marca la key actual como fallida y devuelve la siguiente"""
        current = self.get()
        self._failed.add(current)
        self._index += 1
        next_key = self.get()
        print(f"⚠️  Key {self.name} bloqueada → rotando a siguiente ({self._index + 1}/{len(self.keys)})")
        return next_key

    def next(self) -> str:
        """Avanza a la siguiente key sin marcarla como fallida"""
        self._index = (self._index + 1) % len(self.keys)
        return self.get()

    @property
    def current_index(self):
        return self._index % len(self.keys)

    def __str__(self):
        return f"{self.name}: key {self.current_index + 1}/{len(self.keys)}"


class ProxyRotator:
    """
    Maneja la rotación de proxies de forma limpia.
    Reemplaza el loop confuso que tenías.
    """
    def __init__(self, proxies: list):
        self.proxies = proxies
        self._index = 0
        self._failed = set()

    def get(self) -> dict:
        """Devuelve el proxy activo como dict para requests"""
        available = [p for p in self.proxies if p not in self._failed]

        if not available:
            print("⚠️  Todos los proxies fallaron, reseteando...")
            self._failed.clear()
            available = self.proxies

        if not available:
            return {}  # Sin proxy → conexión directa

        proxy = available[self._index % len(available)]
        return {"http": proxy, "https": proxy}

    def mark_failed(self) -> dict:
        """Marca el proxy actual como fallido y devuelve el siguiente"""
        current = self.get()
        if current:
            proxy_url = current.get("http")
            self._failed.add(proxy_url)
            self._index += 1
            print(f"❌ Proxy fallido → rotando ({len(self._failed)} fallidos de {len(self.proxies)})")
        return self.get()

    def next(self) -> dict:
        """Avanza al siguiente proxy sin marcarlo como fallido"""
        self._index = (self._index + 1) % max(len(self.proxies), 1)
        return self.get()

    def __len__(self):
        return len(self.proxies)

    def __str__(self):
        return f"ProxyRotator: {len(self.proxies) - len(self._failed)} disponibles de {len(self.proxies)}"


class Command(BaseCommand):
    help = 'Obtiene datos analíticos y de sentimiento de múltiples fuentes'

    def add_arguments(self, parser):
        parser.add_argument('--symbols', type=str, default='AAPL,MSFT')
        parser.add_argument('--incluir_Y', action='store_true')
        parser.add_argument('--incluir_AV', action='store_true')
        parser.add_argument('--incluir_FH', action='store_true', default=True)
        parser.add_argument('--debug', action='store_true')

    def handle(self, *args, **options):
        # ── Inicializar rotadores ──────────────────────────────────────────
        tmp_proxies = get_working_proxies()
        proxy_list = list(tmp_proxies.keys()) if isinstance(tmp_proxies, dict) else tmp_proxies

        self.proxies = ProxyRotator(proxy_list)
        self.alpha_keys = KeyRotator(ALL_ALPHA_KEYS, "AlphaVantage")

        self.stdout.write(f"Proxies disponibles: {len(self.proxies)}")
        self.stdout.write(str(self.alpha_keys))

        # ── Opciones ──────────────────────────────────────────────────────
        symbols = [s.strip() for s in options['symbols'].split(',')]
        incluir_Y = options.get("incluir_Y", False)
        incluir_AV = options.get("incluir_AV", False)
        incluir_FH = options.get("incluir_FH", True)
        self.debug = options.get("debug", False)

        self.stdout.write(self.style.SUCCESS(f"\n{'='*60}"))
        self.stdout.write(self.style.SUCCESS(f"Procesando {len(symbols)} símbolos"))
        self.stdout.write(self.style.SUCCESS(f"Yahoo: {incluir_Y} | AV: {incluir_AV} | Finnhub: {incluir_FH}"))
        self.stdout.write(self.style.SUCCESS(f"{'='*60}\n"))

        if incluir_Y:
            self._process_yahoo_data(symbols)

        if incluir_AV:
            self._process_alpha_vantage_fundamentals(symbols)

        self._process_news_sentiment(symbols, incluir_FH)

        self.stdout.write(self.style.SUCCESS(f"\n✓ Proceso completado"))

    # ============================================================================
    # NOTICIAS Y SENTIMENT
    # ============================================================================

    def _process_news_sentiment(self, symbols: List[str], include_finnhub: bool):
        for symbol in symbols:
            self.stdout.write(f"\n{'-'*60}")
            self.stdout.write(f"📰 {symbol}")

            all_news = self._collect_news(symbol, include_finnhub)

            if not all_news:
                self.stdout.write(self.style.WARNING(f"Sin noticias para {symbol}"))
                continue

            self.stdout.write(f"Encontradas {len(all_news)} noticias")

            saved, errors = 0, 0
            for news_item in all_news:
                if self._process_and_save_news(symbol, news_item):
                    saved += 1
                else:
                    errors += 1

            self.stdout.write(self.style.SUCCESS(f"✓ {symbol}: {saved} guardadas, {errors} errores"))

    def _collect_news(self, symbol: str, include_finnhub: bool) -> List[Dict]:
        news_list = []

        av_news = self._get_alpha_vantage_news(symbol)
        if av_news:
            news_list.extend(av_news)
            if self.debug:
                self.stdout.write(f"  • AV: {len(av_news)} noticias")

        if include_finnhub:
            fh_news = self._get_finnhub_news(symbol)
            if fh_news:
                news_list.extend(fh_news)
                if self.debug:
                    self.stdout.write(f"  • Finnhub: {len(fh_news)} noticias")

        # Deduplicar por URL
        seen = set()
        unique = []
        for news in news_list:
            url = news.get('url')
            if url and url not in seen:
                seen.add(url)
                unique.append(news)

        return unique

    def _get_alpha_vantage_news(self, symbol: str) -> List[Dict]:
        try:
            response = self.fetch_alpha_vantage_news(symbol)

            if not isinstance(response, dict) or response.get('error'):
                self.stdout.write(self.style.WARNING(
                    f"  ⚠ AV: {response.get('message', 'Error') if isinstance(response, dict) else 'Error'}"
                ))
                return []

            feed = response.get('data', [])
            if not isinstance(feed, list):
                return []

            normalized = []
            for item in feed:
                try:
                    normalized.append({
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
                    })
                except Exception as e:
                    if self.debug:
                        self.stdout.write(f"  ⚠ Error normalizando item AV: {str(e)}")
                    continue

            return normalized

        except Exception as e:
            self.stdout.write(self.style.ERROR(f"  ✗ Error AV news {symbol}: {str(e)}"))
            if self.debug:
                self.stdout.write(traceback.format_exc())
            return []

    def _get_finnhub_news(self, symbol: str) -> List[Dict]:
        try:
            response = self.fetch_finnhub_news(symbol)

            if not response or not isinstance(response, list):
                return []

            normalized = []
            for item in response:
                try:
                    normalized.append({
                        'titulo': item.get('title', item.get('headline', 'Sin título')),
                        'resumen': item.get('summary', ''),
                        'url': item.get('url'),
                        'source': 'Finnhub',
                        'time_published': item.get('time_published'),
                        'av_sentiment': None,
                        'av_overall_sentiment': None
                    })
                except Exception as e:
                    if self.debug:
                        self.stdout.write(f"  ⚠ Error normalizando item FH: {str(e)}")
                    continue

            return normalized

        except Exception as e:
            self.stdout.write(self.style.ERROR(f"  ✗ Error Finnhub news {symbol}: {str(e)}"))
            return []

    def _process_and_save_news(self, symbol: str, news: Dict) -> bool:
        try:
            titulo = news['titulo']
            resumen = news['resumen']
            texto = (resumen if resumen.strip() else titulo)[:512]

            local_prediction = nlp(texto)[0]

            av_sent = news.get('av_sentiment')
            av_overall = news.get('av_overall_sentiment')

            if av_sent and av_sent['relevance'] > 0.5:
                final_label = av_sent['label']
                final_score = av_sent['score']
                analysis_source = 'AlphaVantage-Ticker'
                confidence = av_sent['relevance']
            elif av_overall and av_overall.get('label'):
                final_label = av_overall['label']
                final_score = av_overall['score']
                analysis_source = 'AlphaVantage-Overall'
                confidence = 0.5
            else:
                final_label = local_prediction['label']
                final_score = local_prediction['score']
                analysis_source = 'FinBERT-Local'
                confidence = local_prediction['score']

            # ── FIX: update_or_create por url + ticker (no solo url) ──────
            obj, created = SentimentData.objects.update_or_create(
                url=news['url'],
                ticker=symbol,          # ← CLAVE: evita duplicados por ticker
                defaults={
                    'news_title': titulo,
                    'summary': resumen,
                    'sentiment_label': final_label,
                    'sentiment_score': final_score,
                    'analysis_source': analysis_source,
                    'confidence_score': confidence,
                    'av_sentiment_label': av_sent['label'] if av_sent else None,
                    'av_sentiment_score': av_sent['score'] if av_sent else None,
                    'av_relevance_score': av_sent['relevance'] if av_sent else None,
                    'av_overall_label': av_overall['label'] if av_overall else None,
                    'av_overall_score': av_overall['score'] if av_overall else None,
                    'local_sentiment_label': local_prediction['label'],
                    'local_sentiment_score': local_prediction['score'],
                    'analyzed_text_type': 'summary' if resumen.strip() else 'title',
                    'source': news['source'],
                    'time_published': news['time_published'] or datetime.now(),
                }
            )

            if self.debug:
                action = "✚ nueva" if created else "↻ actualizada"
                conf_icon = '✓' if confidence > 0.6 else '~'
                self.stdout.write(
                    f"  {conf_icon} {titulo[:55]}... ({final_label}, {confidence:.2f}) [{action}]"
                )

            return True

        except Exception as e:
            self.stdout.write(self.style.ERROR(f"  ✗ Error procesando noticia: {str(e)}"))
            if self.debug:
                self.stdout.write(traceback.format_exc())
            return False

    # ============================================================================
    # FUNDAMENTALES
    # ============================================================================

    def _process_yahoo_data(self, symbols: List[str]):
        self.stdout.write(f"\n{'='*60}")
        self.stdout.write("📊 Yahoo Finance")
        self.stdout.write(f"{'='*60}")

        for symbol in symbols:
            try:
                self.fetch_yahoo_data(symbol)
                time.sleep(random.uniform(2, 5))
            except Exception as e:
                self.stdout.write(self.style.ERROR(f"✗ Yahoo {symbol}: {str(e)}"))

    def _process_alpha_vantage_fundamentals(self, symbols: List[str]):
        """
        Procesa fundamentales de AV rotando keys Y proxies correctamente.
        """
        self.stdout.write(f"\n{'='*60}")
        self.stdout.write("📊 Alpha Vantage Fundamentals")
        self.stdout.write(f"{'='*60}")

        if not symbols:
            symbols = AnalystData.objects.filter(
                numberOfAnalystOpinions__gt=25,
                recommendationMean__lte=100.0
            ).order_by('-recommendationMean').values_list('symbol', flat=True)[:25]

        for symbol in symbols:
            success = False
            attempts = 0
            max_attempts = len(self.alpha_keys.keys) * 2  # Intentar con cada key 2 veces
            if symbol > 'AMAT':
                api_key = self.alpha_keys.get()
                proxy = self.proxies.next()  # Rotar proxy en cada intento
                while not success and attempts < max_attempts:
                    attempts += 1

                    self.stdout.write(
                        f"  {symbol} → key {self.alpha_keys.current_index + 1}, "
                        f"proxy: {list(proxy.values())[0] if proxy else 'directo'}"
                    )

                    try:
                        result = None
                        result = self.fetch_alpha_vantage_fundamentals(symbol, api_key, proxy)

                        if result == "tope_25":
                            # Límite de requests → rotar key y esperar
                            self.stdout.write(self.style.WARNING(f"  ⚠ Key bloqueada, rotando..."))
                            self.alpha_keys.mark_failed()
                            api_key = self.alpha_keys.get()
                            proxy = self.proxies.next()  # Rotar proxy en cada intento

                            time.sleep(2)
                            continue

                        elif result == "sin_datos":
                            # No hay datos para este símbolo, saltar
                            self.stdout.write(self.style.WARNING(f"  ⚠ Sin datos para {symbol}"))
                            success = True  # No reintentar

                        else:
                            # Éxito
                            success = True
                            time.sleep(random.uniform(12, 15))

                    except Exception as e:
                        self.stdout.write(self.style.ERROR(f"  ✗ {symbol}: {str(e)}"))
                        self.proxies.mark_failed()  # El proxy falló, marcar y rotar

                if not success:
                    self.stdout.write(self.style.ERROR(f"  ✗ {symbol}: máximo de intentos alcanzado"))

    # ============================================================================
    # FETCH FUNCTIONS
    # ============================================================================

    def fetch_finnhub_news(self, symbol):
        try:
            hoy = datetime.now().strftime('%Y-%m-%d')
            hace_3_dias = (datetime.now() - timedelta(days=3)).strftime('%Y-%m-%d')
            url = (
                f'https://finnhub.io/api/v1/company-news?'
                f'symbol={symbol}&from={hace_3_dias}&to={hoy}&token={FINNHUB_KEY}'
            )

            proxy = self.proxies.next()
            res = requests.get(url, proxies=proxy or None, timeout=10)
            data = res.json()

            if not isinstance(data, list):
                return []

            formatted = []
            for item in data[:10]:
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
                self.stdout.write(f"Error Finnhub: {str(e)}")
            return []

    def fetch_alpha_vantage_news(self, symbol="AAPL"):
        """
        Obtiene noticias de AV rotando key automáticamente si hay bloqueo.
        """
        try:
            api_key = self.alpha_keys.get()
            proxy = self.proxies.next()

            url = (
                f'https://www.alphavantage.co/query?'
                f'function=NEWS_SENTIMENT&tickers={symbol}&apikey={api_key}'
            )

            response = requests.get(url, proxies=proxy or None, timeout=10).json()

            # Límite de requests → rotar key y reintentar UNA vez
            if 'Information' in response or 'Note' in response:
                error_msg = response.get('Information') or response.get('Note')
                self.stdout.write(self.style.WARNING(f"  ⚠ AV key bloqueada, rotando..."))

                nueva_key = self.alpha_keys.mark_failed()
                nuevo_proxy = self.proxies.next()

                url = url.replace(api_key, nueva_key)
                response = requests.get(url, proxies=nuevo_proxy or None, timeout=10).json()

                # Si sigue fallando
                if 'Information' in response or 'Note' in response:
                    return {'error': True, 'message': 'Todas las keys de AV bloqueadas'}

            if 'feed' not in response:
                return {'error': True, 'message': f'Sin datos para {symbol}'}

            return {'error': False, 'data': response['feed']}

        except Exception as e:
            return {'error': True, 'message': str(e)}

    def fetch_alpha_vantage_fundamentals(self, symbol, api_key, proxy=None):
        """
        Obtiene fundamentales de AV.
        Retorna: None (éxito), "tope_25" (bloqueado), "sin_datos" (sin info)
        """
        try:
            symbol_pure = symbol.split(":")[-1] if ":" in symbol else symbol
            url = (
                f'https://www.alphavantage.co/query?'
                f'function=OVERVIEW&symbol={symbol_pure}&apikey={api_key}'
            )

            response = requests.get(url, proxies=proxy or None, timeout=10)
            data = response.json()

            # Detectar bloqueo
            if 'Information' in data or 'Note' in data:
                return "tope_25"

            if not data or "Symbol" not in data:
                return "sin_datos"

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
            self.stdout.write(self.style.SUCCESS(f'  ✓ AV Fundamentals: {symbol}'))
            return None  # Éxito

        except Exception as e:
            self.stdout.write(self.style.ERROR(f'  ✗ AV Fundamentals {symbol}: {str(e)}'))
            raise  # Dejar que el caller maneje el retry

    def fetch_yahoo_data(self, symbol):
        try:
            if isinstance(symbol, str) and ":" in symbol:
                symbol = symbol.split(":")[-1]

            session = requests.Session(impersonate="chrome")
            stock = yf.Ticker(symbol, session=session)
            info = stock.info

            mercado = info.get('fullExchangeName', 'N/A').upper()
            if mercado in ['NASDAQGS', 'NASDAQCM', 'NASDAQGM']:
                mercado = 'NASDAQ'

            target_data = stock.analyst_price_targets
            reco = self.get_latest_recommendation(stock)
            last_updated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            if target_data:
                columnas = reco.columns if hasattr(reco, 'columns') else []
                periodo_0 = periodo_1 = periodo_2 = periodo_3 = ""

                if hasattr(reco, 'iterrows'):
                    for index, row in reco.iterrows():
                        fila = {col: row[col] for col in columnas}
                        if index == 0:
                            periodo_0 = [fila]
                        elif index == 1:
                            periodo_1 = [fila]
                        elif index == 2:
                            periodo_2 = [fila]
                        elif index == 3:
                            periodo_3 = [fila]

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
                self.stdout.write(self.style.SUCCESS(f'  ✓ Yahoo: {symbol}'))

        except Exception as e:
            self.stdout.write(self.style.ERROR(f'  ✗ Yahoo {symbol}: {str(e)}'))
            raise

    def get_latest_recommendation(self, stock):
        try:
            rec = stock.recommendations
            if rec is None or rec.empty:
                return 'N/A'
            return rec.iloc[-4:]
        except:
            return 'N/A'

    # ============================================================================
    # HELPERS
    # ============================================================================

    def _parse_av_time(self, time_str: str) -> datetime:
        try:
            if not time_str:
                return datetime.now()
            return datetime.strptime(time_str, '%Y%m%dT%H%M%S')
        except:
            return datetime.now()

    def _extract_av_sentiment(self, news_item: Dict, symbol: str) -> Optional[Dict]:
        try:
            ticker_sentiments = news_item.get('ticker_sentiment', [])
            if not ticker_sentiments:
                return None

            for ts in ticker_sentiments:
                if ts.get('ticker') == symbol:
                    return {
                        'label': ts.get('ticker_sentiment_label', 'Neutral'),
                        'score': float(ts.get('ticker_sentiment_score', 0)),
                        'relevance': float(ts.get('relevance_score', 0))
                    }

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