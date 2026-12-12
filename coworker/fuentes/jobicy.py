"""Jobicy: API JSON pública (v2, un tag por consulta)."""
from coworker.fuentes.base import pedir
from coworker.modelos import Vacante
from coworker.normalizar import html_a_texto

URL = "https://jobicy.com/api/v2/remote-jobs"
_PER = {"yearly": "año", "annual": "año", "monthly": "mes", "weekly": "semana", "hourly": "hora"}


def _salario(j: dict) -> str:
    lo, hi = j.get("salaryMin"), j.get("salaryMax")
    if not (lo or hi):
        return ""
    per = _PER.get(j.get("salaryPeriod") or "yearly", "año")
    return f"{j.get('salaryCurrency') or 'USD'} {lo or hi}-{hi or lo} /{per}"


def parsear(datos: dict) -> list[Vacante]:
    out = []
    for j in datos.get("jobs", []):
        out.append(Vacante(
            fuente="jobicy", id_externo=str(j["id"]), titulo=j.get("jobTitle", ""),
            empresa=(j.get("companyName") or "").strip(), url=j.get("url", ""),
            descripcion=html_a_texto(j.get("jobDescription", "")), ubicacion=j.get("jobGeo", "") or "",
            salario_texto=_salario(j), modalidad_texto="remote", publicada=j.get("pubDate", ""),
            etiquetas=[str(t) for t in (j.get("jobIndustry") or []) + (j.get("jobType") or [])]))
    return out


def buscar(consultas: list[str], tope: int = 50) -> list[Vacante]:
    vistos: dict[str, Vacante] = {}
    for q in consultas:
        for v in parsear(pedir(URL, {"count": 50, "tag": q}).json()):
            vistos.setdefault(v.id, v)
    return list(vistos.values())[:tope]
