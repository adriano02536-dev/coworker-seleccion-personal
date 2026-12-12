"""Modo económico (F10): compuertas Python antes de cualquier LLM.

1. `prefiltrar`: título IA, sin seniority alto ni país restringido (0 tokens).
2. `ats`: % de keywords del JD respaldadas por el CV maestro, citando ids (0 tokens, determinista).
3. `triage`: Haiku vía `claude -p` en UN solo lote, puntaje 1–5; sin ANTHROPIC_API_KEY (usa suscripción).
4. `top_sonnet`: solo triage ≥ 4.0 pasa a evaluación fina (/evaluar con Sonnet).
"""
from .config import cargar_perfil
import json
import os
import re
import subprocess
from pathlib import Path

TITULO_IA = re.compile(r"\b(ai|ia|ml|llm|genai|machine learning|inteligencia artificial|"
                       r"automat\w*|agent\w*|data scien\w*|prompt)\b", re.I)
SENIORITY = re.compile(r"\b(senior|sr\.?|lead|staff|principal|head|director|manager|gerente)\b", re.I)
PAIS_VETADO = re.compile(r"\b(india|uk|usa only|us only|europe only|eu only|canada only)\b", re.I)

# keyword -> patrón; se buscan en el JD y en el CV maestro
KEYWORDS = {
    "python": r"python", "sql": r"\bsql\b", "power bi": r"power ?bi", "excel": r"excel",
    "vba": r"\bvba\b|macros", "flask": r"flask", "html/css": r"\bhtml\b|\bcss\b",
    "power platform": r"power (platform|automate|apps)", "llm": r"\bllms?\b|large language",
    "claude": r"claude|anthropic", "agentes": r"\bagent(e|s|ic)?\w*", "prompt": r"prompt",
    "machine learning": r"machine learning|\bml\b", "automatización": r"automat\w*",
    "dashboard": r"dashboard", "api": r"\bapis?\b", "rag": r"\brag\b", "langchain": r"langchain",
    "aws": r"\baws\b|bedrock", "azure": r"azure", "gcp": r"\bgcp\b|google cloud",
    "docker": r"docker", "kubernetes": r"kubernetes|\bk8s\b", "typescript": r"typescript|node",
    "fastapi": r"fastapi", "pytorch": r"pytorch|tensorflow", "git": r"\bgit(hub)?\b",
    "inglés": r"ingl[eé]s|english", "sap": r"\bsap\b", "lean/six sigma": r"lean|six sigma",
}


def prefiltrar(filas: list[dict], terminos: list[str] | None = None) -> tuple[list[dict], dict]:
    """Devuelve (pasan, motivos_conteo). Cada fila necesita titulo y ubicacion/descripcion."""
    pasan, motivos = [], {"titulo": 0, "seniority": 0, "pais": 0}
    patron = (re.compile("|".join(r"\b" + re.escape(t) + r"\b" for t in terminos), re.I)
              if terminos else TITULO_IA)
    for f in filas:
        tit = f.get("titulo") or ""
        lugar = f"{tit} {f.get('ubicacion') or ''}"
        if not patron.search(tit):
            motivos["titulo"] += 1
        elif SENIORITY.search(tit):
            motivos["seniority"] += 1
        elif PAIS_VETADO.search(lugar):
            motivos["pais"] += 1
        else:
            pasan.append(f)
    return pasan, motivos


def indice_cv(cv: str) -> dict[str, list[str]]:
    """keyword -> ids del CV maestro que la respaldan."""
    idx: dict[str, list[str]] = {}
    for ln in cv.splitlines():
        m = re.search(r"\[([a-z0-9-]+)\]", ln)
        if not m:
            continue
        for k, pat in KEYWORDS.items():
            if re.search(pat, ln, re.I):
                idx.setdefault(k, []).append(m.group(1))
    return idx


def ats(jd: str, idx: dict[str, list[str]]) -> dict:
    pedidas = [k for k, pat in KEYWORDS.items() if re.search(pat, jd or "", re.I)]
    cubiertas = {k: idx[k] for k in pedidas if k in idx}
    brechas = [k for k in pedidas if k not in idx]
    pct = round(100 * len(cubiertas) / len(pedidas)) if pedidas else 0
    return {"pct": pct, "cubiertas": cubiertas, "brechas": brechas}


def _prompt(lote: list[dict], lente: str = "") -> str:
    items = "\n".join(f'{{"id":"{f["id"]}","titulo":{json.dumps(f.get("titulo") or "")},'
                      f'"empresa":{json.dumps(f.get("empresa") or "")},"ats":{f.get("ats_pct", 0)},'
                      f'"jd":{json.dumps((f.get("descripcion") or "")[:600])}}}' for f in lote)
    perfil_txt = lente or "un profesional en búsqueda de empleo remoto"
    return (f"Triage de vacantes para: {perfil_txt}. Puntúa encaje 1.0-5.0. "
            "Responde SOLO un JSON array [{\"id\":...,\"score\":n,\"razon\":\"<=12 palabras\"}].\n" + items)


def correr_claude(prompt: str, modelo: str = "haiku") -> str:
    """`claude -p` con OAuth: se quita ANTHROPIC_API_KEY del entorno del subproceso."""
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    r = subprocess.run(["claude", "-p", "--model", modelo, "--output-format", "json"],
                       input=prompt, capture_output=True, text=True, encoding="utf-8",
                       env=env, timeout=300, shell=os.name == "nt")
    if r.returncode != 0:
        raise RuntimeError(f"claude -p falló ({r.returncode}): {r.stderr[:200]}")
    return r.stdout


def _parsear(salida: str) -> tuple[list[dict], dict]:
    uso = {}
    try:
        env = json.loads(salida)
        if isinstance(env, dict) and "result" in env:
            uso = {"costo_usd": env.get("total_cost_usd"), "uso": env.get("usage")}
            salida = env["result"]
    except json.JSONDecodeError:
        pass
    m = re.search(r"\[.*\]", salida, re.S)
    return (json.loads(m.group()) if m else []), uso


def triage(lote: list[dict], runner=correr_claude) -> tuple[dict[str, dict], dict]:
    if not lote:
        return {}, {}
    datos, uso = _parsear(runner(_prompt(lote, cargar_perfil().get("lente", ""))))
    ids = {f["id"] for f in lote}
    return {d["id"]: d for d in datos if d.get("id") in ids}, uso


def top_sonnet(filas: list[dict], umbral: float = 4.0, n: int = 5) -> list[dict]:
    ok = [f for f in filas if (f.get("triage") or 0) >= umbral]
    return sorted(ok, key=lambda f: (-f["triage"], -f.get("ats_pct", 0)))[:n]


def cargar_cv(ruta: Path) -> dict[str, list[str]]:
    return indice_cv(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
