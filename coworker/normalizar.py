"""Normalización: HTML→texto, términos, frases evidencia, salario (→ PEN/mes) y modalidad."""
import math
import re
import unicodedata

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from .modelos import Modalidad, Salario

# ---------------------------------------------------------------- texto


def html_a_texto(html: str) -> str:
    """HTML a texto plano; los bloques (p, li, br, h*) quedan en líneas separadas."""
    if not html:
        return ""
    if "<" not in html:
        return _limpiar_espacios(html)
    html = re.sub(r"(?i)<br\s*/?>|</(?:p|li|div|h[1-6]|tr|ul|ol)>", "\n", html)
    arbol = HTMLParser(html)
    for nodo in arbol.css("script, style"):
        nodo.decompose()
    return _limpiar_espacios(arbol.text(separator=" "))


def _limpiar_espacios(t: str) -> str:
    lineas = (re.sub(r"[ \t ]+", " ", ln).strip() for ln in t.splitlines())
    return "\n".join(ln for ln in lineas if ln)


def plano(t: str) -> str:
    """Minúsculas sin tildes (para comparar términos)."""
    t = unicodedata.normalize("NFKD", t.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def frases(texto: str) -> list[str]:
    partes = re.split(r"\n+|(?<=[.!?;])\s+", texto)
    return [p.strip() for p in partes if p.strip()]


def _patron(termino: str) -> re.Pattern:
    t = plano(termino).strip()
    plural = "(?:s|es)?" if t[-1:].isalpha() else ""
    return re.compile(rf"(?<!\w){re.escape(t)}{plural}(?!\w)")


def contiene(texto: str, termino: str) -> bool:
    """Término con límites de palabra (tolera plural y tildes)."""
    return _patron(termino).search(plano(texto)) is not None


_NEGACION = re.compile(r"(?<!\w)(?:no|not|don'?t|doesn'?t|never|without|sin|nunca|ni|zero)(?!\w)")


def menciones(texto: str, termino: str, negadas: bool = True) -> list[str]:
    """Frases del texto que contienen el término. Con negadas=False omite 'no time tracking'."""
    pat, salida = _patron(termino), []
    for f in frases(texto):
        fp = plano(f)
        m = pat.search(fp)
        if not m:
            continue
        if not negadas and _NEGACION.search(fp[max(0, m.start() - 30):m.start()]):
            continue
        salida.append(recortar(f))
    return salida


def recortar(frase: str, n: int = 180) -> str:
    return frase if len(frase) <= n else frase[: n - 1].rstrip() + "…"


# ---------------------------------------------------------------- salario

_NUM = r"(?<![\d.,])(?:\d{1,3}(?:[.,  ]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)(?![.,]?\d)"
_MON_PRE = r"(?:s/\.?|us\$|usd|pen(?![a-z])|eur(?![a-z])|€|\$)"
_MON_POST = r"(?:usd|pen(?![a-z])|eur(?:os?)?(?![a-z])|€|soles?(?![a-z])|d[oó]lares|dollars?(?![a-z]))"
_SEP = r"(?:-|–|—|to(?![a-z])|a(?![a-z])|hasta|and(?![a-z])|y(?![a-z]))"
_GRANDE = r"(?!\s*(?:m(?![a-z])|mm(?![a-z])|b(?![a-z])|bn(?![a-z])|million|billion|mill[oó]n|millones))"
_RE_SALARIO = re.compile(
    rf"(?P<c1>{_MON_PRE})?\s*(?P<n1>{_NUM})\s*(?P<k1>k(?![a-z]))?{_GRANDE}"
    rf"(?:\s*{_SEP}\s*(?P<c2>{_MON_PRE})?\s*(?P<n2>{_NUM})\s*(?P<k2>k(?![a-z]))?{_GRANDE})?"
    rf"(?:\s*(?P<c3>{_MON_POST}))?"
)
_PERIODOS = [
    ("hora", r"/\s*(?:hour|hr|h|hora)(?![a-z])|per\s+hour|an\s+hour|hourly|por\s+hora|la\s+hora"),
    ("semana", r"/\s*(?:week|wk|semana)(?![a-z])|per\s+week|a\s+week|weekly|semanal|por\s+semana"),
    ("mes", r"/\s*(?:month|mo|mes|m)(?![a-z])|per\s+month|a\s+month|monthly|mensual(?:es)?|al\s+mes|por\s+mes"),
    ("año", r"/\s*(?:year|yr|y|a[nñ]o)(?![a-z])|per\s+(?:year|annum)|a\s+year|annual(?:ly)?|yearly|"
            r"anual(?:es)?|al\s+a[nñ]o|por\s+a[nñ]o|p\.?a\.?(?![a-z])|brutos?\s+anuales"),
]


def _moneda(token: str | None) -> str | None:
    if not token:
        return None
    t = token.lower()
    if t.startswith(("s/", "pen", "sol")):
        return "PEN"
    if t.startswith(("eur", "€")):
        return "EUR"
    return "USD"


def _numero(s: str) -> float:
    s = s.replace(" ", " ")
    m = re.fullmatch(r"(\d{1,3}(?:[., ]\d{3})+)(?:[.,](\d{1,2}))?", s)
    if m:
        return float(re.sub(r"[., ]", "", m.group(1)) + "." + (m.group(2) or "0"))
    return float(s.replace(",", "."))


def _periodo(antes: str, despues: str) -> tuple[str | None, int]:
    """(periodo, largo del periodo pegado a la cifra; 0 si se halló en la ventana o no hay)."""
    for nombre, pat in _PERIODOS:  # primero lo que sigue a la cifra
        pegado = re.match(rf"\s*(?:{pat})", despues)
        if pegado:
            return nombre, pegado.end()
    for ventana in (despues, antes):
        for nombre, pat in _PERIODOS:
            if re.search(rf"(?<![a-z])(?:{pat})", ventana):
                return nombre, 0
    return None, 0


def _inferir_periodo(valor: float, moneda: str) -> str:
    umbral_anual = 40000 if moneda == "PEN" else 15000
    if valor >= umbral_anual:
        return "año"
    return "hora" if valor < 200 else "mes"


def a_pen_mes(valor: float, moneda: str, periodo: str, perfil: dict) -> float:
    tasa = perfil["tasas_fx_a_pen"].get(moneda, 1.0)
    factor = perfil["factor_periodo_a_mes"].get(periodo, 1.0)
    return valor * tasa * factor


def parsear_salario(texto: str, perfil: dict, estructurado: bool = False) -> Salario | None:
    """Primera cifra salarial plausible del texto.

    estructurado=True (campo salario del portal): acepta cifras sin moneda (USD) y periodo inferido
    por magnitud. En la descripción se exige moneda y no se infiere 'hora' para cifras sueltas < 200.
    """
    if not texto:
        return None
    low = texto.lower()
    for m in _RE_SALARIO.finditer(low):
        c1, c2, c3 = m.group("c1"), m.group("c2"), m.group("c3")
        moneda = _moneda(c1) or _moneda(c2) or _moneda(c3)
        if moneda is None:
            if not estructurado:
                continue
            moneda = "USD"
        n1 = _numero(m.group("n1"))
        n2 = _numero(m.group("n2")) if m.group("n2") else None
        k1, k2 = bool(m.group("k1")), bool(m.group("k2"))
        if k1:
            n1 *= 1000
        if n2 is not None:
            if k2:
                n2 *= 1000
                if not k1 and n1 < 1000:  # "60-80k"
                    n1 *= 1000
        if n1 < 5:
            continue
        minimo, maximo = (n1, n2) if n2 and n2 >= n1 else (n1, n1)
        periodo, largo = _periodo(low[max(0, m.start() - 40):m.start()], low[m.end():m.end() + 40])
        inferido = periodo is None
        if inferido:
            if not estructurado and maximo < 200:
                continue
            periodo = _inferir_periodo(maximo, moneda)
        pen_min = a_pen_mes(minimo, moneda, periodo, perfil)
        pen_max = a_pen_mes(maximo, moneda, periodo, perfil)
        if not 300 <= pen_max <= 300000:  # cifra implausible para un sueldo mensual
            continue
        return Salario(minimo, maximo, moneda, periodo, texto[m.start():m.end() + largo].strip(), inferido,
                       round(pen_min), round(pen_max))
    return None


def salario_de_numeros(minimo: float | None, maximo: float | None, moneda: str, periodo: str,
                       perfil: dict) -> Salario | None:
    """Para portales que dan el salario en campos numéricos (lo usan los adaptadores de F3)."""
    if not minimo and not maximo:
        return None
    minimo, maximo = float(minimo or maximo), float(maximo or minimo)
    original = f"{moneda} {minimo:,.0f}" + (f"–{maximo:,.0f}" if maximo != minimo else "") + f" /{periodo}"
    return Salario(minimo, maximo, moneda, periodo, original, False,
                   round(a_pen_mes(minimo, moneda, periodo, perfil)),
                   round(a_pen_mes(maximo, moneda, periodo, perfil)))


# ---------------------------------------------------------------- modalidad

_PAL_NUM = {"one": 1, "un": 1, "uno": 1, "una": 1, "two": 2, "dos": 2, "three": 3, "tres": 3,
            "four": 4, "cuatro": 4, "five": 5, "cinco": 5}
_N = r"(?:\d|one|two|three|four|five|un[oa]?|dos|tres|cuatro|cinco)"
_RANGO = rf"(?P<a>{_N})(?:\s*(?:-|–|to|a|o|or)\s*(?P<b>{_N}))?"
_UNIDAD = r"(?:\s*x(?![a-z])|\s*(?:days?|d[ií]as?|veces|vez|times?))"
_RE_DIAS_PERIODO = re.compile(
    rf"(?<![\w-]){_RANGO}{_UNIDAD}\s*(?:(?:a|per|por|each|every|/|al|a\s+la|cada)\s*)?(?:the\s+)?"
    r"(?P<u>week|semana|month|mes)")
_RE_DIAS_OFICINA = re.compile(
    rf"(?<![\w-]){_RANGO}\s*(?:days?|d[ií]as?)\s+(?:(?:a|per)\s+week\s+)?"
    r"(?:in(?:\s+the)?\s+office|on-?site|at\s+(?:the|our)\s+office|en\s+(?:la\s+)?oficina|presencial(?:es)?|in[\s-]person)")
_RE_VECES = re.compile(r"(?P<w>once|twice)\s+(?:a|per|every)\s+(?P<u>week|month)")
_RE_CONTEXTO_OFICINA = re.compile(
    r"office|oficina|on-?site|presencial|in[\s-]person|h[ií]brid|hybrid|sede|headquarters|campus")
_RE_REMOTO = re.compile(
    r"remot[oae]s?(?![a-z])|remote|teletrabajo|home\s*office|work\s+from\s+(?:home|anywhere)|wfh(?![a-z])|"
    r"trabajo\s+a\s+distancia")
_RE_NO_REMOTO = re.compile(
    r"(?<![a-z])(?:not|no|non|isn'?t|is\s+not)[\s-]+(?:a\s+|es\s+|fully\s+)?remot")
_RE_HIBRIDO = re.compile(r"(?:h[ií]brid[oa]?|hybrid)(?!\s+(?:search|cloud|rag|retrieval|models?|approach|"
                         r"architecture|b[uú]squeda|nube|modelos?))")
_RE_PRESENCIAL = re.compile(r"presencial|on-?site|in-?office|office-based|in[\s-]person|en\s+oficina")


def _a_int(tok: str | None) -> int | None:
    if not tok:
        return None
    return int(tok) if tok.isdigit() else _PAL_NUM.get(tok)


def _dias_por_semana(n: int, unidad: str) -> int:
    return n if unidad in ("week", "semana") else math.ceil(n / 4.33)


def detectar_modalidad(texto: str) -> Modalidad:
    """Tipo y días presenciales/semana. Con varias menciones toma el máximo (conservador)."""
    dias, evid = [], []
    for f in frases(texto):
        fl = f.lower()
        for m in _RE_DIAS_PERIODO.finditer(fl):
            if not _RE_CONTEXTO_OFICINA.search(fl):
                continue
            n = max(x for x in (_a_int(m.group("a")), _a_int(m.group("b"))) if x is not None)
            dias.append(_dias_por_semana(n, m.group("u")))
            evid.append(recortar(f))
        for m in _RE_DIAS_OFICINA.finditer(fl):
            n = max(x for x in (_a_int(m.group("a")), _a_int(m.group("b"))) if x is not None)
            dias.append(n)
            evid.append(recortar(f))
        for m in _RE_VECES.finditer(fl):
            if _RE_CONTEXTO_OFICINA.search(fl):
                dias.append(_dias_por_semana(1 if m.group("w") == "once" else 2, m.group("u")))
                evid.append(recortar(f))
    evid = list(dict.fromkeys(evid))[:3]
    if dias:
        return Modalidad("hibrido", max(dias), evid)
    low = texto.lower()
    for tipo, patron in (("hibrido", _RE_HIBRIDO), ("presencial", _RE_NO_REMOTO),
                         ("remoto", _RE_REMOTO), ("presencial", _RE_PRESENCIAL)):
        if patron.search(low):
            return Modalidad(tipo, None, [recortar(f) for f in frases(texto) if patron.search(f.lower())][:2])
    return Modalidad("desconocida", None, [])
