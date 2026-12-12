"""Arbeitnow: API JSON pública (job-board-api). Se filtra por consulta en local."""
from datetime import datetime, timezone

from coworker.fuentes.base import pedir
from coworker.fuentes.remoteok import _coincide
from coworker.modelos import Vacante
from coworker.normalizar import html_a_texto

URL = "https://www.arbeitnow.com/api/job-board-api"


def _iso(ts) -> str:
    try:
        return datetime.fromtimestamp(int(ts), timezone.utc).isoformat()
    except (TypeError, ValueError):
        return ""


def parsear(datos: dict) -> list[Vacante]:
    return [Vacante(
        fuente="arbeitnow", id_externo=j["slug"], titulo=j.get("title", ""),
        empresa=(j.get("company_name") or "").strip(), url=j.get("url", ""),
        descripcion=html_a_texto(j.get("description", "")), ubicacion=j.get("location", "") or "",
        modalidad_texto="remote" if j.get("remote") else "", publicada=_iso(j.get("created_at")),
        etiquetas=[str(t) for t in (j.get("tags") or []) + (j.get("job_types") or [])])
        for j in datos.get("data", [])]


def buscar(consultas: list[str], tope: int = 50) -> list[Vacante]:
    vs = [v for v in parsear(pedir(URL).json()) if _coincide(v, consultas)]
    return vs[:tope]
