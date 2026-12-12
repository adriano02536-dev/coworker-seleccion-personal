"""Excel de seguimiento de postulaciones: una fila por vacante, para enviar a mano.

Paquete de cada vacante (opcional): salidas/postulacion/AAAA-MM-DD/<slug-id>/
con `mensaje*.txt`, `cv*.pdf` y `brechas.txt`. Nunca se envía nada desde aquí.
"""
import re
from datetime import date
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from .config import RAIZ
from .db import Registro
from .ranking import salario_texto

AUTO = ["ID", "Fecha", "Empresa", "Rol", "Portal", "Puntaje", "Salario", "Modalidad", "Función clave",
        "Enlace de postulación", "Ruta CV (PDF)", "Ruta mensaje", "Mensaje", "Brechas (no afirmar)", "Estado cola"]
MANUAL = ["Enviada", "Fecha de envío", "Respuesta", "Notas"]
ANCHOS = [12, 11, 22, 30, 10, 8, 16, 11, 45, 38, 42, 42, 60, 45, 13, 10, 12, 18, 30]


def slug(vid: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", vid).strip("_")[:80]


def enlace_postulacion(fila: dict) -> str:
    url = fila.get("url") or ""
    if "getonbrd.com" in url and "/applications/new" not in url:
        m = re.search(r"/(?:jobs|empleos/[^/]+)/([^/?#]+)", url)
        if m:
            return f"https://www.getonbrd.com/jobs/{m.group(1)}/applications/new"
    return url


def canal_de(url: str) -> str:
    """Canal de envío según el enlace. LinkedIn y lo desconocido van a mano (sus términos prohíben automatizar)."""
    u = (url or "").lower()
    if u.startswith("mailto:"):
        return "correo"
    if "linkedin.com" in u:
        return "manual"
    if "getonbrd.com" in u:
        return "getonbrd"
    if any(d in u for d in ("lever.co", "greenhouse.io", "workable.com", "ashbyhq.com")):
        return "ats"
    if any(d in u for d in ("computrabajo", "bumeran", "indeed")):
        return "portal"
    return "manual"


def _paquete(base: Path, vid: str):
    for d in sorted(base.glob(f"*/{slug(vid)}"), reverse=True):
        if d.is_dir():
            msg = next(iter(sorted(d.glob("mensaje*.txt"))), None)
            cv = next(iter(sorted(d.glob("cv*.pdf"))), None)
            return d.parent.name, msg, cv, d / "brechas.txt"
    return "", None, None, None


def _funcion(fila: dict) -> str:
    desc = (fila.get("descripcion") or "").strip().replace("\n", " ")
    return (desc[:200] + "…") if len(desc) > 200 else desc


def _previos(ruta: Path) -> dict:
    """Conserva lo que el usuario ya llenó a mano (Enviada, respuesta, notas) al re-exportar."""
    if not ruta.exists():
        return {}
    ws = load_workbook(ruta)["Postulaciones"]
    return {str(r[0]): list(r[len(AUTO):len(AUTO) + len(MANUAL)])
            for r in ws.iter_rows(min_row=2, values_only=True) if r[0]}


def exportar_excel(reg: Registro, ruta: Path | None = None, incluir_confirmar: bool = False):
    ruta = ruta or RAIZ / "salidas" / "seguimiento_postulaciones.xlsx"
    base = RAIZ / "salidas" / "postulacion"
    previos = _previos(ruta)
    en_cola = {c["vacante_id"]: c["estado"] for c in reg.cola()}
    estados = ("aprobada", "a_confirmar") if incluir_confirmar else ("aprobada",)
    filas = []
    for f in reg.todas(estados):
        if f.get("marca") == "archivada":
            continue
        dia, msg, cv, brechas = _paquete(base, f["id"])
        if not dia and f["estado"] != "aprobada":
            continue
        filas.append((f, dia or date.today().isoformat(), msg, cv, brechas))

    wb = Workbook()
    ws = wb.active
    ws.title = "Postulaciones"
    ws.append(AUTO + MANUAL)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="26406B" if c.column <= len(AUTO) else "7A4B00")
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for f, dia, msg, cv, brechas in filas:
        texto = msg.read_text(encoding="utf-8") if msg else "(pendiente de preparar)"
        brech = brechas.read_text(encoding="utf-8") if brechas and brechas.exists() else ""
        ws.append([f["id"], dia, f.get("empresa"), f.get("titulo"), f.get("fuente"), f.get("puntaje"),
                   salario_texto(f), f.get("modalidad"), _funcion(f), enlace_postulacion(f),
                   str(cv) if cv else "(sin CV)", str(msg) if msg else "(sin mensaje)", texto, brech,
                   en_cola.get(f["id"], "")]
                  + (previos.get(f["id"]) or ["No", None, None, None]))
        celda = ws.cell(ws.max_row, AUTO.index("Enlace de postulación") + 1)
        celda.hyperlink = celda.value
        celda.font = Font(color="0563C1", underline="single")
    for i, w in enumerate(ANCHOS, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w
    for fila in ws.iter_rows(min_row=2):
        for c in fila:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "E2"
    ws.auto_filter.ref = ws.dimensions
    col = ws.cell(1, len(AUTO) + 1).column_letter
    dv = DataValidation(type="list", formula1='"No,Sí,Descartada"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"{col}2:{col}{max(ws.max_row, 2)}")
    ruta.parent.mkdir(parents=True, exist_ok=True)
    wb.save(ruta)
    return ruta, len(filas)
