import argparse

import yaml

from coworker import config, iniciar


def _args(**k):
    base = dict(rol="analista de datos", terminos="sql, power bi", anios=2, piso=3000,
                no_interactivo=True, forzar=False)
    return argparse.Namespace(**{**base, **k})


def test_construir_perfil_es_coherente():
    p = iniciar.construir_perfil("analista de datos", ["sql", "power bi"], 4, 3000)
    assert "sql" in p["palabras_relevancia_ia"] and p["anios_max"] == 4
    assert p["consultas"] == p["palabras_ia_fuertes"]
    assert "senior" in p["titulo_excluir_seniority"]


def test_iniciar_escribe_perfil_y_no_pisa(tmp_path, monkeypatch):
    (tmp_path / "perfil.example.yaml").write_text(
        (config.CONFIG / "perfil.example.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(iniciar, "CONFIG", tmp_path)
    assert iniciar.iniciar(_args()) == 0
    perfil = yaml.safe_load((tmp_path / "perfil.yaml").read_text(encoding="utf-8"))
    assert perfil["rol_objetivo"] == "analista de datos" and perfil["piso_salarial_pen_mes"] == 3000
    assert iniciar.iniciar(_args()) == 1          # no sobrescribe sin --forzar
    assert iniciar.iniciar(_args(forzar=True)) == 0


def test_iniciar_sin_rol_falla(tmp_path, monkeypatch):
    monkeypatch.setattr(iniciar, "CONFIG", tmp_path)
    assert iniciar.iniciar(_args(rol=None)) == 1


def test_consultas_del_perfil_mandan(tmp_path, monkeypatch):
    (tmp_path / "fuentes.yaml").write_text("consultas: [x]\n", encoding="utf-8")
    (tmp_path / "perfil.yaml").write_text("consultas: [analista]\n", encoding="utf-8")
    monkeypatch.setattr(config, "CONFIG", tmp_path)
    assert config.cargar_fuentes()["consultas"] == ["analista"]
