"""Registro de fuentes: ejecuta las habilitadas en config/fuentes.yaml, aislando fallos por fuente."""
from dataclasses import dataclass, field

from coworker.fuentes import (arbeitnow, ats, getonbrd, himalayas, jobicy, linkedin_guest,
                              remoteok, remotive, wwr)
from coworker.fuentes.base import Detenido429
from coworker.modelos import Vacante

MODULOS = {"remotive": remotive, "remoteok": remoteok, "himalayas": himalayas, "jobicy": jobicy,
           "getonbrd": getonbrd, "wwr": wwr, "arbeitnow": arbeitnow, "ats": ats,
           "linkedin_guest": linkedin_guest}


@dataclass
class ResultadoFuente:
    fuente: str
    estado: str                    # ok | detenida_429 | error | apagada
    vacantes: list[Vacante] = field(default_factory=list)
    detalle: str = ""


def ejecutar(cfg: dict, solo: list[str] | None = None) -> list[ResultadoFuente]:
    """Corre cada fuente habilitada. Un fallo (o un 429) detiene solo esa fuente, nunca la corrida."""
    consultas, tope = cfg.get("consultas", []), cfg.get("tope_resultados_por_fuente", 50)
    out = []
    for nombre, opc in (cfg.get("fuentes") or {}).items():
        if solo and nombre not in solo:
            continue
        mod = MODULOS.get(nombre)
        if mod is None:
            out.append(ResultadoFuente(nombre, "error", detalle="adaptador desconocido"))
            continue
        if not (opc or {}).get("habilitada", False):
            out.append(ResultadoFuente(nombre, "apagada"))
            continue
        extra = {k: v for k, v in (opc or {}).items() if k != "habilitada"}
        try:
            out.append(ResultadoFuente(nombre, "ok", mod.buscar(consultas, tope, **extra)))
        except Detenido429 as e:
            out.append(ResultadoFuente(nombre, "detenida_429", detalle=str(e)))
        except Exception as e:  # noqa: BLE001 — una fuente caída no debe tumbar la corrida
            out.append(ResultadoFuente(nombre, "error", detalle=f"{type(e).__name__}: {e}"[:200]))
    return out
