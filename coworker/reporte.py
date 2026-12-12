"""Reporte markdown (salidas/reporte.md). Solo cita frases literales del JD como evidencia."""
from datetime import datetime
from pathlib import Path

from .config import RAIZ
from .db import Registro
from .ranking import ranking, salario_texto

RUTA_REPORTE = RAIZ / "salidas" / "reporte.md"


def _bloque(d: dict, ev: dict | None) -> list[str]:
    marca = f" · marca: {d['marca']}" if d.get("marca") else ""
    out = [f"### [{d['puntaje']}] {d['titulo']} — {d['empresa']}",
           f"- `{d['id']}` · {d['fuente']} · {d['modalidad']} · {salario_texto(d)}{marca}",
           f"- {d['url']}"]
    if d["estado"] == "a_confirmar":
        out.append(f"- A confirmar: {d['motivo']}")
    if d.get("desglose"):
        out.append("- Desglose: " + ", ".join(f"{k} {v:g}" for k, v in d["desglose"].items()))
    frases = [f for k, fs in (d.get("evidencia") or {}).items() if k.startswith("puntaje.") for f in fs][:4]
    out += [f"  - «{f}»" for f in frases]
    if d.get("senales"):
        out.append("- Señales: " + "; ".join(d["senales"]))
    if ev:
        out += _evaluacion(ev)
    return out + [""]


def _evaluacion(ev: dict) -> list[str]:
    out = [f"- **Evaluación /evaluar: {ev.get('veredicto', '?')}** ({ev.get('confianza', '?')}) — "
           f"{ev.get('resumen', '')}"]
    enc, tes = ev.get("encaje_tecnico") or {}, ev.get("tesis_valor") or {}
    if enc:
        out.append(f"  - Encaje técnico {enc.get('nivel', '?')}/5: piden {', '.join(enc.get('piden') or []) or '—'}"
                   + (f"; brechas: {', '.join(enc['brechas'])}" if enc.get("brechas") else ""))
    if tes:
        out.append(f"  - Tesis de valor: {tes.get('proceso', '')} · cuello: {tes.get('cuello_de_botella', '')}"
                   f" · palanca: {tes.get('palanca_costo_roi', '')}")
    for r in (ev.get("riesgos") or [])[:3]:
        out.append(f"  - Riesgo {r.get('tipo')}: {r.get('detalle')}")
    if ev.get("preguntas"):
        out.append("  - Preguntar: " + " | ".join(ev["preguntas"][:3]))
    if ev.get("angulo_pitch"):
        out.append(f"  - Ángulo de pitch: {ev['angulo_pitch']}")
    return out


def generar(reg: Registro, destino: Path | None = None, top: int = 20) -> Path:
    destino = Path(destino) if destino else RUTA_REPORTE
    destino.parent.mkdir(parents=True, exist_ok=True)
    df = ranking(reg)
    emb = reg.embudo()
    lin = [f"# Reporte de vacantes — {datetime.now():%Y-%m-%d %H:%M}", "",
           "Embudo: " + " · ".join(f"{k} {emb.get(k, 0)}" for k in ("aprobada", "a_confirmar", "descartada")),
           ""]
    fu = reg.estado_fuentes()
    if fu:
        lin += ["## Fuentes (última corrida)", "",
                "| fuente | estado | nuevas | aprobadas | a confirmar |", "|---|---|---|---|---|"]
        lin += [f"| {f['fuente']} | {f['estado']} | {f['nuevas']} | {f['aprobadas']} | {f['a_confirmar']} |"
                for f in fu]
        lin.append("")
    for estado, titulo in (("aprobada", "Aprobadas"), ("a_confirmar", "A confirmar (sin dato de salario o modalidad)")):
        sub = df.filter(df["estado"] == estado).head(top)
        lin += [f"## {titulo} ({sub.height} de {emb.get(estado, 0)})", ""]
        if sub.is_empty():
            lin += ["_Ninguna._", ""]
        for fila in sub.iter_rows(named=True):
            lin += _bloque(reg.obtener(fila["id"]), reg.evaluacion(fila["id"]))
    lin += ["---", "El sistema no envía postulaciones; la decisión es del usuario."]
    destino.write_text("\n".join(lin), encoding="utf-8")
    return destino
