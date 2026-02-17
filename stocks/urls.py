from django.urls import path
from . import views

urlpatterns = [
    path('', views.home_view, name='home'),
    path('stocks/details/<str:symbol>/', views.stock_detail, name='stock_detail'),
    path('stocks/analysis/<str:symbol>/', views.stock_analysis, name='stock_analysis'),
    # Vista mejorada (para testing)
    path('stocks/analysis/<str:symbol>/v2/', views.symbol_detail_view, name='symbol_detail_v2'),
    path('stocks/upload/', views.upload_file, name='upload_file'),
    path('uploaded-files/', views.uploaded_files, name='uploaded_files'),
    path('stocks/chart', views.chart_periodos, name='uploaded_files'),
    path('stocks/plotly_charts', views.plotly_chart_view, name='uploaded_files'),
    path('stocks/fox', views.fox_view, name='fox'),
]
