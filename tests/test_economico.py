import json

from coworker import economico as eco

CV = """[tec7] Python – Intermedio
[tec5] SQL Server – Avanzado
[cur4] Anthropic – Claude 101, Claude Code y Uso de APIs
"""


def test_prefiltro_descarta_titulo_seniority_y_pais():
    filas = [{"id": "a", "titulo": "AI Engineer"}, {"id": "b", "titulo": "Contador"},
             {"id": "c", "titulo": "Senior ML Engineer"},
             {"id": "d", "titulo": "LLM Engineer (India)"}]
    pasan, mot = eco.prefiltrar(filas)
    assert [f["id"] for f in pasan] == ["a"]
    assert mot == {"titulo": 1, "seniority": 1, "pais": 1}


def test_ats_cita_ids_y_marca_brechas():
    idx = eco.indice_cv(CV)
    r = eco.ats("Python, SQL, Docker y Claude", idx)
    assert r["cubiertas"]["python"] == ["tec7"]
    assert r["brechas"] == ["docker"]
    assert r["pct"] == 75


def test_ats_sin_keywords_es_cero():
    assert eco.ats("", {})["pct"] == 0


def test_triage_un_solo_lote_y_top():
    llamadas = []

    def falso(prompt):
        llamadas.append(prompt)
        res = json.dumps([{"id": "a", "score": 4.5, "razon": "x"}, {"id": "zz", "score": 5}])
        return json.dumps({"result": res, "total_cost_usd": 0.001})

    lote = [{"id": "a", "titulo": "AI", "ats_pct": 80}, {"id": "b", "titulo": "ML", "ats_pct": 50}]
    res, uso = eco.triage(lote, runner=falso)
    assert len(llamadas) == 1 and set(res) == {"a"} and uso["costo_usd"] == 0.001
    for f in lote:
        f["triage"] = res.get(f["id"], {}).get("score", 0)
    assert [f["id"] for f in eco.top_sonnet(lote)] == ["a"]


def test_correr_claude_quita_api_key(monkeypatch):
    visto = {}

    class R:
        returncode, stdout, stderr = 0, "[]", ""

    def run(*a, **k):
        visto.update(k["env"])
        return R()

    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setattr(eco.subprocess, "run", run)
    eco.correr_claude("hola")
    assert "ANTHROPIC_API_KEY" not in visto
