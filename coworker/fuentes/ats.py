"""ATS públicos (Greenhouse, Lever, Ashby): tableros de empresas de la watchlist, sin login."""
import html

from coworker.fuentes.base import pedir
from coworker.fuentes.remoteok import _coincide
from coworker.modelos import Vacante
from coworker.normalizar import html_a_texto

GREENHOUSE = "https://boards-api.greenhouse.io/v1/boards/{}/jobs"
LEVER = "https://api.lever.co/v0/postings/{}"
ASHBY = "https://api.ashbyhq.com/posting-api/job-board/{}"


def parsear_greenhouse(datos: dict, slug: str) -> list[Vacante]:
    return [Vacante(
        fuente="ats", id_externo=f"greenhouse:{slug}:{j['id']}", titulo=j.get("title", ""),
        empresa=j.get("company_name") or slug, url=j.get("absolute_url", ""),
        descripcion=html_a_texto(html.unescape(j.get("content", ""))),   # Greenhouse entrega el HTML escapado
        ubicacion=(j.get("location") or {}).get("name", ""), publicada=j.get("first_published") or j.get("updated_at", ""),
        etiquetas=[d.get("name", "") for d in j.get("departments") or []])
        for j in datos.get("jobs", [])]


def parsear_lever(datos: list, slug: str) -> list[Vacante]:
    out = []
    for j in datos:
        cat = j.get("categories") or {}
        rango = j.get("salaryRange") or {}
        sal = (f"{rango.get('currency', 'USD')} {rango.get('min')}-{rango.get('max')} /{rango.get('interval', 'año')}"
               if rango.get("min") else "")
        out.append(Vacante(
            fuente="ats", id_externo=f"lever:{slug}:{j['id']}", titulo=j.get("text", ""), empresa=slug,
            url=j.get("hostedUrl", ""), descripcion="\n".join(filter(None, [j.get("descriptionPlain"), j.get("additionalPlain")])),
            ubicacion=cat.get("location", "") or "", salario_texto=sal, modalidad_texto=j.get("workplaceType", "") or "",
            etiquetas=[cat[k] for k in ("team", "department", "commitment") if cat.get(k)]))
    return out


def parsear_ashby(datos: dict, slug: str) -> list[Vacante]:
    out = []
    for j in datos.get("jobs", []):
        if j.get("isListed") is False:
            continue
        comp = j.get("compensation") or {}
        out.append(Vacante(
            fuente="ats", id_externo=f"ashby:{slug}:{j['id']}", titulo=j.get("title", ""), empresa=slug,
            url=j.get("jobUrl", ""), descripcion=j.get("descriptionPlain") or html_a_texto(j.get("descriptionHtml", "")),
            ubicacion=j.get("location", "") or "", salario_texto=comp.get("compensationTierSummary", "") or "",
            modalidad_texto=j.get("workplaceType") or ("remote" if j.get("isRemote") else ""),
            publicada=j.get("publishedAt", ""), etiquetas=[j[k] for k in ("department", "team") if j.get(k)]))
    return out


_PLAN = {"greenhouse": (GREENHOUSE, {"content": "true"}, parsear_greenhouse),
         "lever": (LEVER, {"mode": "json"}, parsear_lever),
         "ashby": (ASHBY, {"includeCompensation": "true"}, parsear_ashby)}


def buscar(consultas: list[str], tope: int = 50, watchlist: dict | None = None) -> list[Vacante]:
    out: list[Vacante] = []
    for plataforma, slugs in (watchlist or {}).items():
        url, params, parser = _PLAN[plataforma]
        for slug in slugs or []:
            out += [v for v in parser(pedir(url.format(slug), params).json(), slug) if _coincide(v, consultas)]
    return out[:tope]
