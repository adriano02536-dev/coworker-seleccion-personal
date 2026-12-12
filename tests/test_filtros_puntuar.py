from coworker.filtros import SENAL_NEGOCIAR, SENAL_SALARIO, evaluar
from coworker.puntuar import procesar

BASE = "Remote. Build LLM agents with MCP and tool use. "


def test_relevancia_descarta(perfil, vac):
    rf = evaluar(vac("Remote. Manage our sales pipeline. USD 5000/month", titulo="Account Executive"), perfil)
    assert (rf.estado, rf.motivo) == ("descartada", "relevancia")


def test_relevancia_por_descripcion_requiere_tres_terminos_fuertes(perfil, vac):
    una = evaluar(vac("Remote. Python backend, some AI exposure.", titulo="Backend Developer"), perfil)
    dos = evaluar(vac("Remote. Python backend building LLM agents with MCP and GenAI.", titulo="Backend Developer"), perfil)
    assert una.motivo == "relevancia"
    assert dos.motivo != "relevancia"


def test_titulo_en_espanol(perfil, vac):
    rf = evaluar(vac("Remoto. S/ 6,000 mensuales", titulo="Ingeniero de IA"), perfil)
    assert rf.estado == "aprobada"


def test_aprobada_usd_anual(perfil, vac):
    rf = evaluar(vac(BASE + "Salary $60,000 - $80,000 per year"), perfil)
    assert (rf.estado, rf.motivo) == ("aprobada", "")
    assert rf.salario.pen_mes_max == 25000


def test_salario_bajo_descarta(perfil, vac):
    rf = evaluar(vac(BASE + "Sueldo S/ 3,000 mensuales"), perfil)
    assert (rf.estado, rf.motivo) == ("descartada", "salario")


def test_rango_que_toca_piso_pasa_con_negociar(perfil, vac):
    rf = evaluar(vac(BASE + "S/ 3,000 - 4,000 mensuales"), perfil)
    assert rf.estado == "aprobada"
    assert SENAL_NEGOCIAR in rf.senales


def test_sin_salario_a_confirmar(perfil, vac):
    rf = evaluar(vac(BASE), perfil)
    assert (rf.estado, rf.motivo) == ("a_confirmar", "salario")
    assert SENAL_SALARIO in rf.senales


def test_salario_estructurado_tiene_prioridad(perfil, vac):
    rf = evaluar(vac(BASE + "Bonus of $500 per month", salario_texto="USD 90000-110000"), perfil)
    assert rf.salario.periodo == "año" and rf.salario.minimo == 90000


def test_modalidad_hasta_tres_dias_pasa_cuatro_descarta(perfil, vac):
    tres = evaluar(vac("Hybrid, 3 days per week in office. LLM agents. USD 4000/month"), perfil)
    cuatro = evaluar(vac("Hybrid, 4 days per week in office. LLM agents. USD 4000/month"), perfil)
    assert tres.estado == "aprobada"
    assert (cuatro.estado, cuatro.motivo) == ("descartada", "modalidad")


def test_hibrido_sin_dias_y_sin_salario_acumulan(perfil, vac):
    rf = evaluar(vac("Hybrid role building LLM agents."), perfil)
    assert (rf.estado, rf.motivo) == ("a_confirmar", "salario")


def test_descarte_posterior_gana_a_confirmar(perfil, vac):
    rf = evaluar(vac("On-site in Lima. LLM agents."), perfil)
    assert (rf.estado, rf.motivo) == ("descartada", "modalidad")


def test_red_flags_duras_descartan(perfil, vac):
    hub = evaluar(vac(BASE + "USD 5000/month. We use Hubstaff to track activity."), perfil)
    teams = evaluar(vac(BASE + "USD 5000/month. You must be always online on Teams."), perfil)
    assert hub.motivo == "autonomia:hubstaff"
    assert teams.motivo == "autonomia:always online"


def test_red_flag_negada_no_descarta(perfil, vac):
    rf = evaluar(vac(BASE + "USD 5000/month. No time tracking, no camera on policy. Async-first."), perfil)
    assert rf.estado == "aprobada"


def test_puntaje_desglose_y_evidencia(perfil, vac):
    texto = ("Remote, async culture with ownership. USD 6000/month. Build multi-agent orchestration with MCP, "
             "Claude and function calling. Reduce operational costs, remove bottlenecks and report KPIs and ROI.")
    rf, p = procesar(vac(texto), perfil)
    assert rf.estado == "aprobada"
    assert set(p.desglose) == {"encaje_tecnico", "impacto_profesional", "autonomia", "compensacion", "modalidad"}
    assert p.desglose["encaje_tecnico"] == 35 and p.desglose["modalidad"] == 10
    assert p.total >= 85
    # la evidencia es literal del JD
    for frases in p.evidencia.values():
        for f in frases:
            assert f.rstrip("…") in texto or f in texto


def test_puntaje_soft_flags_y_a_confirmar_restan(perfil, vac):
    _, alto = procesar(vac(BASE + "USD 6000/month. Async. KPIs."), perfil)
    _, bajo = procesar(vac("Hybrid. LLM agents with MCP. Daily standup. KPIs."), perfil)
    assert bajo.desglose["compensacion"] == 3.0
    assert bajo.desglose["modalidad"] == 7.0  # híbrido sin días pasa (no cuenta como a_confirmar)
    assert bajo.desglose["autonomia"] < alto.desglose["autonomia"]
    assert bajo.total < alto.total


def test_seniority_descarta_por_titulo_y_anios(perfil, vac):
    sr = evaluar(vac("Remote. S/ 9,000. AI agents.", titulo="Senior AI Engineer"), perfil)
    anios = evaluar(vac("Remote. S/ 9,000. 8+ years of professional software development.", titulo="AI Engineer"), perfil)
    jr = evaluar(vac("Remote. S/ 9,000. 2 years of experience.", titulo="AI Engineer"), perfil)
    assert sr.motivo == "seniority" and anios.motivo == "seniority"
    assert jr.estado == "aprobada"


def test_seniority_ignora_antiguedad_de_la_empresa(perfil, vac):
    r = evaluar(vac("Remote. S/ 9,000. Empresa con más de 11 años en el mercado. AI agents.", titulo="AI Engineer"), perfil)
    assert r.motivo != "seniority"


def test_seniority_rango_usa_el_minimo(perfil, vac):
    r = evaluar(vac("Remote. S/ 9,000. Entre 2 y 5 años de experiencia en producto digital. AI agents.", titulo="AI Engineer"), perfil)
    assert r.motivo != "seniority"


def test_relevancia_excluye_titulos_no_ia(perfil, vac):
    r = evaluar(vac("Remote. automation, agent, ia, operations.", titulo="Finance Systems & Operations Lead"), perfil)
    assert r.motivo == "relevancia"
