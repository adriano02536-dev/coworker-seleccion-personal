import pytest

from coworker.db import Registro
from coworker.dedupe import huella, misma_vacante
from coworker.puntuar import procesar

JD = "Remote. Build LLM agents with MCP. USD 5000/month."


@pytest.fixture
def reg():
    r = Registro(":memory:")
    yield r
    r.cerrar()


def _guardar(reg, perfil, v):
    rf, p = procesar(v, perfil)
    return reg.guardar(v, rf, p)


def test_huella_ignora_sufijos_y_ruido():
    assert misma_vacante(huella("Acme Inc.", "AI Engineer (Remote)"), huella("ACME", "AI Engineer - LATAM"))
    assert not misma_vacante(huella("Acme", "Senior AI Engineer"), huella("Acme", "AI Engineer"))
    assert not misma_vacante(huella("Acme", "AI Engineer"), huella("Globex", "AI Engineer"))


def test_dedupe_entre_portales(reg, perfil, vac):
    assert _guardar(reg, perfil, vac(JD, fuente="remotive", id_externo="10", empresa="Acme Inc")) == "nueva"
    assert _guardar(reg, perfil, vac(JD, fuente="getonbrd", id_externo="abc", empresa="ACME",
                                     titulo="AI Engineer (Remote)")) == "duplicada"
    assert reg.obtener("getonbrd:abc")["duplicada_de"] == "remotive:10"
    assert [d["id"] for d in reg.todas()] == ["remotive:10"]
    assert reg.embudo() == {"aprobada": 1}


def test_upsert_mismo_id(reg, perfil, vac):
    assert _guardar(reg, perfil, vac(JD)) == "nueva"
    assert _guardar(reg, perfil, vac(JD + " Daily standup.")) == "actualizada"
    assert len(reg.todas()) == 1


def test_repuntuar_conserva_marca(reg, perfil, vac):
    _guardar(reg, perfil, vac(JD))
    reg.marcar("remotive:1", "interesa")
    perfil_alto = {**perfil, "piso_salarial_pen_mes": 30000}
    assert reg.repuntuar(perfil_alto) == 1
    d = reg.obtener("remotive:1")
    assert (d["estado"], d["motivo"], d["marca"]) == ("descartada", "salario", "interesa")
    reg.repuntuar(perfil)
    assert reg.obtener("remotive:1")["estado"] == "aprobada"


def test_guardar_tambien_conserva_marca(reg, perfil, vac):
    _guardar(reg, perfil, vac(JD))
    reg.marcar("remotive:1", "postulada")
    _guardar(reg, perfil, vac(JD))
    assert reg.obtener("remotive:1")["marca"] == "postulada"


def test_marca_invalida(reg, perfil, vac):
    _guardar(reg, perfil, vac(JD))
    with pytest.raises(ValueError):
        reg.marcar("remotive:1", "enviada")
    with pytest.raises(KeyError):
        reg.marcar("remotive:999", "interesa")


def test_ficha_guarda_desglose_evidencia_y_salario(reg, perfil, vac):
    _guardar(reg, perfil, vac(JD))
    d = reg.obtener("remotive:1")
    assert d["salario_pen_max"] == 18750 and d["salario_original"] == "USD 5000/month"
    assert d["modalidad"] == "remoto"
    assert "encaje_tecnico" in d["desglose"]
    assert d["evidencia"]["puntaje.encaje_tecnico"]


def test_cerrada_sale_del_listado(reg, perfil, vac):
    _guardar(reg, perfil, vac(JD))
    reg.marcar_cerrada("remotive:1")
    assert reg.todas() == []
    assert len(reg.todas(incluir_cerradas=True)) == 1


def test_corridas_fuentes_y_evaluacion(reg, perfil, vac):
    cid = reg.iniciar_corrida(["remotive", "remoteok"])
    reg.registrar_fuente(cid, "remotive", "ok", {"nueva": 3, "aprobada": 1})
    reg.registrar_fuente(cid, "remoteok", "429", error="Detenido429")
    reg.cerrar_corrida(cid)
    estados = {f["fuente"]: f["estado"] for f in reg.estado_fuentes()}
    assert estados == {"remotive": "ok", "remoteok": "429"}
    _guardar(reg, perfil, vac(JD))
    reg.guardar_evaluacion("remotive:1", {"tesis": "x"})
    assert reg.evaluacion("remotive:1") == {"tesis": "x"}
