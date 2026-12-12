"""Insumo y validación de la skill /evaluar (análisis fino con la lente definida en el perfil).

`exportar` arma el JSON que lee la skill; `validar` revisa el JSON que la skill escribe antes de
guardarlo. Anti-fabricación: toda `evidencia` debe ser una cita literal del JD (sin distinguir
mayúsculas, tildes ni espacios); lo que no está en el JD va como hipótesis o "sin dato en el JD".
"""
import re

from .db import Registro
from .normalizar import plano
from .ranking import ranking, salario_texto

ESQUEMA_VERSION = 1
VEREDICTOS = ("postular", "explorar", "descartar")
CONFIANZAS = ("alta", "media", "baja")
TIPOS_RIESGO = ("autonomia", "modalidad", "salario", "alcance", "estabilidad", "otro")
SIN_DATO = "sin dato en el JD"
MAX_DESCRIPCION = 15000

# campo -> (tipo, obligatorio)
_RAIZ = {
    "vacante_id": (str, True), "veredicto": (str, True), "confianza": (str, True),
    "resumen": (str, True), "encaje_tecnico": (dict, True), "tesis_valor": (dict, True),
    "riesgos": (list, True), "preguntas": (list, True), "angulo_pitch": (str, True),
}
_ENCAJE = {"nivel": (int, True), "piden": (list, True), "brechas": (list, True), "evidencia": (list, True)}
_TESIS = {"proceso": (str, True), "cuello_de_botella": (str, True), "palanca_costo_roi": (str, True),
          "expansion_valor": (str, True), "kpis": (list, True), "evidencia": (list, True)}
_RIESGO = {"tipo": (str, True), "detalle": (str, True), "evidencia": (str, False)}


def _norm(t: str) -> str:
    t = plano(t or "")
    t = re.sub(r"[‘’“”\"'«»`]", "", t)
    return re.sub(r"\s+", " ", t).strip()


def _campos(obj: dict, spec: dict, ruta: str) -> list[str]:
    errores = []
    for k in obj:
        if k not in spec and not k.startswith("_"):
            errores.append(f"{ruta}{k}: campo no previsto")
    for k, (tipo, oblig) in spec.items():
        if k not in obj or obj[k] is None:
            if oblig:
                errores.append(f"{ruta}{k}: falta")
            continue
        v = obj[k]
        if tipo is int and (isinstance(v, bool) or not isinstance(v, int)):
            errores.append(f"{ruta}{k}: debe ser entero")
        elif tipo is not int and not isinstance(v, tipo):
            errores.append(f"{ruta}{k}: debe ser {tipo.__name__}")
        elif tipo is str and not v.strip():
            errores.append(f"{ruta}{k}: vacío")
        elif tipo is list and not all(isinstance(x, (str, dict)) for x in v):
            errores.append(f"{ruta}{k}: elementos inválidos")
    return errores


def _citas(citas: list, jd: str, ruta: str) -> list[str]:
    errores = []
    for i, c in enumerate(citas):
        if not isinstance(c, str) or len(_norm(c)) < 8:
            errores.append(f"{ruta}[{i}]: cita demasiado corta (mín. 8 caracteres)")
        elif _norm(c) not in jd:
            errores.append(f"{ruta}[{i}]: no aparece literal en el JD: «{c[:80]}»")
    return errores


def validar(datos, vacante: dict) -> list[str]:
    """Lista de errores (vacía = válido). `vacante` es la fila de Registro.obtener."""
    if not isinstance(datos, dict):
        return ["la evaluación debe ser un objeto JSON"]
    errores = _campos(datos, _RAIZ, "")
    if errores:
        return errores
    if datos["vacante_id"] != vacante["id"]:
        errores.append(f"vacante_id: {datos['vacante_id']} no coincide con {vacante['id']}")
    if datos["veredicto"] not in VEREDICTOS:
        errores.append(f"veredicto: use {', '.join(VEREDICTOS)}")
    if datos["confianza"] not in CONFIANZAS:
        errores.append(f"confianza: use {', '.join(CONFIANZAS)}")
    if len(datos["resumen"]) > 300:
        errores.append("resumen: máximo 300 caracteres")
    if not 1 <= len(datos["preguntas"]) <= 5 or not all(isinstance(p, str) for p in datos["preguntas"]):
        errores.append("preguntas: entre 1 y 5 textos")

    jd = _norm(f"{vacante.get('titulo') or ''}\n{vacante.get('descripcion') or ''}\n"
               f"{vacante.get('salario_texto') or ''}\n{vacante.get('modalidad_texto') or ''}")
    enc, tes = datos["encaje_tecnico"], datos["tesis_valor"]
    errores += _campos(enc, _ENCAJE, "encaje_tecnico.")
    errores += _campos(tes, _TESIS, "tesis_valor.")
    if isinstance(enc.get("nivel"), int) and not 0 <= enc["nivel"] <= 5:
        errores.append("encaje_tecnico.nivel: entre 0 y 5")
    if isinstance(enc.get("evidencia"), list):
        errores += _citas(enc["evidencia"], jd, "encaje_tecnico.evidencia")
        if enc.get("nivel", 0) >= 3 and not enc["evidencia"]:
            errores.append("encaje_tecnico.evidencia: nivel ≥ 3 exige al menos una cita del JD")
    if isinstance(tes.get("evidencia"), list):
        errores += _citas(tes["evidencia"], jd, "tesis_valor.evidencia")

    for i, r in enumerate(datos["riesgos"]):
        ruta = f"riesgos[{i}]."
        if not isinstance(r, dict):
            errores.append(f"{ruta[:-1]}: debe ser objeto")
            continue
        errores += _campos(r, _RIESGO, ruta)
        if r.get("tipo") not in TIPOS_RIESGO:
            errores.append(f"{ruta}tipo: use {', '.join(TIPOS_RIESGO)}")
        if isinstance(r.get("evidencia"), str) and r["evidencia"].strip():
            errores += _citas([r["evidencia"]], jd, f"{ruta}evidencia")
    return errores


def exportar(reg: Registro, top: int = 10, ids: list[str] | None = None, incluir_confirmar: bool = False,
             reevaluar: bool = False, perfil: dict | None = None) -> dict:
    """Insumo de /evaluar: top N (aprobadas, opcionalmente a_confirmar) sin evaluar, con JD completo."""
    if ids:
        elegidas = [i for i in ids if reg.existe(i)]
    else:
        estados = ("aprobada", "a_confirmar") if incluir_confirmar else ("aprobada",)
        df = ranking(reg, estados)
        if not reevaluar:
            df = df.filter(~df["evaluada"])
        elegidas = df.head(top)["id"].to_list()
    vacantes = []
    for vid in elegidas:
        d = reg.obtener(vid)
        jd = d.get("descripcion") or ""
        vacantes.append({
            "id": d["id"], "titulo": d["titulo"], "empresa": d["empresa"], "fuente": d["fuente"],
            "url": d["url"], "estado": d["estado"], "motivo": d["motivo"], "marca": d.get("marca"),
            "puntaje": d["puntaje"], "desglose": d.get("desglose"), "modalidad": d["modalidad"],
            "dias_presencial": d["dias_presencial"], "salario": salario_texto(d),
            "salario_original": d["salario_original"], "senales": d.get("senales"),
            "evidencia_reglas": d.get("evidencia"),
            "descripcion": jd[:MAX_DESCRIPCION], "descripcion_recortada": len(jd) > MAX_DESCRIPCION,
            "sin_descripcion": not jd.strip(),
        })
    p = perfil or {}
    return {
        "esquema": ESQUEMA_VERSION,
        "perfil": {"piso_salarial_pen_mes": p.get("piso_salarial_pen_mes"),
                   "pesos": p.get("pesos"), "bonus_herramientas": (p.get("palabras_encaje") or {}).get(
                       "bonus_herramientas")},
        "vacantes": vacantes,
    }
