import pytest

from coworker.normalizar import (contiene, detectar_modalidad, html_a_texto, menciones, parsear_salario,
                                 salario_de_numeros)


# ---------------------------------------------------------------- texto

def test_html_a_texto_separa_bloques_y_quita_script():
    t = html_a_texto("<p>Hola&nbsp;mundo</p><ul><li>Uno</li><li>Dos</li></ul><script>x()</script>")
    assert t.splitlines() == ["Hola mundo", "Uno", "Dos"]


def test_contiene_limites_plural_y_tildes():
    assert contiene("Build AI agents", "agent")
    assert contiene("Automatizacion de procesos", "automatización")
    assert not contiene("OpenAI partner", "ai")
    assert not contiene("management", "agent")


def test_menciones_omite_negadas():
    texto = "We do not use time tracking. Flexible hours."
    assert menciones(texto, "time tracking", negadas=False) == []
    assert menciones(texto, "time tracking") == ["We do not use time tracking."]


# ---------------------------------------------------------------- salario

@pytest.mark.parametrize("texto, moneda, periodo, pen_min, pen_max", [
    ("Salary: $60,000 - $80,000 per year", "USD", "año", 18750, 25000),
    ("USD 60k–80k/año", "USD", "año", 18750, 25000),
    ("Compensation 60-80k USD annually", "USD", "año", 18750, 25000),
    ("S/ 3,000 mensuales", "PEN", "mes", 3000, 3000),
    ("Sueldo: S/. 4 500 al mes", "PEN", "mes", 4500, 4500),
    ("Pagamos 4000 soles mensuales", "PEN", "mes", 4000, 4000),
    ("€55.000 brutos anuales", "EUR", "año", 18792, 18792),
    ("$40/hour contractor", "USD", "hora", 24000, 24000),
    ("USD 2,500 - 3,500 per month", "USD", "mes", 9375, 13125),
    ("$120k base", "USD", "año", 37500, 37500),              # periodo inferido por magnitud
    ("Salario mensual: USD 3000", "USD", "mes", 11250, 11250),  # periodo antes de la cifra
])
def test_parsear_salario(perfil, texto, moneda, periodo, pen_min, pen_max):
    s = parsear_salario(texto, perfil)
    assert (s.moneda, s.periodo, s.pen_mes_min, s.pen_mes_max) == (moneda, periodo, pen_min, pen_max)


@pytest.mark.parametrize("texto", [
    "5+ years of experience with Python and 401k plan",
    "We raised $1.5M from investors",
    "Series B, $15M funding round",
    "Lunch stipend of $15",
    "",
])
def test_sin_salario(perfil, texto):
    assert parsear_salario(texto, perfil) is None


def test_estructurado_acepta_sin_moneda(perfil):
    s = parsear_salario("60000-80000", perfil, estructurado=True)
    assert (s.moneda, s.periodo, s.periodo_inferido) == ("USD", "año", True)


def test_salario_de_numeros(perfil):
    s = salario_de_numeros(50000, None, "USD", "año", perfil)
    assert s.pen_mes_min == s.pen_mes_max == 15625
    assert salario_de_numeros(None, None, "USD", "año", perfil) is None


# ---------------------------------------------------------------- modalidad

@pytest.mark.parametrize("texto, tipo, dias", [
    ("Fully remote, work from anywhere in LATAM", "remoto", None),
    ("Trabajo 100% remoto", "remoto", None),
    ("Hybrid: 1 day/week in the office (San Isidro)", "hibrido", 1),
    ("Modalidad híbrida, 1 vez por semana en oficina", "hibrido", 1),
    ("Híbrido: un día a la semana presencial", "hibrido", 1),
    ("Hybrid role, 2 days a week in office", "hibrido", 2),
    ("Hybrid, 2-3 days per week on-site", "hibrido", 3),
    ("Remote-first; 3 days in the office for onboarding", "hibrido", 3),
    ("We meet in the office once a week", "hibrido", 1),
    ("Hybrid: 2 days per month at our office", "hibrido", 1),
    ("Modalidad híbrida", "hibrido", None),
    ("Trabajo presencial en La Molina", "presencial", None),
    ("This is not a remote position", "presencial", None),
    ("On-site role in Lima", "presencial", None),
    ("Remote. Experience with hybrid search and RAG", "remoto", None),
    ("Build LLM pipelines", "desconocida", None),
])
def test_modalidad(texto, tipo, dias):
    m = detectar_modalidad(texto)
    assert (m.tipo, m.dias) == (tipo, dias)


def test_dias_semana_sin_contexto_de_oficina_no_cuenta():
    # "5 days a week" sin oficina/presencial en la frase no es asistencia presencial
    assert detectar_modalidad("Remote. Full-time, 5 days a week").tipo == "remoto"
