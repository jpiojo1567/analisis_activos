from django.core.management.base import BaseCommand
from stocks.models import AnalystData, SentimentData
from django.conf import settings

import yfinance as yf
import requests


class Command(BaseCommand):
    help = 'Fetch analyst data from multiple sources'
    
    API_FMP = ''

    def handle(self, *args, **options):
        self.fetch_yahoo_data('AAPL')
        self.fetch_alpha_vantage_data('AAPL')  # Necesitarás API key

    def fetch_yahoo_data(self, symbol):
        stock = yf.Ticker(symbol)
        try:
            target_price = stock.analyst_price_target['targetMean']
            recommendation = stock.recommendations.iloc[-1]['Firm'] if not stock.recommendations.empty else 'N/A'
            
            AnalystData.objects.update_or_create(
                symbol=symbol,
                source='Yahoo Finance',
                defaults={
                    'analyst_target_price': target_price,
                    'recommendation': recommendation
                }
            )
        except Exception as e:
            self.stdout.write(f"Error con {symbol}: {e}")

    @staticmethod  # <---- Esto permite llamarlo sin instanciar la clase
    def fetch_alpha_vantage_data(symbol='AAPL'):
        api_key = settings.API_ALPHA
        funcion = 'NEWS_SENTIMENT'
        symbol = "AAPL,MCD"
        url = f'https://www.alphavantage.co/query?function={funcion}&tickers={symbol}&apikey={api_key}'
        try:
            response = requests.get(url).json()
            print("Respuesta completa de la API:", response)  # Para debug
            
            # Extraer y procesar los sentimientos
            feed_data = response.get('feed', [])
            if feed_data == []:
                rta = response
                return f"Error: {rta}"
            
            filtered_sentiments = []
            for news_item in feed_data:
                ticker_sentiments = news_item.get('ticker_sentiment', [])
                n = 0
                score = 0
                for sentiment in ticker_sentiments:
                    # Filtrar por el símbolo y label específico
                    score += sentiment.get('ticker_sentiment_score',0)
                    n += 1
                prom_score = score / (n-1)
                filtered_sentiments.append({
                    'ticker': symbol,
                    'label': sentiment.get('ticker_sentiment_label'),
                    'score': prom_score,
                    'relevance': float(sentiment.get('relevance_score')),
                })
            
            # Guardar en base de datos (ejemplo)
            for item in filtered_sentiments:
                SentimentData.objects.update_or_create(
                    ticker=item['ticker'],
                    news_title=item['news_title'],
                    defaults={
                        'sentiment_label': item['label'],
                        'sentiment_score': item['score'],
                        'source': item['source']
                    }
                )
                
            return filtered_sentiments
            
        except Exception as e:
            print(f"Error procesando NEWS_SENTIMENT: {str(e)}")
            return []
    
    def fetch_FMP(self, symbol=None):
        api_key = self.API_FMP
        url = f'https://www.alphavantage.co/query?function=OVERVIEW&symbol={symbol}&apikey={api_key}'
        
        response = requests.get(url).json()
        target_price = response.get('AnalystTargetPrice', None)

