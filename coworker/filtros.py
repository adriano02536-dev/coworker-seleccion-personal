"""Compuertas duras, en orden: relevancia IA → salario → modalidad → autonomía.

Un descarte corta la cadena (motivo = primera compuerta que falla). Las compuertas sin dato
(salario sin publicar, híbrido sin días, modalidad desconocida) acumulan `a_confirmar`.
"""
import re

from .modelos import Modalidad, ResultadoFiltro, Salario, Vacante
from .normalizar import contiene, detectar_modalidad, menciones, parsear_salario

SENAL_NEGOCIAR = "negociar: el rango toca el piso salarial"
SENAL_SALARIO = "salario no publicado: preguntar en 1.ª entrevista"
SENAL_DIAS = "híbrido sin días especificados: confirmar días presenciales"
SENAL_MODALIDAD = "modalidad no especificada: confirmar si es remoto"


def relevante(v: Vacante, perfil: dict) -> tuple[bool, list[str]]:
    """Con `palabras_ia_fuertes`: título con término fuerte, o ≥3 fuertes distintos en el JD.

    Los términos débiles (automation, agent, ia…) solo cuentan si ya hay uno fuerte en el título.
    Sin esa clave: título con término de IA, o ≥2 términos distintos en la descripción.
    """
    fuertes = perfil.get("palabras_ia_fuertes")
    if fuertes:
        if any(contiene(v.titulo, t) for t in fuertes):
            return True, [v.titulo]
        if any(contiene(v.titulo, t) for t in perfil.get("titulo_excluir_no_ia", [])):
            return False, []
        hits = [t for t in fuertes if contiene(v.descripcion, t)]
        evid = [f for t in hits[:3] for f in menciones(v.descripcion, t)[:1]]
        return len(hits) >= 3, evid
    terminos = perfil["palabras_relevancia_ia"]
    if any(contiene(v.titulo, t) for t in terminos):
        return True, [v.titulo]
    hits = [t for t in terminos if contiene(v.descripcion, t)]
    evid = [f for t in hits[:2] for f in menciones(v.descripcion, t)[:1]]
    return len(hits) >= 2, evid


_ANIOS = re.compile(
    r"(?<!\sy\s)(?<!\sa\s)(?<!\sto\s)(?<!-)(\d{1,2})\s*\+?\s*(?:years|yrs|años)\b[^.\n]{0,45}?"
    r"(?:experience|experiencia|development|desarrollo|software|engineering|building|backend|full-?stack)"
    r"|(?:más de|mas de|at least|minimum of)\s*(\d{1,2})\s*(?:years|años)"
    r"(?!\s*(?:en el mercado|de trayectoria|de historia|de existencia|in the market|in business))", re.I)


def seniority_excedida(v: Vacante, perfil: dict) -> list[str]:
    """Evidencia si el título pide nivel senior+ o el JD exige más de `anios_max` años."""
    evid = [v.titulo] if any(contiene(v.titulo, t) for t in perfil.get("titulo_excluir_seniority", [])) else []
    tope = perfil.get("anios_max")
    if tope is not None:
        for m in _ANIOS.finditer(v.descripcion):
            n = int(m.group(1) or m.group(2))
            if n > tope:
                evid.append(m.group(0).strip())
                break
    return evid


def extraer_salario(v: Vacante, perfil: dict) -> Salario | None:
    return (parsear_salario(v.salario_texto, perfil, estructurado=True)
            or parsear_salario(v.descripcion, perfil))


def _flags(texto: str, terminos: list[str], negadas: bool) -> dict[str, list[str]]:
    salida = {}
    for t in terminos:
        frs = menciones(texto, t, negadas=negadas)
        if frs:
            salida[t] = frs[:2]
    return salida


def evaluar(v: Vacante, perfil: dict) -> ResultadoFiltro:
    texto = v.texto_completo()
    salario = extraer_salario(v, perfil)
    modalidad = detectar_modalidad(texto)
    duras = _flags(texto, perfil["red_flags_duras"], negadas=False)
    blandas = _flags(texto, perfil["red_flags_blandas"], negadas=False)
    positivas = _flags(texto, perfil["senales_positivas"], negadas=False)
    def unicas(d: dict[str, list[str]]) -> list[str]:
        return list(dict.fromkeys(f for fs in d.values() for f in fs))[:3]

    evidencia = {
        "red_flags_duras": unicas(duras),
        "red_flags_blandas": unicas(blandas),
        "senales_positivas": unicas(positivas),
        "modalidad": modalidad.evidencia,
    }
    if salario:
        evidencia["salario"] = [salario.original]
    senales = [f"red flag blanda: {t}" for t in blandas] + [f"positiva: {t}" for t in positivas]

    def resultado(estado: str, motivo: str) -> ResultadoFiltro:
        return ResultadoFiltro(estado, motivo, salario, modalidad, senales, evidencia)

    # 1. relevancia IA
    ok, evid = relevante(v, perfil)
    evidencia["relevancia"] = evid
    if not ok:
        return resultado("descartada", "relevancia")

    sen = seniority_excedida(v, perfil)
    if sen:
        evidencia["seniority"] = sen[:2]
        return resultado("descartada", "seniority")

    pendientes = []
    # 2. salario: decide el tope del rango; si solo el tope alcanza el piso → pasa con 'negociar'
    piso = perfil["piso_salarial_pen_mes"]
    if salario is None:
        pendientes.append("salario")
        senales.append(SENAL_SALARIO)
    elif salario.pen_mes_max < piso:
        return resultado("descartada", "salario")
    elif salario.pen_mes_min < piso:
        senales.append(SENAL_NEGOCIAR)

    # 3. modalidad: remoto o híbrido con ≤3 días presenciales
    estado_mod = gate_modalidad(modalidad)
    if estado_mod == "descartada":
        return resultado("descartada", "modalidad")
    if estado_mod == "a_confirmar":
        pendientes.append("modalidad")
        senales.append(SENAL_DIAS if modalidad.tipo == "hibrido" else SENAL_MODALIDAD)

    # 4. autonomía: cualquier red flag dura descarta
    if duras:
        return resultado("descartada", f"autonomia:{next(iter(duras))}")

    if pendientes:
        return resultado("a_confirmar", ",".join(pendientes))
    return resultado("aprobada", "")


def gate_modalidad(m: Modalidad) -> str:
    """'pasa' | 'a_confirmar' | 'descartada'."""
    if m.tipo == "remoto":
        return "pasa"
    if m.tipo == "presencial":
        return "descartada"
    if m.tipo == "hibrido":
        # Híbrido sin días publicados pasa (decisión de diseño).
        return "pasa" if m.dias is None or m.dias <= 3 else "descartada"
    return "a_confirmar"
