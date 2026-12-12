"""RemoteOK: feed JSON público (el elemento 0 es el aviso legal). Se filtra por consulta en local."""
import re

from coworker.fuentes.base import pedir
from coworker.modelos import Vacante
from coworker.normalizar import html_a_texto

URL = "https://remoteok.com/api"


def _salario(j: dict) -> str:
    lo, hi = int(j.get("salary_min") or 0), int(j.get("salary_max") or 0)
    if not (lo or hi):
        return ""
    return f"USD {lo or hi}-{hi or lo} /año"   # RemoteOK publica USD anual


def parsear(datos: list) -> list[Vacante]:
    out = []
    for j in datos:
        if "position" not in j:      # cabecera legal
            continue
        out.append(Vacante(
            fuente="remoteok", id_externo=str(j["id"]), titulo=j.get("position", ""),
            empresa=(j.get("company") or "").strip(), url=j.get("url") or j.get("apply_url", ""),
            descripcion=html_a_texto(j.get("description", "")), ubicacion=j.get("location", "") or "",
            salario_texto=_salario(j), modalidad_texto="remote", publicada=j.get("date", ""),
            etiquetas=[str(t) for t in j.get("tags", [])]))
    return out


def _coincide(v: Vacante, consultas: list[str]) -> bool:
    base = f"{v.titulo} {' '.join(v.etiquetas)}".lower()
    return any(all(re.search(rf"\b{re.escape(p)}s?\b", base) for p in q.lower().split()) for q in consultas)


def buscar(consultas: list[str], tope: int = 50) -> list[Vacante]:
    vs = [v for v in parsear(pedir(URL).json()) if _coincide(v, consultas)]
    return vs[:tope]
