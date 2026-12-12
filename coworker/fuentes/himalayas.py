"""Himalayas: API JSON pública. Se filtra por consulta en local."""
from datetime import datetime, timezone

from coworker.fuentes.base import pedir
from coworker.fuentes.remoteok import _coincide
from coworker.modelos import Vacante
from coworker.normalizar import html_a_texto

URL = "https://himalayas.app/jobs/api"
_PER = {"annual": "año", "monthly": "mes", "hourly": "hora", "weekly": "semana"}


def _salario(j: dict) -> str:
    lo, hi = j.get("minSalary"), j.get("maxSalary")
    if not (lo or hi):
        return ""
    return f"{j.get('currency') or 'USD'} {lo or hi}-{hi or lo} /{_PER.get(j.get('salaryPeriod') or 'annual', 'año')}"


def _iso(ts) -> str:
    try:
        return datetime.fromtimestamp(int(ts), timezone.utc).isoformat()
    except (TypeError, ValueError):
        return ""


def parsear(datos: dict) -> list[Vacante]:
    out = []
    for j in datos.get("jobs", []):
        out.append(Vacante(
            fuente="himalayas", id_externo=j.get("guid") or j.get("applicationLink", ""),
            titulo=j.get("title", ""), empresa=(j.get("companyName") or "").strip(),
            url=j.get("applicationLink") or j.get("guid", ""),
            descripcion=html_a_texto(j.get("description", "")),
            ubicacion=", ".join(j.get("locationRestrictions") or []), salario_texto=_salario(j),
            modalidad_texto="remote", publicada=_iso(j.get("pubDate")),
            etiquetas=[str(c) for c in (j.get("categories") or [])]))
    return out


def buscar(consultas: list[str], tope: int = 50) -> list[Vacante]:
    vs = [v for v in parsear(pedir(URL, {"limit": 100}).json()) if _coincide(v, consultas)]
    return vs[:tope]
