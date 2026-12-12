"""Puente Coworker ↔ career-ops (F9).

- `co_aplicaciones`: espejo de career-ops/data/applications.md (solo lectura de ese archivo;
  career-ops escribe su tracker con set-status.mjs, aquí nunca se edita).
- `empresas`: lo que el usuario mapea a mano (prioridad, nota). Nunca se pisa.
- vista `mapa`: una fila por empresa con vacantes, mejor puntaje, estado en career-ops y prioridad.
- `migrar_pipeline`: agrega a career-ops/data/pipeline.md (## Pending) las vacantes no descartadas
  que aún no están ni en el pipeline ni en el tracker. 0 tokens: solo texto.
"""
import re
import sqlite3
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS co_aplicaciones (
    num INTEGER PRIMARY KEY, fecha TEXT, empresa TEXT, rol TEXT, score REAL,
    estado TEXT, pdf TEXT, reporte TEXT, notas TEXT, clave TEXT);
CREATE TABLE IF NOT EXISTS empresas (
    clave TEXT PRIMARY KEY, nombre TEXT, prioridad INTEGER, nota TEXT);
DROP VIEW IF EXISTS mapa;
CREATE VIEW mapa AS
WITH v AS (
    SELECT lower(trim(empresa)) clave, empresa, COUNT(*) n,
           SUM(estado='aprobada') aprobadas, SUM(estado='a_confirmar') a_confirmar,
           MAX(puntaje) mejor
    FROM vacantes WHERE duplicada_de IS NULL AND cerrada=0 AND coalesce(empresa,'')<>''
    GROUP BY 1),
c AS (
    SELECT clave, MAX(score) co_score, group_concat(estado, ',') co_estados, COUNT(*) co_n
    FROM co_aplicaciones GROUP BY clave),
k AS (SELECT clave FROM v UNION SELECT clave FROM c UNION SELECT clave FROM empresas)
SELECT k.clave, coalesce(e.nombre, v.empresa, k.clave) empresa, e.prioridad, e.nota,
       coalesce(v.n,0) vacantes, coalesce(v.aprobadas,0) aprobadas, coalesce(v.a_confirmar,0) a_confirmar,
       v.mejor, c.co_n, c.co_score, c.co_estados
FROM k LEFT JOIN v USING(clave) LEFT JOIN c USING(clave) LEFT JOIN empresas e USING(clave);
"""


def clave(empresa: str | None) -> str:
    return (empresa or "").strip().lower()


def crear(con: sqlite3.Connection) -> None:
    con.executescript(ESQUEMA)
    con.commit()


def _celdas(linea: str) -> list[str]:
    return [c.strip() for c in linea.strip().strip("|").split("|")]


def leer_tracker(ruta: Path) -> list[dict]:
    """Filas de `| # | Date | Company | Role | Score | Status | PDF | Report | Notes |`."""
    if not ruta.exists():
        return []
    filas = []
    for ln in ruta.read_text(encoding="utf-8").splitlines():
        if not ln.lstrip().startswith("|"):
            continue
        c = _celdas(ln)
        if len(c) < 6 or not c[0].isdigit():
            continue
        c += [""] * (9 - len(c))
        m = re.search(r"\d+(?:\.\d+)?", c[4])
        filas.append({"num": int(c[0]), "fecha": c[1], "empresa": c[2], "rol": c[3],
                      "score": float(m.group()) if m else None, "estado": c[5].lower(),
                      "pdf": c[6], "reporte": c[7], "notas": c[8], "clave": clave(c[2])})
    return filas


def sincronizar_tracker(con: sqlite3.Connection, ruta: Path) -> int:
    filas = leer_tracker(ruta)
    con.execute("DELETE FROM co_aplicaciones")
    con.executemany("INSERT INTO co_aplicaciones VALUES (:num,:fecha,:empresa,:rol,:score,:estado,"
                    ":pdf,:reporte,:notas,:clave)", filas)
    con.commit()
    return len(filas)


def migrar_pipeline(con: sqlite3.Connection, ruta: Path, estados=("aprobada", "a_confirmar")) -> int:
    """Añade `- [ ] url | empresa | título` bajo ## Pending. Idempotente por URL."""
    texto = ruta.read_text(encoding="utf-8") if ruta.exists() else "# Pipeline\n\n## Pending\n\n## Processed\n"
    if "## Pending" not in texto:
        texto += "\n## Pending\n"
    presentes = set(re.findall(r"https?://\S+", texto))
    q = (f"SELECT url, empresa, titulo FROM vacantes WHERE estado IN ({','.join('?' * len(estados))}) "
         "AND duplicada_de IS NULL AND cerrada=0 AND coalesce(url,'')<>'' ORDER BY puntaje DESC, id")
    nuevas = []
    for url, emp, tit in con.execute(q, estados):
        if url in presentes:
            continue
        presentes.add(url)
        nuevas.append(f"- [ ] {url} | {emp or ''} | {tit or ''}")
    if nuevas:
        i = texto.index("## Pending") + len("## Pending")
        resto = texto[i:].lstrip("\n")
        texto = texto[:i] + "\n\n" + "\n".join(nuevas) + "\n\n" + resto
        ruta.write_text(texto, encoding="utf-8")
    return len(nuevas)


def fijar_empresa(con: sqlite3.Connection, nombre: str, prioridad: int | None, nota: str | None) -> None:
    k = clave(nombre)
    con.execute("INSERT INTO empresas VALUES (?,?,?,?) ON CONFLICT(clave) DO UPDATE SET "
                "prioridad=coalesce(excluded.prioridad, prioridad), nota=coalesce(excluded.nota, nota)",
                (k, nombre.strip(), prioridad, nota))
    con.commit()


def mapa(con: sqlite3.Connection) -> list[dict]:
    cur = con.execute("SELECT * FROM mapa ORDER BY prioridad IS NULL, prioridad, "
                      "co_score DESC, mejor DESC, empresa")
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur]
