"""Ranking con Polars: vacantes del registro → DataFrame ordenado para CLI y reporte."""
import polars as pl

from .db import Registro

COLUMNAS = ["id", "puntaje", "estado", "marca", "titulo", "empresa", "fuente", "modalidad",
            "salario_original", "salario_pen_min", "salario_pen_max", "motivo", "url", "fecha_descubierta"]
_ORDEN_ESTADO = {"aprobada": 0, "a_confirmar": 1, "nueva": 2, "descartada": 3}


def ranking(reg: Registro, estados: tuple[str, ...] | None = None, incluir_archivadas: bool = False) -> pl.DataFrame:
    """Orden: estado (aprobada, a_confirmar, ...) y luego puntaje descendente."""
    filas = [{c: d.get(c) for c in COLUMNAS} for d in reg.todas(estados)]
    if not filas:
        return pl.DataFrame(schema={**{c: pl.Utf8 for c in COLUMNAS}, "puntaje": pl.Int64,
                                    "salario_pen_min": pl.Float64, "salario_pen_max": pl.Float64,
                                    "evaluada": pl.Boolean})
    df = pl.DataFrame(filas, schema_overrides={"puntaje": pl.Int64, "salario_pen_min": pl.Float64,
                                               "salario_pen_max": pl.Float64}, infer_schema_length=None)
    if not incluir_archivadas:
        df = df.filter(pl.col("marca").is_null() | (pl.col("marca") != "archivada"))
    ev = [r[0] for r in reg.con.execute("SELECT DISTINCT vacante_id FROM evaluaciones")]
    orden = pl.col("estado").replace_strict(_ORDEN_ESTADO, default=9)
    return (df.with_columns(pl.col("id").is_in(ev).alias("evaluada"), orden.alias("_o"))
              .sort(["_o", "puntaje"], descending=[False, True], nulls_last=True)
              .drop("_o"))


def salario_texto(fila: dict) -> str:
    lo, hi = fila.get("salario_pen_min"), fila.get("salario_pen_max")
    if lo is None:
        return "a confirmar"
    return f"S/ {lo:,.0f}" if round(lo) == round(hi or lo) else f"S/ {lo:,.0f}–{hi:,.0f}"
