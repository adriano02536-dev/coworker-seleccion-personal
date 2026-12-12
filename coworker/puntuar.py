"""Puntaje 0–100 con desglose por componente y frases evidencia del JD (nada inventado).

Cada componente da una fracción 0–1 que se multiplica por su peso de perfil.yaml; si los pesos
no suman 100 se reescalan.
"""
from .filtros import evaluar, gate_modalidad
from .modelos import Puntaje, ResultadoFiltro, Vacante
from .normalizar import contiene, menciones

SATURACION_TECNICA = 20   # puntos crudos para encaje técnico pleno
SATURACION_IMPACTO = 4    # términos distintos de impacto para pleno


def _limitar(x: float) -> float:
    return max(0.0, min(1.0, x))


def _evidencia(texto: str, terminos: list[str], n: int = 3) -> list[str]:
    salida = []
    for t in terminos:
        for f in menciones(texto, t, negadas=False)[:1]:
            if f not in salida:
                salida.append(f)
        if len(salida) >= n:
            break
    return salida


def encaje_tecnico(texto: str, perfil: dict) -> tuple[float, list[str], list[str]]:
    """5 por término 'alto' + bonus por herramienta + 1 por término de IA (máx 5)."""
    enc = perfil["palabras_encaje"]
    altos = [t for t in enc["alto"] if contiene(texto, t)]
    tools = [t for t in enc["bonus_herramientas"] if contiene(texto, t)]
    ia = [t for t in perfil["palabras_relevancia_ia"] if contiene(texto, t)]
    crudo = 5 * len(altos) + sum(enc["bonus_herramientas"][t] for t in tools) + min(len(ia), 5)
    return _limitar(crudo / SATURACION_TECNICA), _evidencia(texto, altos + tools), altos + tools


def impacto(texto: str, perfil: dict) -> tuple[float, list[str]]:
    hits = [t for t in perfil["palabras_impacto"] if contiene(texto, t)]
    return _limitar(len(hits) / SATURACION_IMPACTO), _evidencia(texto, hits)


def autonomia(rf: ResultadoFiltro) -> float:
    if rf.evidencia.get("red_flags_duras"):
        return 0.0
    pos = sum(1 for s in rf.senales if s.startswith("positiva:"))
    blandas = sum(1 for s in rf.senales if s.startswith("red flag blanda:"))
    return _limitar(0.6 + 0.15 * pos - 0.2 * blandas)


def compensacion(rf: ResultadoFiltro, perfil: dict) -> float:
    """Holgura sobre el piso con el punto medio del rango: en el piso 0.4, al doble 1.0."""
    s = rf.salario
    if s is None:
        return 0.3
    piso = perfil["piso_salarial_pen_mes"]
    if s.pen_mes_max < piso:
        return 0.0
    ratio = (s.pen_mes_min + s.pen_mes_max) / 2 / piso
    return max(0.2, min(1.0, 0.4 + 0.6 * (ratio - 1)))


def modalidad(rf: ResultadoFiltro) -> float:
    m = rf.modalidad
    gate = gate_modalidad(m)
    if gate == "descartada":
        return 0.0
    if gate == "a_confirmar":
        return 0.3
    if m.tipo == "remoto" or (m.dias is not None and m.dias <= 0):
        return 1.0
    return 0.7


def puntuar(v: Vacante, rf: ResultadoFiltro, perfil: dict) -> Puntaje:
    texto = v.texto_completo()
    f_tec, ev_tec, terminos_tec = encaje_tecnico(texto, perfil)
    pen = perfil.get("penalizacion_fullstack")
    senales_pen = []
    if pen and contiene(v.titulo, "full-stack") or pen and contiene(v.titulo, "fullstack"):
        con_ia = any(contiene(v.titulo, t) for t in perfil.get("palabras_ia_fuertes", []))
        f_tec *= 1 - (pen["con_ia"] if con_ia else pen["sin_ia"])
        senales_pen.append("encaje técnico reducido: rol full-stack")
    f_imp, ev_imp = impacto(texto, perfil)
    fracciones = {
        "encaje_tecnico": f_tec,
        "impacto_profesional": f_imp,
        "autonomia": autonomia(rf),
        "compensacion": compensacion(rf, perfil),
        "modalidad": modalidad(rf),
    }
    pesos = perfil["pesos"]
    escala = 100 / (sum(pesos.values()) or 100)
    desglose = {k: round(fracciones[k] * pesos.get(k, 0) * escala, 1) for k in fracciones}
    evidencia = {
        "encaje_tecnico": ev_tec,
        "impacto_profesional": ev_imp,
        "autonomia": list(dict.fromkeys(rf.evidencia.get("senales_positivas", [])
                                        + rf.evidencia.get("red_flags_blandas", [])))[:3],
        "compensacion": rf.evidencia.get("salario", []),
        "modalidad": rf.evidencia.get("modalidad", []),
    }
    senales = list(rf.senales) + senales_pen
    if terminos_tec:
        senales.append("encaje: " + ", ".join(terminos_tec[:5]))
    return Puntaje(round(sum(desglose.values())), desglose, evidencia, senales)


def procesar(v: Vacante, perfil: dict) -> tuple[ResultadoFiltro, Puntaje]:
    rf = evaluar(v, perfil)
    return rf, puntuar(v, rf, perfil)
