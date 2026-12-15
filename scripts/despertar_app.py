"""Abre la app de Streamlit Cloud y, si está dormida, pulsa el botón para despertarla.

Lo ejecuta GitHub Actions cada pocas horas (ver .github/workflows/mantener-despierta.yml).
La dirección de la app se toma de la variable de entorno APP_URL.
"""
import os
import sys

from playwright.sync_api import sync_playwright

URL = os.environ.get("APP_URL", "").strip()
if not URL:
    print("Falta la variable APP_URL (Settings → Secrets and variables → Actions → Variables).")
    sys.exit(1)

with sync_playwright() as p:
    navegador = p.chromium.launch()
    pagina = navegador.new_page()
    print(f"Abriendo {URL} ...")
    pagina.goto(URL, wait_until="domcontentloaded", timeout=90_000)
    pagina.wait_for_timeout(8_000)

    boton = pagina.get_by_role("button", name="Yes, get this app back up")
    if boton.count() > 0:
        print("La app estaba dormida. Despertándola...")
        boton.first.click()
        pagina.wait_for_timeout(60_000)  # tiempo para que arranque
        print("Listo, la app debería estar despierta.")
    else:
        print("La app ya estaba despierta.")
        pagina.wait_for_timeout(10_000)  # mantener la visita unos segundos

    navegador.close()
