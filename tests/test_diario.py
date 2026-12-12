from coworker import cli
from coworker.db import Registro


def test_diario_ejecuta_los_tres_pasos_y_tolera_un_fallo(monkeypatch, tmp_path, capsys):
    llamados = []
    (tmp_path / "career-ops").mkdir()
    monkeypatch.setattr(cli, "RAIZ", tmp_path)
    monkeypatch.setattr(cli, "cmd_buscar", lambda a, reg: llamados.append("buscar") or 0)

    def roto(a, reg):
        llamados.append("sync")
        raise RuntimeError("sin career-ops")

    monkeypatch.setattr(cli, "cmd_sync", roto)
    monkeypatch.setattr(cli, "cmd_economico", lambda a, reg: llamados.append("economico") or 0)
    reg = Registro(str(tmp_path / "t.db"))
    try:
        rc = cli.cmd_diario(None, reg)
    finally:
        reg.cerrar()
    assert llamados == ["buscar", "sync", "economico"]
    assert rc == 1
    assert "cola de envío: 0" in capsys.readouterr().out


def test_diario_omite_sync_sin_career_ops(monkeypatch, tmp_path):
    llamados = []
    monkeypatch.setattr(cli, "RAIZ", tmp_path)
    monkeypatch.setattr(cli, "cmd_buscar", lambda a, reg: llamados.append("buscar") or 0)
    monkeypatch.setattr(cli, "cmd_sync", lambda a, reg: llamados.append("sync") or 0)
    monkeypatch.setattr(cli, "cmd_economico", lambda a, reg: llamados.append("economico") or 0)
    reg = Registro(str(tmp_path / "t.db"))
    try:
        assert cli.cmd_diario(None, reg) == 0
    finally:
        reg.cerrar()
    assert llamados == ["buscar", "economico"]
