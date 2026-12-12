import json

from coworker.config import RAIZ
from coworker.fuentes import remotive

FIX = RAIZ / "tests" / "fixtures"


def test_remotive_parsea_fixture():
    vs = remotive.parsear(json.loads((FIX / "remotive.json").read_text(encoding="utf8")))
    assert len(vs) == 5
    v = vs[0]
    assert v.fuente == "remotive" and v.id.startswith("remotive:")
    assert v.titulo and v.url.startswith("https://remotive.com")
    assert "<" not in v.descripcion  # ya es texto plano


def test_remoteok_parsea_y_omite_cabecera_legal():
    from coworker.fuentes import remoteok
    vs = remoteok.parsear(json.loads((FIX / "remoteok.json").read_text(encoding="utf8")))
    assert len(vs) == 5 and all(v.fuente == "remoteok" for v in vs)
    assert any(v.salario_texto.startswith("USD") for v in vs)
    assert any(v.salario_texto == "" for v in vs)


def test_remoteok_coincidencia_por_consulta(vac):
    from coworker.fuentes import remoteok
    v = vac(titulo="Senior AI Engineer", etiquetas=["python"])
    assert remoteok._coincide(v, ["ai engineer"])
    assert not remoteok._coincide(v, ["llm engineer"])


def _json(n):
    return json.loads((FIX / n).read_text(encoding="utf8"))


def test_himalayas_jobicy_getonbrd_arbeitnow_parsean_fixture():
    from coworker.fuentes import arbeitnow, getonbrd, himalayas, jobicy
    casos = [(himalayas, "himalayas.json", 5), (jobicy, "jobicy.json", 5),
             (getonbrd, "getonbrd.json", 4), (arbeitnow, "arbeitnow.json", 5)]
    for mod, fx, n in casos:
        vs = mod.parsear(_json(fx))
        assert len(vs) == n, mod.__name__
        assert all(v.titulo and v.url and "<" not in v.descripcion for v in vs), mod.__name__


def test_getonbrd_salario_mensual_y_empresa():
    from coworker.fuentes import getonbrd
    v = getonbrd.parsear(_json("getonbrd.json"))[0]
    assert v.empresa == "Prect.ai"
    assert v.salario_texto == "USD 3000-4500 /mes"


def test_wwr_separa_empresa_y_cargo():
    from coworker.fuentes import wwr
    vs = wwr.parsear((FIX / "wwr.xml").read_bytes())
    assert len(vs) == 4
    assert vs[0].empresa == "Lemon.io" and vs[0].titulo == "Senior Magento Developer"


def test_ats_parsea_los_tres_tableros():
    from coworker.fuentes import ats
    gh = ats.parsear_greenhouse(_json("ats_greenhouse.json"), "anthropic")
    lv = ats.parsear_lever(_json("ats_lever.json"), "palantir")
    ab = ats.parsear_ashby(_json("ats_ashby.json"), "openai")
    for vs in (gh, lv, ab):
        assert len(vs) == 3 and all(v.titulo and v.url and v.descripcion for v in vs)
    assert all("&lt;" not in v.descripcion and "<div" not in v.descripcion for v in gh)
    assert gh[0].id.startswith("ats:greenhouse:anthropic:")


def test_linkedin_guest_parsea_tarjetas():
    from coworker.fuentes import linkedin_guest
    vs = linkedin_guest.parsear((FIX / "linkedin_guest.html").read_text(encoding="utf8"))
    assert len(vs) == 10
    v = vs[0]
    assert v.id == "linkedin_guest:4489050949" and v.titulo == "AI Engineer" and v.empresa
    assert "?" not in v.url and v.publicada.startswith("2026-")


def test_linkedin_guest_tope_de_dos_paginas(monkeypatch):
    from coworker.fuentes import linkedin_guest
    llamadas = []

    def falso(url, params=None, **kw):
        llamadas.append(params["start"])
        class R:  # noqa: E301
            text = (FIX / "linkedin_guest.html").read_text(encoding="utf8")
        return R()
    monkeypatch.setattr(linkedin_guest, "pedir", falso)
    linkedin_guest.buscar(["ai engineer"], max_paginas=9)
    assert llamadas == [0, 10]


def test_registro_aisla_fallos_y_respeta_apagadas(monkeypatch):
    from coworker import fuentes
    from coworker.fuentes.base import Detenido429

    def ok(c, t, **kw):
        return []

    def lanza429(c, t, **kw):
        raise Detenido429("https://x.test")

    def rompe(c, t, **kw):
        raise ValueError("boom")
    monkeypatch.setattr(fuentes.remotive, "buscar", ok)
    monkeypatch.setattr(fuentes.remoteok, "buscar", lanza429)
    monkeypatch.setattr(fuentes.jobicy, "buscar", rompe)
    cfg = {"consultas": ["ai engineer"], "fuentes": {
        "remotive": {"habilitada": True}, "remoteok": {"habilitada": True},
        "jobicy": {"habilitada": True}, "linkedin_guest": {"habilitada": False, "max_paginas": 2}}}
    r = {x.fuente: x.estado for x in fuentes.ejecutar(cfg)}
    assert r == {"remotive": "ok", "remoteok": "detenida_429", "jobicy": "error", "linkedin_guest": "apagada"}


def test_coincide_usa_palabras_completas(vac):
    from coworker.fuentes import remoteok
    assert not remoteok._coincide(vac(titulo="Package Maintainer", etiquetas=["email"]), ["ai engineer"])
    assert remoteok._coincide(vac(titulo="AI Engineers"), ["ai engineer"])
