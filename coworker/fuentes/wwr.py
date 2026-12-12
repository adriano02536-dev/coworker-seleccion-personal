"""We Work Remotely: feeds RSS públicos por categoría (título "Empresa: Cargo")."""
import xml.etree.ElementTree as ET

from coworker.fuentes.base import pedir
from coworker.fuentes.remoteok import _coincide
from coworker.modelos import Vacante
from coworker.normalizar import html_a_texto

FEEDS = ["https://weworkremotely.com/categories/remote-programming-jobs.rss",
         "https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss",
         "https://weworkremotely.com/categories/remote-devops-sysadmin-jobs.rss"]


def parsear(xml: str | bytes) -> list[Vacante]:
    out = []
    for it in ET.fromstring(xml).iter("item"):
        def g(t):
            return (it.findtext(t) or "").strip()
        empresa, _, titulo = g("title").partition(": ")
        if not titulo:
            empresa, titulo = "", g("title")
        out.append(Vacante(
            fuente="wwr", id_externo=g("guid") or g("link"), titulo=titulo, empresa=empresa,
            url=g("link"), descripcion=html_a_texto(g("description")), ubicacion=g("region"),
            modalidad_texto="remote", publicada=g("pubDate"),
            etiquetas=[g("category")] if g("category") else []))
    return out


def buscar(consultas: list[str], tope: int = 50) -> list[Vacante]:
    vistos: dict[str, Vacante] = {}
    for u in FEEDS:
        for v in parsear(pedir(u).content):
            if _coincide(v, consultas):
                vistos.setdefault(v.id, v)
    return list(vistos.values())[:tope]
