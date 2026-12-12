import copy
import json

from coworker import cli
from coworker.config import CONFIG, cargar_perfil
from coworker.db import Registro
from coworker.evaluacion import exportar, validar
from coworker.puntuar import procesar
from coworker.reporte import generar

JD = ("We build multi-agent systems with MCP and Claude. Fully remote. Salary USD 60000-80000 per year. "
      "Async culture, ownership. Process optimization and KPI focus. Reduce manual review time for claims.")


def _reg(vac, perfil, **kw):
    reg = Registro(":memory:")
    v = vac(descripcion=JD, **kw)
    rf, p = procesar(v, perfil)
    reg.guardar(v, rf, p)
    return reg, v


def _ev(vid: str) -> dict:
    return {
        "vacante_id": vid, "veredicto": "postular", "confianza": "media",
        "resumen": "Rol centrado en orquestación multi-agente con MCP; remoto y salario sobre el piso.",
        "encaje_tecnico": {"nivel": 4, "piden": ["MCP", "multi-agent"], "brechas": [],
                           "evidencia": ["We build multi-agent systems with MCP"]},
        "tesis_valor": {"proceso": "revisión de reclamos", "cuello_de_botella": "revisión manual",
                             "palanca_costo_roi": "horas-persona por reclamo", "expansion_valor": "Hipótesis: otros flujos",
                             "kpis": ["tiempo de ciclo"], "evidencia": ["reduce MANUAL review   time"]},
        "riesgos": [{"tipo": "alcance", "detalle": "JD corto", "evidencia": None}],
        "preguntas": ["¿Zona horaria?"], "angulo_pitch": "Ing. Industrial que orquesta agentes para quitar colas.",
    }


def test_valida_evaluacion_correcta(vac, perfil):
    reg, v = _reg(vac, perfil)
    assert validar(_ev(v.id), reg.obtener(v.id)) == []


def test_rechaza_cita_inventada_y_enums(vac, perfil):
    reg, v = _reg(vac, perfil)
    ev = _ev(v.id)
    ev["veredicto"] = "si"
    ev["encaje_tecnico"]["evidencia"] = ["We use LangGraph in production daily"]
    ev["riesgos"][0]["tipo"] = "cultura"
    err = validar(ev, reg.obtener(v.id))
    assert any(e.startswith("veredicto") for e in err)
    assert any("no aparece literal" in e for e in err)
    assert any("riesgos[0].tipo" in e for e in err)


def test_rechaza_estructura(vac, perfil):
    reg, v = _reg(vac, perfil)
    d = reg.obtener(v.id)
    assert validar([], d)
    ev = _ev(v.id)
    del ev["tesis_valor"]
    ev["extra"] = 1
    err = validar(ev, d)
    assert "tesis_valor: falta" in err and "extra: campo no previsto" in err
    ev = _ev("otra:1")
    assert any("no coincide" in e for e in validar(ev, d))
    ev = copy.deepcopy(_ev(v.id))
    ev["encaje_tecnico"]["evidencia"], ev["encaje_tecnico"]["nivel"] = [], 5
    assert any("exige al menos una cita" in e for e in validar(ev, d))


def test_exportar_excluye_evaluadas(vac, perfil):
    reg, v = _reg(vac, perfil)
    datos = exportar(reg, top=5, perfil=perfil)
    assert [x["id"] for x in datos["vacantes"]] == [v.id] and datos["vacantes"][0]["descripcion"] == JD
    reg.guardar_evaluacion(v.id, _ev(v.id))
    assert exportar(reg, top=5)["vacantes"] == []
    assert len(exportar(reg, top=5, reevaluar=True)["vacantes"]) == 1
    assert len(exportar(reg, ids=[v.id, "no:existe"])["vacantes"]) == 1


def test_reporte_muestra_evaluacion(vac, perfil, tmp_path):
    reg, v = _reg(vac, perfil)
    reg.guardar_evaluacion(v.id, _ev(v.id))
    txt = generar(reg, tmp_path / "r.md").read_text(encoding="utf-8")
    assert "Evaluación /evaluar: postular" in txt and "Tesis de valor" in txt


def test_cli_exportar_y_evaluar_guardar(vac, perfil, tmp_path, monkeypatch, capsys):
    db = str(tmp_path / "t.db")
    reg = Registro(db)
    v = vac(descripcion=JD)
    rf, p = procesar(v, perfil)
    reg.guardar(v, rf, p)
    reg.cerrar()
    monkeypatch.setattr(cli, "cargar_perfil", lambda: cargar_perfil(CONFIG / "perfil.example.yaml"))
    monkeypatch.setattr(cli, "generar", lambda reg, **kw: tmp_path / "r.md")
    insumo = tmp_path / "insumo.json"
    assert cli.main(["--db", db, "exportar", "--salida", str(insumo)]) == 0
    assert json.loads(insumo.read_text(encoding="utf-8"))["vacantes"][0]["id"] == v.id

    malo = tmp_path / "malo.json"
    ev = _ev(v.id)
    ev["confianza"] = "total"
    malo.write_text(json.dumps(ev), encoding="utf-8")
    assert cli.main(["--db", db, "evaluar-guardar", v.id, str(malo)]) == 2
    bueno = tmp_path / "bueno.json"
    bueno.write_text(json.dumps(_ev(v.id), ensure_ascii=False), encoding="utf-8")
    assert cli.main(["--db", db, "evaluar-guardar", v.id, str(bueno), "--validar"]) == 0
    assert Registro(db).evaluacion(v.id) is None
    assert cli.main(["--db", db, "evaluar-guardar", v.id, str(bueno)]) == 0
    assert Registro(db).evaluacion(v.id)["veredicto"] == "postular"
    assert cli.main(["--db", db, "evaluar-guardar", "no:existe", str(bueno)]) == 1
    capsys.readouterr()
