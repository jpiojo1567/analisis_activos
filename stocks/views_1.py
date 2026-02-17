from django.shortcuts import render
from stocks.models import AnalystData

# Create your views here.
def home_view(request):
    symbols = AnalystData.objects.values_list('symbol', flat=True).distinct()
    context = {'symbols': symbols}
    return render(request, 'stocks/home.html', context)

def stock_detail(request, symbol):
    data = AnalystData.objects.filter(symbol=symbol)
    
    # Calcular coincidencias (ej: promedio)
    target_prices = [d.analyst_target_price for d in data]
    average_price = sum(target_prices)/len(target_prices) if target_prices else 0
    
    context = {
        'symbol': symbol,
        'data': data,
        'average_price': average_price
    }
    return render(request, 'stocks/stock_detail.html', context)