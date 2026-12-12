"""Huella empresa+título para detectar la misma vacante publicada en varios portales."""
import re

from rapidfuzz import fuzz

from .normalizar import plano

UMBRAL_EMPRESA = 90
UMBRAL_TITULO = 88

_SUFIJOS = re.compile(r"\b(?:inc|llc|ltd|ltda|corp|corporation|co|gmbh|sa|sac|saa|srl|sas|bv|plc|limited)\b")
_RUIDO_TITULO = re.compile(
    r"\([^)]*\)|\[[^\]]*\]|\b(?:remote|remoto|hybrid|hibrido|latam|worldwide|anywhere|full[\s-]?time|"
    r"part[\s-]?time|contract|contrato)\b")


def _limpiar(t: str) -> str:
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def norm_empresa(empresa: str) -> str:
    return _limpiar(_SUFIJOS.sub(" ", _limpiar(plano(empresa))))


def norm_titulo(titulo: str) -> str:
    return _limpiar(_RUIDO_TITULO.sub(" ", plano(titulo)))


def huella(empresa: str, titulo: str) -> str:
    return f"{norm_empresa(empresa)}|{norm_titulo(titulo)}"


def misma_vacante(h1: str, h2: str) -> bool:
    e1, t1 = h1.split("|", 1)
    e2, t2 = h2.split("|", 1)
    if not e1 or not e2 or not t1 or not t2:
        return False
    return fuzz.ratio(e1, e2) >= UMBRAL_EMPRESA and fuzz.token_sort_ratio(t1, t2) >= UMBRAL_TITULO
