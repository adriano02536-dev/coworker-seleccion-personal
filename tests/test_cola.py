import json

import pytest

from coworker.cli import main
from coworker.db import Registro
from coworker.puntuar import procesar
from coworker.seguimiento import canal_de


@pytest.fixture
def reg_con_vacante(vac, perfil):
    reg = Registro(":memory:")
    v = vac(descripcion="AI agents LLM remote work. $4000/month", id_externo="9")
    rf, p = procesar(v, perfil)
    reg.guardar(v, rf, p)
    return reg, None


def _id(reg):
    return reg.todas()[0]["id"]


def test_flujo_encolar_ok_enviada(reg_con_vacante):
    reg, _ = reg_con_vacante
    vid = _id(reg)
    assert reg.encolar(vid, "ats", "https://x", "/cv.pdf", "/m.txt") is True
    assert reg.encolar(vid, "ats", "https://x", "/cv.pdf", "/m.txt") is False
    assert reg.cola()[0]["estado"] == "pendiente_ok"
    reg.aprobar_envio(vid)
    reg.registrar_envio(vid, True, "ok")
    assert reg.cola()[0]["estado"] == "enviada"
    assert reg.obtener(vid)["marca"] == "postulada"
    campos = [r["campo"] for r in reg.con.execute("SELECT campo FROM historial WHERE vacante_id=?", (vid,))]
    assert "cola" in campos and "marca" in campos


def test_no_se_envia_sin_ok(reg_con_vacante):
    reg, _ = reg_con_vacante
    vid = _id(reg)
    reg.encolar(vid, "ats", "https://x", "/cv.pdf", "/m.txt")
    with pytest.raises(ValueError):
        reg.registrar_envio(vid, True)
    assert reg.obtener(vid)["marca"] in (None, "")


def test_envio_fallido_no_marca_postulada(reg_con_vacante):
    reg, _ = reg_con_vacante
    vid = _id(reg)
    reg.encolar(vid, "ats", "https://x", "/cv.pdf", "/m.txt")
    reg.aprobar_envio(vid)
    reg.registrar_envio(vid, False, "captcha")
    assert reg.cola()[0]["estado"] == "fallida"
    assert reg.obtener(vid)["marca"] in (None, "")


@pytest.mark.parametrize("url,canal", [
    ("https://www.getonbrd.com/jobs/x/applications/new", "getonbrd"),
    ("https://jobs.lever.co/acme/1", "ats"),
    ("https://boards.greenhouse.io/acme/jobs/1", "ats"),
    ("https://apply.workable.com/acme/j/1", "ats"),
    ("https://jobs.ashbyhq.com/acme/1", "ats"),
    ("https://pe.computrabajo.com/oferta-1", "portal"),
    ("https://www.bumeran.com.pe/empleo-1", "portal"),
    ("https://pe.indeed.com/viewjob?jk=1", "portal"),
    ("mailto:rrhh@acme.com", "correo"),
    ("https://www.linkedin.com/jobs/view/1", "manual"),
    ("https://otro.test/1", "manual"),
])
def test_canal_de(url, canal):
    assert canal_de(url) == canal


def test_cola_json_sin_descripcion(reg_con_vacante, tmp_path, capsys):
    reg, _ = reg_con_vacante
    vid = _id(reg)
    reg.encolar(vid, "ats", "https://x", "/cv.pdf", "/m.txt")
    reg.aprobar_envio(vid)
    reg.con.commit()
    from coworker.cli import cmd_cola, construir
    a = construir().parse_args(["cola", "--estado", "ok", "--json"])
    cmd_cola(a, reg)
    datos = json.loads(capsys.readouterr().out)
    assert set(datos[0]) == {"id", "canal", "enlace", "cv", "mensaje"}
    assert "AI agents" not in json.dumps(datos)
