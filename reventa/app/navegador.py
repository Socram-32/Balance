"""Descarga páginas con un Chromium real (Playwright) para sitios que cargan con JavaScript."""
import time

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")


class Navegador:
    def __init__(self, scrolls=4, espera=1.5):
        self.scrolls, self.espera, self._p, self._b = scrolls, espera, None, None

    def _iniciar(self):
        from playwright.sync_api import sync_playwright
        self._p = sync_playwright().start()
        self._b = self._p.chromium.launch(headless=True)
        self._ctx = self._b.new_context(locale="es-MX", user_agent=UA, timezone_id="America/Tijuana",
                                        viewport={"width": 1366, "height": 900})

    def descargar(self, url):
        if not self._b:
            self._iniciar()
        pg = self._ctx.new_page()
        try:
            pg.goto(url, wait_until="domcontentloaded", timeout=45000)
            for _ in range(self.scrolls):
                pg.mouse.wheel(0, 3000)
                time.sleep(self.espera)
            return pg.content()
        finally:
            pg.close()

    def cerrar(self):
        if self._b:
            self._b.close()
            self._p.stop()
            self._b = None
