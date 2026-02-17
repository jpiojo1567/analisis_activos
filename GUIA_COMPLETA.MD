# GUÍA COMPLETA: MEJORAS AL SISTEMA DE ANÁLISIS DE SENTIMENT

## 📋 TABLA DE CONTENIDOS

1. [Resumen de Cambios](#resumen-de-cambios)
2. [Por Qué Estos Cambios](#por-qué-estos-cambios)
3. [Instalación Paso a Paso](#instalación-paso-a-paso)
4. [Nuevas Funcionalidades](#nuevas-funcionalidades)
5. [Cómo Usar el Sistema](#cómo-usar-el-sistema)
6. [Análisis de Resultados](#análisis-de-resultados)
7. [Respuestas a Tus Problemas](#respuestas-a-tus-problemas)
8. [Próximos Pasos](#próximos-pasos)

---

## 🔄 RESUMEN DE CAMBIOS

### Problemas que tenías:
1. ❌ Código difícil de debuggear (todo en un solo loop)
2. ❌ Ignorabas el análisis de Alpha Vantage (¡ya pagás por eso!)
3. ❌ Solo analizabas títulos (clickbait) en vez de resúmenes
4. ❌ No podías comparar qué fuente es más precisa
5. ❌ Errores de sintaxis en el guardado de datos
6. ❌ No había forma de identificar señales de trading claras

### Soluciones implementadas:
1. ✅ Código modular y fácil de entender
2. ✅ Usa AMBOS análisis: Alpha Vantage + FinBERT local
3. ✅ Analiza resúmenes cuando están disponibles
4. ✅ Guarda ambos análisis para comparar después
5. ✅ Sintaxis correcta de Python (sin operadores ternarios de JavaScript)
6. ✅ Sistema de confianza y relevancia para filtrar ruido
7. ✅ Herramientas de análisis para generar señales de trading

---

## 🤔 POR QUÉ ESTOS CAMBIOS

### 1. Alpha Vantage ya hace el trabajo pesado

**Lo que estabas haciendo:**
```python
# Solo usabas FinBERT en el título
prediction_ia = nlp(titulo[:512])[0]
sentiment_label = prediction_ia['label']
```

**Por qué está mal:**
- Alpha Vantage YA analiza cada noticia con su propio modelo
- Te da un score de relevancia por ticker
- Estabas pagando por ese análisis y lo ignorabas

**Lo que hacemos ahora:**
```python
# Si AV tiene alta relevancia (>0.5), usamos su análisis
if av_sentiment and av_sentiment['relevance'] > 0.5:
    final_label = av_sentiment['label']
    final_score = av_sentiment['score']
else:
    # Caso contrario, usamos FinBERT
    final_label = local_prediction['label']
    final_score = local_prediction['score']
```

**Resultado:** Mejor precisión usando el mejor análisis disponible para cada noticia.

---

### 2. Títulos vs Resúmenes

**Problema:**
```python
# Analizabas solo el título
prediction_ia = nlp(titulo[:512])[0]
```

**Por qué es un problema:**
- Los títulos están diseñados para clickbait
- "Apple CRASHES after earnings!" puede ser solo -2%
- El resumen tiene contexto real

**Solución:**
```python
# Analiza el resumen si existe, sino el título
texto_para_analisis = resumen if resumen.strip() else titulo
```

**Resultado:** Análisis más preciso basado en contexto real.

---

### 3. Guardar ambos análisis

**Lo que hacemos:**
```python
# Guardamos TODO para comparar después
defaults={
    # El análisis final (el que decides usar)
    'sentiment_label': final_label,
    'sentiment_score': final_score,
    'analysis_source': 'AlphaVantage' o 'FinBERT-Local',
    
    # Análisis de Alpha Vantage
    'av_sentiment_label': av_sent['label'],
    'av_sentiment_score': av_sent['score'],
    'av_relevance_score': av_sent['relevance'],
    
    # Análisis de FinBERT
    'local_sentiment_label': local_prediction['label'],
    'local_sentiment_score': local_prediction['score'],
}
```

**Por qué es importante:**
- Podés comparar qué fuente es más precisa
- Podés ajustar tu estrategia basado en datos históricos
- Podés detectar cuándo ambos coinciden (señal más fuerte)

---

## 📦 INSTALACIÓN PASO A PASO

### Paso 1: Actualizar el modelo

```python
# En stocks/models.py, actualizar SentimentData con los nuevos campos
# Ver archivo: model_updates_sentimentdata.py
```

### Paso 2: Crear la migración

```bash
python manage.py makemigrations
python manage.py migrate
```

### Paso 3: Reemplazar el comando

```bash
# Guardar tu comando actual como backup
cp stocks/management/commands/tu_comando.py stocks/management/commands/tu_comando_backup.py

# Reemplazar con la nueva versión
cp management_command_refactored.py stocks/management/commands/tu_comando.py
```

### Paso 4: Probar con un ticker

```bash
# Modo normal
python manage.py tu_comando --symbols=AAPL --incluir_FH

# Modo debug (muestra más información)
python manage.py tu_comando --symbols=AAPL,MSFT --incluir_FH --debug
```

---

## 🚀 NUEVAS FUNCIONALIDADES

### 1. Sistema de Confianza

Cada noticia ahora tiene un `confidence_score` que indica qué tan confiable es el análisis:

- **Alta confianza (>0.7)**: Alpha Vantage con alta relevancia O FinBERT con alta probabilidad
- **Media confianza (0.5-0.7)**: Análisis menos certero pero útil
- **Baja confianza (<0.5)**: Ruido, mejor ignorar

**Uso:**
```python
# Solo noticias de alta confianza
high_quality = SentimentData.objects.filter(confidence_score__gte=0.7)
```

---

### 2. Score de Relevancia

Alpha Vantage te dice qué tan relevante es una noticia para cada ticker (0 a 1):

- **Alta relevancia (>0.7)**: La noticia es específica del ticker
- **Media relevancia (0.4-0.7)**: Mención pero no es el foco
- **Baja relevancia (<0.4)**: Apenas se menciona

**Uso:**
```python
# Noticias realmente importantes para AAPL
important = SentimentData.objects.filter(
    ticker='AAPL',
    av_relevance_score__gte=0.7
)
```

---

### 3. Análisis de Tendencias

```python
from sentiment_analysis import SentimentAnalyzer

analyzer = SentimentAnalyzer()

# Ver la tendencia de AAPL en las últimas 24 horas
trend = analyzer.get_sentiment_trend('AAPL', periods=4, hours_per_period=6)

# Detectar cambios significativos
shift = analyzer.detect_sentiment_shift('AAPL', threshold=0.3)

if shift['is_significant']:
    print(f"⚠️ ALERTA: {shift['direction']} shift de {shift['shift']:.2f}")
```

---

### 4. Señales de Trading

```python
# Obtener señales basadas en alta confianza y relevancia
signals = analyzer.get_trading_signals(
    min_confidence=0.7,
    min_relevance=0.7,
    hours=24
)

for ticker, data in signals.items():
    if len(data['bullish']) > len(data['bearish']):
        print(f"📈 {ticker}: BULLISH ({len(data['bullish'])} noticias)")
    elif len(data['bearish']) > len(data['bullish']):
        print(f"📉 {ticker}: BEARISH ({len(data['bearish'])} noticias)")
```

---

### 5. Score de Consenso

Combina todas las noticias recientes en un solo score ponderado:

```python
consensus = analyzer.get_consensus_score('AAPL', hours=24)

print(f"{consensus['ticker']}: {consensus['consensus_score']:.3f}")
print(f"Interpretación: {consensus['interpretation']}")
# Ej: "AAPL: 0.623 - Strongly Bullish"
```

---

## 💡 CÓMO USAR EL SISTEMA

### Escenario 1: Revisión Matutina

```bash
# 1. Ejecutar el comando para actualizar datos
python manage.py tu_comando --symbols=AAPL,MSFT,GOOGL,TSLA --incluir_FH --debug

# 2. Ejecutar análisis
python manage.py shell < sentiment_analysis.py
```

Esto te da:
- Sentiment general de cada ticker
- Cambios significativos en las últimas horas
- Señales de trading específicas

---

### Escenario 2: Investigar un Ticker Específico

```python
from sentiment_analysis import SentimentAnalyzer

analyzer = SentimentAnalyzer()

# Análisis completo de AAPL
ticker = 'AAPL'

# 1. Sentiment actual
consensus = analyzer.get_consensus_score(ticker, hours=24)
print(f"Score: {consensus['consensus_score']:.3f} ({consensus['interpretation']})")

# 2. Tendencia
trend = analyzer.get_sentiment_trend(ticker, periods=4, hours_per_period=6)
for period in trend:
    print(f"Período {period['period']}: {period['avg_score']:.3f} ({period['count']} noticias)")

# 3. Cambios recientes
shift = analyzer.detect_sentiment_shift(ticker)
if shift['is_significant']:
    print(f"⚠️ Cambio significativo: {shift['direction']} ({shift['shift']:+.3f})")

# 4. Noticias específicas de alta calidad
from stocks.models import SentimentData
from django.utils import timezone
from datetime import timedelta

important_news = SentimentData.objects.filter(
    ticker=ticker,
    time_published__gte=timezone.now() - timedelta(hours=24),
    confidence_score__gte=0.7,
    av_relevance_score__gte=0.7
).order_by('-time_published')

for news in important_news[:5]:
    print(f"\n{news.news_title}")
    print(f"Sentiment: {news.sentiment_label} ({news.sentiment_score:+.3f})")
    print(f"Confianza: {news.confidence_score:.2f} | Relevancia: {news.av_relevance_score:.2f}")
```

---

### Escenario 3: Comparar Fuentes

```python
# Ver qué tan bien coinciden AV y FinBERT
comparison = analyzer.compare_sources(ticker='AAPL', days=7)

print(f"Tasa de acuerdo: {comparison['agreement_rate']:.1f}%")

# Si es >70%, ambas fuentes son confiables
# Si es <50%, hay problemas - revisar casos específicos
```

---

## 📊 ANÁLISIS DE RESULTADOS

### Interpretar el Sentiment Score

```
Score > +0.5  : Strongly Bullish  → Considerar posición larga
Score +0.2 a +0.5 : Bullish      → Bullish pero con cautela
Score -0.2 a +0.2 : Neutral      → Sin señal clara
Score -0.5 a -0.2 : Bearish      → Bearish pero con cautela
Score < -0.5  : Strongly Bearish → Considerar salir o posición corta
```

### Combinaciones Importantes

**SEÑAL FUERTE (alta probabilidad):**
```python
# Alta confianza + Alta relevancia + Sentiment extremo
news = SentimentData.objects.filter(
    ticker='AAPL',
    confidence_score__gte=0.8,
    av_relevance_score__gte=0.8,
    sentiment_score__gte=0.6  # o <= -0.6 para bearish
)
```

**SEÑAL DÉBIL (ignorar):**
```python
# Baja confianza o baja relevancia
weak_signals = SentimentData.objects.filter(
    Q(confidence_score__lt=0.5) | Q(av_relevance_score__lt=0.3)
)
# Estas noticias generan ruido, mejor no usarlas
```

**SEÑAL CONTRADICTORIA (precaución):**
```python
# AV y FinBERT no coinciden
# Puede indicar noticia compleja o ambigua
contradictions = SentimentData.objects.filter(
    ticker='AAPL',
    av_sentiment_label__icontains='Bullish',
    local_sentiment_label__icontains='Bearish'
)
```

---

## 🎯 RESPUESTAS A TUS PROBLEMAS

### "Tengo una forma de pensar rebuscada"

**Tu problema:** Probablemente estás sobre-complicando las estrategias.

**Solución:**
1. Empezá simple: Score de consenso > 0.5 = Bullish, < -0.5 = Bearish
2. Agregá filtros de calidad: solo noticias con confidence > 0.7
3. Probá en papel primero antes de tradear real

**Ejemplo de estrategia simple:**
```python
def simple_strategy(ticker):
    """
    Estrategia más simple posible:
    - Consenso bullish + alta confianza = BUY
    - Consenso bearish + alta confianza = SELL
    """
    consensus = analyzer.get_consensus_score(ticker, hours=6)
    
    if consensus['news_count'] < 3:
        return "HOLD"  # No hay suficiente información
    
    score = consensus['consensus_score']
    
    if score > 0.5:
        return "BUY"
    elif score < -0.5:
        return "SELL"
    else:
        return "HOLD"
```

---

### "No obtengo resultados positivos"

**Posibles causas:**

1. **Estás usando todo el ruido:**
   ```python
   # MAL: Usar todas las noticias sin filtrar
   all_news = SentimentData.objects.filter(ticker='AAPL')
   
   # BIEN: Solo alta calidad
   quality_news = SentimentData.objects.filter(
       ticker='AAPL',
       confidence_score__gte=0.7,
       av_relevance_score__gte=0.6
   )
   ```

2. **No estás considerando el timing:**
   ```python
   # El sentiment puede cambiar rápido
   # Últimas 6 horas es más útil que últimas 24 horas
   recent = analyzer.get_consensus_score('AAPL', hours=6)
   ```

3. **No estás validando con volumen:**
   ```python
   # Una sola noticia bullish no es señal
   # Necesitás múltiples noticias coincidiendo
   
   if consensus['news_count'] < 3:
       return "INSUFFICIENT_DATA"
   ```

---

## 🔮 PRÓXIMOS PASOS

### Corto Plazo (Esta semana)

1. **Implementar y probar:**
   - Migrar el modelo
   - Ejecutar el comando con --debug
   - Ver qué datos estás obteniendo

2. **Calibrar los umbrales:**
   ```python
   # Experimentar con estos valores
   MIN_CONFIDENCE = 0.7  # Probar 0.6, 0.7, 0.8
   MIN_RELEVANCE = 0.6   # Probar 0.5, 0.6, 0.7
   HOURS_WINDOW = 6      # Probar 6, 12, 24
   ```

3. **Analizar históricos:**
   ```python
   # Ver cómo se comportaron tus señales en el pasado
   # Backtesting simple
   ```

---

### Mediano Plazo (Próximo mes)

1. **Crear alertas automáticas:**
   ```python
   # Script que corre cada hora y te avisa de cambios significativos
   from django.core.mail import send_mail
   
   for ticker in WATCHLIST:
       shift = analyzer.detect_sentiment_shift(ticker)
       if shift['is_significant']:
           send_mail(
               f'ALERTA: {ticker} - {shift["direction"]}',
               f'Cambio de {shift["shift"]:.2f} detectado',
               'from@example.com',
               ['to@example.com']
           )
   ```

2. **Optimizar estrategia:**
   - Revisar qué tickers dan mejores señales
   - Ajustar umbrales basado en resultados
   - Documentar qué funciona y qué no

3. **Integrar con tu sistema de trading:**
   - Conectar con tu broker API
   - Automatizar órdenes (empezar con paper trading)

---

### Largo Plazo (3-6 meses)

1. **Machine Learning para optimizar:**
   ```python
   # Entrenar un modelo que aprenda:
   # - Qué combinaciones de sentiment + precio funcionan mejor
   # - Qué tickers responden mejor a sentiment
   # - Timing óptimo para entrar/salir
   ```

2. **Expandir fuentes:**
   - Reddit sentiment (wallstreetbets)
   - Twitter sentiment
   - Earnings call transcripts
   - Insider trading data

3. **Crear un producto comercializable:**
   - Dashboard web con señales en tiempo real
   - API de sentiment para otros traders
   - Newsletter automatizado de señales

---

## 📝 COMANDOS ÚTILES DE REFERENCIA

```bash
# Actualizar datos de múltiples tickers
python manage.py tu_comando --symbols=AAPL,MSFT,GOOGL,TSLA --incluir_FH

# Modo debug para ver qué está pasando
python manage.py tu_comando --symbols=AAPL --incluir_FH --debug

# Solo Yahoo Finance (datos fundamentales)
python manage.py tu_comando --symbols=AAPL --incluir_Y

# Solo Alpha Vantage (datos fundamentales)
python manage.py tu_comando --symbols=AAPL --incluir_AV

# Análisis completo
python manage.py shell < sentiment_analysis.py

# Query específica en Django shell
python manage.py shell
>>> from stocks.models import SentimentData
>>> from django.utils import timezone
>>> from datetime import timedelta
>>> SentimentData.objects.filter(
...     ticker='AAPL',
...     time_published__gte=timezone.now() - timedelta(hours=24),
...     confidence_score__gte=0.7
... ).count()
```

---

## 🆘 TROUBLESHOOTING

### Error: "ticker_sentiment object has no attribute 'sentiment_label'"

**Causa:** Estabas usando sintaxis de JavaScript (`?:`) en Python.

**Solución:** Ya está arreglado en el código nuevo. Ahora usa:
```python
av_sent['label'] if av_sent else None
```

### Error: "list index out of range"

**Causa:** Asumiste que `ticker_sentiment` siempre tiene elementos.

**Solución:** El código nuevo valida primero:
```python
if ticker_sentiments and len(ticker_sentiments) > 0:
    # Usar el sentiment
```

### No veo datos en la DB

**Verificar:**
```python
# 1. ¿Se están guardando las noticias?
python manage.py shell
>>> from stocks.models import SentimentData
>>> SentimentData.objects.count()

# 2. ¿Hay errores en el comando?
python manage.py tu_comando --symbols=AAPL --incluir_FH --debug

# 3. ¿Las APIs están respondiendo?
# Revisar los mensajes de WARNING y ERROR en la consola
```

---

## 🎓 CONCLUSIÓN

Este sistema te da:

1. ✅ **Mejor precisión** usando el mejor análisis disponible
2. ✅ **Filtrado de ruido** con confianza y relevancia
3. ✅ **Señales accionables** basadas en consenso
4. ✅ **Herramientas de análisis** para mejorar estrategias
5. ✅ **Código mantenible** fácil de entender y modificar

**Próximo paso inmediato:**
1. Migrar el modelo
2. Ejecutar con 2-3 tickers en modo debug
3. Ver qué datos obtenés
4. Experimentar con los umbrales
5. Documentar qué funciona

¿Dudas? Preguntame lo que necesites.



https://finnhub.io/api/v1/company-news?symbol=PBR&from=2025-12-01&to=2026-02-16&token=d65pmipr01qiish0kln0d65pmipr01qiish0klng

Sin datos AV para
https://www.alphavantage.co/query?function=NEWS_SENTIMENT&tickers=PBR&apikey=IPKLWPBCR587EYI8
https://www.alphavantage.co/query?function=OVERVIEW&tickers=PBR&apikey=IPKLWPBCR587EYI8
