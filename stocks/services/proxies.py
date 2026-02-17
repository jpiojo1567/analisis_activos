import json
import os
import requests
import time
from concurrent.futures import ThreadPoolExecutor

"""
DATA_DIR = "data"
ARCHIVO_PROXIES = os.path.join(DATA_DIR, "proxies.txt")
with open(ARCHIVO_PROXIES, 'rb') as f:
    proxies_list = json.load(f)
"""

# Lista de proxies (formato IP:Puerto)
"""
proxies_list = [
    "200.174.198.86:8888",
    "27.71.130.116:16000",
    "27.71.138.112:16000",
    # ... (toda tu lista aquí)
    "45.135.139.171:6474"
]
"""

def test_proxy(proxy):
    """Verifica si el proxy es funcional"""
    proxies = {
        "http": f"http://{proxy}",
        "https": f"http://{proxy}"
    }
    proxies = {
        "http": f"{proxy}",
        "https": f"{proxy}"
    }

    try:
        start = time.time()
        response = requests.get(
            "http://httpbin.org/ip", 
            proxies=proxies,
            timeout=5
        )
        latency = int((time.time() - start) * 1000)  # ms
        
        if response.status_code == 200:
            #print(f"✅ {proxy.ljust(22)} | Funcional | {latency}ms | IP: {response.json()['origin']}")
            return True, latency
    except Exception:
        pass
    
    #print(f"❌ {proxy.ljust(22)} | Falló")
    return False, None

def get_working_proxies(max_workers=20):
    """Retorna solo los proxies funcionales con su latencia"""
    proxies_list = descargar_lst_web()

    working = {}
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        results = executor.map(test_proxy, proxies_list)
        
    for proxy, (success, latency) in zip(proxies_list, results):
        if success:
            working[proxy] = latency
    
    return working

def rotate_proxies(working_proxies):
    """Generador para rotar entre proxies funcionales"""
    sorted_proxies = sorted(working_proxies.items(), key=lambda x: x[1])
    while True:
        for proxy, latency in sorted_proxies:
            yield proxy
        time.sleep(0.5)

def descargar_lst_web():
    url = "https://api.proxyscrape.com/v4/free-proxy-list/get?request=get_proxies&skip=0&proxy_format=protocolipport&format=json&limit=200&country=all&ssl=all&anonymity=all&sort=lastchecked&order=desc"

    response = requests.get(url)
    if response.status_code == 200:
        try:
            proxies = response.json()
            lstProxies = []
            for proxie in proxies['proxies']:
                if proxie['alive']:
                    lstProxies.append(proxie['proxy'])
            return lstProxies
        except ValueError:
            print("⚠️ La respuesta no es un JSON válido:")
            print(response.text)
            return None
    else:
        print(f"⚠️ Error HTTP {response.status_code}")
        return None


def main():
    # Paso 1: Probar todos los proxies
    print("\n" + "="*50)
    print("TESTEANDO PROXIES".center(50))
    print("="*50)
    working_proxies = get_working_proxies()
    
    if not working_proxies:
        print("\n⚠️ No se encontraron proxies funcionales")
        return
    
    # Paso 2: Usar solo los funcionales
    print("\n" + "="*50)
    print(f"🔎 PROXIES FUNCIONALES ENCONTRADOS: {len(working_proxies)}".center(50))
    print("="*50)
    proxy_rotator = rotate_proxies(working_proxies)
    
    # Ejemplo de uso: hacer 5 peticiones rotando proxies
    for i in range(1, 6):
        proxy = next(proxy_rotator)
        print(f"\nPetición #{i} usando proxy: {proxy}")
        proxies = {
            "http": proxy,
            "https": proxy
        }

        try:
            """
            response = requests.get(
                "https://httpbin.org/user-agent",
                proxies={"http": f"http://{proxy}", "https": f"http://{proxy}"},
                timeout=5
            )
            """



            response = requests.get(
                "https://httpbin.org/user-agent",
                proxies=proxies,
                timeout=5
            )

            print(f"Respuesta exitosa: {response.json()['user-agent']}")
        except Exception as e:
            print(f"Error en petición: {str(e)}")

if __name__ == "__main__":
    main()
