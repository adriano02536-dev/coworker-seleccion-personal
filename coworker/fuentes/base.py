"""Base común de los adaptadores: HTTP educado (UA genérico, pausa, timeout, parada en 429)."""
import random
import time

import requests

UA = "Mozilla/5.0 (compatible; coworker-reclutamiento/1.0)"
TIMEOUT = 20


class Detenido429(Exception):
    """El portal pidió frenar (HTTP 429): se detiene esa fuente, sin reintentos."""


def pedir(url: str, params: dict | None = None, pausa: bool = True, sesion=None) -> requests.Response:
    if pausa:
        time.sleep(random.uniform(1, 3))
    r = (sesion or requests).get(url, params=params, headers={"User-Agent": UA}, timeout=TIMEOUT)
    if r.status_code == 429:
        raise Detenido429(url)
    r.raise_for_status()
    return r
