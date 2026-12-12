"""Get on Board: API JSON pública v0 (salario mensual en USD)."""
import json
from datetime import datetime, timezone

from coworker.fuentes.base import pedir
from coworker.modelos import Vacante
from coworker.normalizar import html_a_texto

URL = "https://www.getonbrd.com/api/v0/search/jobs"


def _iso(ts) -> str:
    try:
        return datetime.fromtimestamp(int(ts), timezone.utc).isoformat()
    except (TypeError, ValueError):
        return ""


def parsear(datos: dict) -> list[Vacante]:
    out = []
    for j in datos.get("data", []):
        a = j.get("attributes", {})
        emp = (((a.get("company") or {}).get("data") or {}).get("attributes") or {}).get("name", "")
        lo, hi = a.get("min_salary"), a.get("max_salary")
        desc = "\n".join(html_a_texto(a.get(c) or "") for c in ("description", "functions", "benefits", "desirable"))
        out.append(Vacante(
            fuente="getonbrd", id_externo=str(j["id"]), titulo=a.get("title", ""), empresa=emp,
            url=(j.get("links") or {}).get("public_url", ""), descripcion=desc,
            ubicacion=", ".join(a.get("countries") or []),
            salario_texto=f"USD {lo or hi}-{hi or lo} /mes" if (lo or hi) else "",
            modalidad_texto=a.get("remote_modality") or ("remote" if a.get("remote") else ""),
            publicada=_iso(a.get("published_at")),
            etiquetas=[a["category_name"]] if a.get("category_name") else []))
    return out


def buscar(consultas: list[str], tope: int = 50) -> list[Vacante]:
    vistos: dict[str, Vacante] = {}
    for q in consultas:
        r = pedir(URL, {"query": q, "per_page": 25, "expand": json.dumps(["company"])})
        for v in parsear(r.json()):
            vistos.setdefault(v.id, v)
    return list(vistos.values())[:tope]
