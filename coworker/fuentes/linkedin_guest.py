"""LinkedIn invitado: lista pública de búsqueda (sin login). Apagado por defecto; tope de páginas.

Solo lee la lista (título, empresa, ubicación, fecha, URL): no descarga el detalle de cada vacante,
para no generar ruido. Sin descripción, la relevancia se decide por el título.
"""
import re

from selectolax.lexbor import LexborHTMLParser

from coworker.fuentes.base import pedir
from coworker.modelos import Vacante

URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
POR_PAGINA = 10


def parsear(html: str) -> list[Vacante]:
    out = []
    for card in LexborHTMLParser(html).css("div.base-search-card"):
        urn = card.attributes.get("data-entity-urn") or ""
        m = re.search(r"(\d+)$", urn)
        enlace = card.css_first("a.base-card__full-link")
        titulo = card.css_first(".base-search-card__title")
        if not (m and enlace and titulo):
            continue
        empresa = card.css_first(".base-search-card__subtitle")
        lugar = card.css_first(".job-search-card__location")
        fecha = card.css_first("time")
        out.append(Vacante(
            fuente="linkedin_guest", id_externo=m.group(1), titulo=titulo.text(strip=True),
            empresa=empresa.text(strip=True) if empresa else "",
            url=(enlace.attributes.get("href") or "").split("?")[0],
            ubicacion=lugar.text(strip=True) if lugar else "",
            publicada=(fecha.attributes.get("datetime") or "") if fecha else ""))
    return out


def buscar(consultas: list[str], tope: int = 50, max_paginas: int = 2) -> list[Vacante]:
    vistos: dict[str, Vacante] = {}
    for q in consultas:
        for pag in range(min(max_paginas, 2)):          # regla 2: nunca más de 2 páginas
            params = {"keywords": q, "f_WT": 2, "start": pag * POR_PAGINA}   # f_WT=2: remoto
            vs = parsear(pedir(URL, params).text)
            for v in vs:
                vistos.setdefault(v.id, v)
            if len(vs) < POR_PAGINA:
                break
    return list(vistos.values())[:tope]
