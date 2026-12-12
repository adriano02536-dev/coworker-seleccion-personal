"""Remotive: API JSON pública (máx. ~4 consultas/día según sus términos; se cita la fuente en la URL)."""
from coworker.fuentes.base import pedir
from coworker.modelos import Vacante
from coworker.normalizar import html_a_texto

URL = "https://remotive.com/api/remote-jobs"


def parsear(datos: dict) -> list[Vacante]:
    out = []
    for j in datos.get("jobs", []):
        out.append(Vacante(
            fuente="remotive", id_externo=str(j["id"]), titulo=j.get("title", ""),
            empresa=(j.get("company_name") or "").strip(), url=j.get("url", ""),
            descripcion=html_a_texto(j.get("description", "")),
            ubicacion=j.get("candidate_required_location", ""), salario_texto=j.get("salary", "") or "",
            modalidad_texto="remote", publicada=j.get("publication_date", ""),
            etiquetas=[str(t) for t in j.get("tags", [])]))
    return out


def buscar(consultas: list[str], tope: int = 50) -> list[Vacante]:
    vistos: dict[str, Vacante] = {}
    for q in consultas:
        for v in parsear(pedir(URL, {"search": q}).json()):
            vistos.setdefault(v.id, v)
    return list(vistos.values())[:tope]
