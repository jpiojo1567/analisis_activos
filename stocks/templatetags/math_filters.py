from django import template

register = template.Library()

@register.filter
def multiply(value, arg):
    """Multiplica dos valores"""
    try:
        return float(value) * float(arg)
    except (ValueError, TypeError):
        return 0

@register.filter(name='porcentaje')
def porcentaje(val, total):
    """Calcula el porcentaje de """
    if not val or not total:
        return 0
    porcentaje = (val/total)*100
    return porcentaje
