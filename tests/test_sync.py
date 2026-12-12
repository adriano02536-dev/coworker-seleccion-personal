from coworker import sync
from coworker.db import Registro
from coworker.modelos import Modalidad, Puntaje, ResultadoFiltro, Vacante

TRACKER = """# Applications Tracker

| # | Date | Company | Role | Score | Status | PDF | Report | Notes |
|---|------|---------|------|-------|--------|-----|--------|-------|
| 1 | 2026-12-01 | Acme AI | AI Engineer | 4.2/5 | Evaluated | ❌ | [001](reports/001.md) | ok |
"""


def _reg(tmp_path):
    reg = Registro(":memory:")
    for i, (emp, est) in enumerate([("Acme AI", "aprobada"), ("Beta", "a_confirmar"), ("Gama", "descartada")]):
        v = Vacante(fuente="t", id_externo=str(i), titulo=f"AI Eng {i}", empresa=emp,
                    url=f"https://x.io/{i}", descripcion="", ubicacion="", salario_texto="",
                    modalidad_texto="", publicada="")
        rf = ResultadoFiltro(estado=est, motivo="", salario=None, modalidad=Modalidad(tipo="remoto"))
        reg.guardar(v, rf, Puntaje(total=50 + i))
    sync.crear(reg.con)
    return reg


def test_tracker_y_mapa(tmp_path):
    reg = _reg(tmp_path)
    t = tmp_path / "applications.md"
    t.write_text(TRACKER, encoding="utf-8")
    assert sync.sincronizar_tracker(reg.con, t) == 1
    sync.fijar_empresa(reg.con, "Beta", 1, "objetivo")
    m = {f["clave"]: f for f in sync.mapa(reg.con)}
    assert m["acme ai"]["co_score"] == 4.2 and m["acme ai"]["co_estados"] == "evaluated"
    assert m["beta"]["prioridad"] == 1 and m["beta"]["a_confirmar"] == 1
    assert sync.mapa(reg.con)[0]["clave"] == "beta"


def test_migrar_pipeline_idempotente(tmp_path):
    reg = _reg(tmp_path)
    p = tmp_path / "pipeline.md"
    p.write_text("# Pipeline\n\n## Pending\n\n## Processed\n", encoding="utf-8")
    assert sync.migrar_pipeline(reg.con, p) == 2
    assert sync.migrar_pipeline(reg.con, p) == 0
    txt = p.read_text(encoding="utf-8")
    assert "https://x.io/0" in txt and "https://x.io/2" not in txt
    assert txt.index("x.io/0") < txt.index("## Processed")
