"""`coworker iniciar`: asistente de primer uso. Pregunta el perfil y escribe config/perfil.yaml.

Lo único que el usuario debe personalizar es su perfil; el resto de la rutina corre sola.
Sin dependencias nuevas: usa `input()` y `yaml`.
"""
import sys
from pathlib import Path

import yaml

from .config import CONFIG

NIVELES = {"junior": 2, "semi": 4, "semi-senior": 4, "senior": 8}
SENIORITY_ALTO = ["senior", "sr", "lead", "staff", "principal", "director", "head of", "manager"]


def _lista(texto: str) -> list[str]:
    return [t.strip() for t in (texto or "").split(",") if t.strip()]


def _preguntar(texto: str, defecto: str = "", interactivo: bool = True) -> str:
    if not interactivo:
        return defecto
    suf = f" [{defecto}]" if defecto else ""
    try:
        r = input(f"{texto}{suf}: ").strip()
    except EOFError:
        r = ""
    return r or defecto


def construir_perfil(rol: str, terminos: list[str], anios: int, piso: int,
                     modalidad_max_dias: int = 3, lente: str = "", postulacion: dict | None = None) -> dict:
    """Perfil mínimo coherente con las compuertas del Coworker. Función pura (testeable)."""
    base = yaml.safe_load((CONFIG / "perfil.example.yaml").read_text(encoding="utf-8")) or {}
    todos = list(dict.fromkeys([rol.lower(), *[t.lower() for t in terminos]]))
    perfil = {
        "rol_objetivo": rol,
        "lente": lente or f"{rol}, remoto o híbrido",
        "piso_salarial_pen_mes": piso,
        "tasas_fx_a_pen": base.get("tasas_fx_a_pen"),
        "pesos": base.get("pesos"),
        "palabras_relevancia_ia": todos,
        "palabras_ia_fuertes": todos,
        "palabras_encaje": {"alto": todos, "bonus_herramientas": {}},
        "palabras_impacto": base.get("palabras_impacto", []),
        "red_flags_duras": base.get("red_flags_duras", []),
        "red_flags_blandas": base.get("red_flags_blandas", []),
        "senales_positivas": base.get("senales_positivas", []),
        "anios_max": anios,
        "titulo_excluir_no_ia": [],
        "titulo_excluir_seniority": SENIORITY_ALTO if anios < 6 else [],
        "consultas": todos,
        "postulacion": postulacion or {"nombre": "", "telefono": "", "linkedin": "", "pretension_pen_mes": None},
    }
    return perfil


def iniciar(a) -> int:
    destino = CONFIG / "perfil.yaml"
    if destino.exists() and not a.forzar:
        print(f"Ya existe {destino.name}. Usa --forzar para rehacerlo (se pierde el actual).")
        return 1
    ia = not a.no_interactivo and sys.stdin.isatty()
    if ia:
        print("Coworker de selección de personal: configuremos tu perfil (Enter acepta el valor entre corchetes).")
    rol = a.rol or _preguntar("¿Qué rol buscas? (p. ej. analista de datos)", "", ia)
    if not rol:
        print("Falta el rol. Corre de nuevo: coworker iniciar --rol \"analista de datos\"")
        return 1
    terminos = _lista(a.terminos) if a.terminos else _lista(
        _preguntar("Términos que aparecen en avisos de ese rol, separados por coma", rol, ia))
    anios = a.anios if a.anios is not None else int(_preguntar("¿Cuántos años de experiencia tienes?", "2", ia) or 2)
    piso = a.piso if a.piso is not None else int(_preguntar("Salario mínimo mensual aceptable en soles", "3500", ia) or 3500)
    nombre = _preguntar("Tu nombre para los formularios (opcional)", "", ia)
    linkedin = _preguntar("Tu enlace de LinkedIn (opcional)", "", ia)
    perfil = construir_perfil(rol, terminos, max(anios, 1) + 2, piso,
                              postulacion={"nombre": nombre, "telefono": "", "linkedin": linkedin,
                                           "pretension_pen_mes": None})
    destino.write_text("# Generado por `coworker iniciar`. Es privado: no se versiona.\n"
                       + yaml.safe_dump(perfil, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"Perfil creado: {destino}")
    print("Siguiente: coloca tu CV en config/cv_maestro.md y corre `coworker hoy`.")
    return 0
