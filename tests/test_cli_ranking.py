import io
import sys

from coworker import cli
from coworker.config import CONFIG, cargar_perfil
from coworker.db import Registro
from coworker.puntuar import procesar
from coworker.ranking import ranking
from coworker.reporte import generar

JD_BUENO = ("We build multi-agent systems with MCP and Claude. Fully remote. Salary USD 60000-80000 per year. "
            "Async culture, ownership. Process optimization and KPI focus.")


def _guardar(reg, vac, perfil, **kw):
    v = vac(**kw)
    rf, p = procesar(v, perfil)
    reg.guardar(v, rf, p)
    return v


def test_ranking_ordena_y_oculta_archivadas(vac, perfil):
    reg = Registro(":memory:")
    a = _guardar(reg, vac, perfil, descripcion=JD_BUENO, id_externo="1", empresa="A")
    b = _guardar(reg, vac, perfil, descripcion=JD_BUENO + " claude anthropic", id_externo="2", empresa="B",
                 titulo="Agent Engineer")
    df = ranking(reg, ("aprobada",))
    assert df["id"].to_list()[0] == b.id
    reg.marcar(a.id, "archivada")
    assert a.id not in ranking(reg, ("aprobada",))["id"].to_list()
    assert a.id in ranking(reg, ("aprobada",), incluir_archivadas=True)["id"].to_list()


def test_ranking_vacio(perfil):
    assert ranking(Registro(":memory:")).is_empty()


def test_reporte_cita_solo_texto_del_jd(vac, perfil, tmp_path):
    reg = Registro(":memory:")
    _guardar(reg, vac, perfil, descripcion=JD_BUENO)
    ruta = generar(reg, tmp_path / "r.md")
    txt = ruta.read_text(encoding="utf-8")
    assert "Aprobadas" in txt and "no envía postulaciones" in txt
    for ln in txt.splitlines():
        if ln.startswith("  - «"):
            assert ln[6:-1].lower()[:20] in JD_BUENO.lower()


def test_cli_agregar_marcar_listar(tmp_path, monkeypatch, capsys):
    db = str(tmp_path / "t.db")
    monkeypatch.setattr(sys, "stdin", io.StringIO(JD_BUENO))
    monkeypatch.setattr(cli, "cargar_perfil", lambda: cargar_perfil(CONFIG / "perfil.example.yaml"))
    assert cli.main(["--db", db, "agregar", "--portal", "computrabajo", "--titulo", "AI Engineer",
                     "--empresa", "Acme", "--url", "https://x.test/1"]) == 0
    vid = [ln for ln in capsys.readouterr().out.splitlines() if "→" in ln][0].split(": ")[1].split(" ")[0]
    assert cli.main(["--db", db, "marcar", vid, "interesa"]) == 0
    assert cli.main(["--db", db, "marcar", "no:existe", "interesa"]) == 1
    capsys.readouterr()
    assert cli.main(["--db", db, "listar"]) == 0
    assert "[interesa]" in capsys.readouterr().out
