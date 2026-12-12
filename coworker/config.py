"""Carga de configuración. perfil.yaml (privado) con respaldo en perfil.example.yaml."""
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent
CONFIG = RAIZ / "config"

_FACTORES_DEFECTO = {"mes": 1.0, "año": 1 / 12, "hora": 160.0, "semana": 4.33}
_PESOS_DEFECTO = {"encaje_tecnico": 35, "impacto_profesional": 30, "autonomia": 15,
                  "compensacion": 10, "modalidad": 10}


def _leer(ruta: Path) -> dict:
    with open(ruta, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def cargar_perfil(ruta: Path | str | None = None) -> dict:
    """Perfil con valores por defecto. `_origen` indica qué archivo se usó."""
    if ruta is None:
        ruta = CONFIG / "perfil.yaml"
        if not ruta.exists():
            ruta = CONFIG / "perfil.example.yaml"
    ruta = Path(ruta)
    p = _leer(ruta)
    p.setdefault("piso_salarial_pen_mes", 3500)
    p.setdefault("tasas_fx_a_pen", {"PEN": 1.0, "USD": 3.75, "EUR": 4.10})
    p["factor_periodo_a_mes"] = {**_FACTORES_DEFECTO, **(p.get("factor_periodo_a_mes") or {})}
    p["pesos"] = {**_PESOS_DEFECTO, **(p.get("pesos") or {})}
    for k in ("palabras_relevancia_ia", "palabras_impacto", "red_flags_duras",
              "red_flags_blandas", "senales_positivas"):
        p.setdefault(k, [])
    enc = p.setdefault("palabras_encaje", {})
    enc.setdefault("alto", [])
    enc.setdefault("bonus_herramientas", {})
    p["_origen"] = ruta.name
    return p


def cargar_fuentes(ruta: Path | str | None = None) -> dict:
    """Fuentes; si el perfil privado define `consultas` (lo escribe `coworker iniciar`), mandan sobre fuentes.yaml."""
    cfg = _leer(Path(ruta) if ruta else CONFIG / "fuentes.yaml")
    if ruta is None and (CONFIG / "perfil.yaml").exists():
        consultas = _leer(CONFIG / "perfil.yaml").get("consultas")
        if consultas:
            cfg["consultas"] = consultas
    return cfg


def ruta_db() -> Path:
    return RAIZ / "data" / "coworker.db"
