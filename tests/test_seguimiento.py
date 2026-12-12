from openpyxl import load_workbook

from coworker.db import Registro
from coworker.puntuar import procesar
from coworker.seguimiento import AUTO, enlace_postulacion, exportar_excel

JD = ("We build multi-agent systems with MCP and Claude. Fully remote. Salary USD 60000-80000 per year. "
      "Async culture, ownership. Process optimization and KPI focus.")


def _reg(vac, perfil):
    reg = Registro(":memory:")
    v = vac(descripcion=JD, id_externo="zz-test-1", empresa="Acme")
    rf, p = procesar(v, perfil)
    reg.guardar(v, rf, p)
    return reg, v


def test_exportar_excel_filas_y_validacion(vac, perfil, tmp_path):
    reg, v = _reg(vac, perfil)
    ruta, n = exportar_excel(reg, tmp_path / "seg.xlsx")
    assert n == 1
    ws = load_workbook(ruta)["Postulaciones"]
    assert ws["A2"].value == v.id
    assert ws.cell(2, len(AUTO) + 1).value == "No"
    assert ws["M2"].value == "(pendiente de preparar)"
    assert ws.data_validations.dataValidation[0].formula1 == '"No,Sí,Descartada"'


def test_reexportar_conserva_lo_manual(vac, perfil, tmp_path):
    reg, v = _reg(vac, perfil)
    ruta, _ = exportar_excel(reg, tmp_path / "seg.xlsx")
    wb = load_workbook(ruta)
    ws = wb.active
    ws.cell(2, len(AUTO) + 1).value = "Sí"
    ws.cell(2, len(AUTO) + 4).value = "enviada por correo"
    wb.save(ruta)
    exportar_excel(reg, ruta)
    ws = load_workbook(ruta).active
    assert ws.cell(2, len(AUTO) + 1).value == "Sí"
    assert ws.cell(2, len(AUTO) + 4).value == "enviada por correo"


def test_enlace_getonbrd_apunta_a_postular():
    u = "https://www.getonbrd.com/jobs/ai-engineer-acme"
    assert enlace_postulacion({"url": u}) == u + "/applications/new"
