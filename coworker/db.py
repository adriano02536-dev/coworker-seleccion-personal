"""SQLite data/coworker.db: vacantes, corridas, estado por fuente, evaluaciones e historial.

`estado` lo fija el sistema (filtros) y se recalcula al re-puntuar; `marca` es del usuario
(interesa | postulada | archivada) y nunca se pisa automáticamente.
"""
import json
import sqlite3
from datetime import datetime
from pathlib import Path

from .config import ruta_db
from .dedupe import huella, misma_vacante
from .modelos import MARCAS, Puntaje, ResultadoFiltro, Vacante

_CAMPOS_VACANTE = ("fuente", "id_externo", "titulo", "empresa", "url", "descripcion", "ubicacion",
                   "salario_texto", "modalidad_texto", "publicada")


def _ahora() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Registro:
    def __init__(self, db: Path | str | None = None):
        db = str(db) if db else str(ruta_db())
        if db != ":memory:":
            Path(db).parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(db)
        self.con.row_factory = sqlite3.Row
        self._crear()

    def _crear(self):
        self.con.executescript("""
        CREATE TABLE IF NOT EXISTS vacantes (
            id TEXT PRIMARY KEY, fuente TEXT NOT NULL, id_externo TEXT NOT NULL,
            titulo TEXT, empresa TEXT, url TEXT, descripcion TEXT, ubicacion TEXT,
            salario_texto TEXT, modalidad_texto TEXT, publicada TEXT, etiquetas TEXT DEFAULT '[]',
            huella TEXT, duplicada_de TEXT,
            estado TEXT NOT NULL DEFAULT 'nueva', motivo TEXT DEFAULT '',
            salario_original TEXT, salario_moneda TEXT, salario_periodo TEXT,
            salario_pen_min REAL, salario_pen_max REAL,
            modalidad TEXT, dias_presencial INTEGER,
            puntaje INTEGER, desglose TEXT, evidencia TEXT, senales TEXT,
            marca TEXT, cerrada INTEGER DEFAULT 0,
            fecha_descubierta TEXT, fecha_actualizada TEXT, corrida_id INTEGER);
        CREATE INDEX IF NOT EXISTS ix_vac_estado ON vacantes(estado);
        CREATE TABLE IF NOT EXISTS corridas (
            id INTEGER PRIMARY KEY AUTOINCREMENT, inicio TEXT, fin TEXT, fuentes TEXT, dry_run INTEGER);
        CREATE TABLE IF NOT EXISTS corrida_fuentes (
            corrida_id INTEGER, fuente TEXT, estado TEXT, nuevas INTEGER, aprobadas INTEGER,
            a_confirmar INTEGER, descartadas INTEGER, duplicadas INTEGER, error TEXT);
        CREATE TABLE IF NOT EXISTS evaluaciones (vacante_id TEXT, fecha TEXT, datos TEXT);
        CREATE TABLE IF NOT EXISTS historial (vacante_id TEXT, campo TEXT, valor TEXT, fecha TEXT, nota TEXT);
        CREATE INDEX IF NOT EXISTS ix_hist_vac ON historial(vacante_id);
        CREATE TABLE IF NOT EXISTS cola (
            vacante_id TEXT PRIMARY KEY, canal TEXT, enlace TEXT, cv TEXT, mensaje TEXT,
            estado TEXT DEFAULT 'pendiente_ok', ok_fecha TEXT, envio_fecha TEXT, nota TEXT);
        """)
        self._migrar()
        self.con.commit()

    def _migrar(self):
        """Migración tolerante: agrega columnas nuevas sobre una DB existente."""
        cols = {r["name"] for r in self.con.execute("PRAGMA table_info(vacantes)")}
        for col, tipo in (("etiquetas", "TEXT DEFAULT '[]'"),):
            if col not in cols:
                self.con.execute(f"ALTER TABLE vacantes ADD COLUMN {col} {tipo}")

    def _hist(self, vid: str, campo: str, valor: str, nota: str = ""):
        self.con.execute("INSERT INTO historial VALUES (?,?,?,?,?)", (vid, campo, valor, _ahora(), nota))

    # ------------------------------------------------------------ vacantes

    def existe(self, vid: str) -> bool:
        return self.con.execute("SELECT 1 FROM vacantes WHERE id=?", (vid,)).fetchone() is not None

    def buscar_duplicado(self, h: str, vid: str) -> str | None:
        """Id canónico (no duplicado) con la misma huella, distinto de vid."""
        filas = self.con.execute(
            "SELECT id, huella FROM vacantes WHERE id<>? AND duplicada_de IS NULL ORDER BY fecha_descubierta, id",
            (vid,))
        for r in filas:
            if r["huella"] and misma_vacante(h, r["huella"]):
                return r["id"]
        return None

    def guardar(self, v: Vacante, rf: ResultadoFiltro, p: Puntaje, corrida_id: int | None = None) -> str:
        """Upsert. Devuelve 'nueva' | 'actualizada' | 'duplicada'. Conserva marca y fecha de descubrimiento."""
        vid, h, ahora = v.id, huella(v.empresa, v.titulo), _ahora()
        resultado = self._columnas_resultado(rf, p)
        previo = self.con.execute("SELECT estado, duplicada_de FROM vacantes WHERE id=?", (vid,)).fetchone()
        if previo:
            sets = {**{c: getattr(v, c) for c in _CAMPOS_VACANTE}, "etiquetas": json.dumps(v.etiquetas),
                    "huella": h, **resultado, "fecha_actualizada": ahora, "corrida_id": corrida_id}
            self.con.execute(f"UPDATE vacantes SET {', '.join(f'{c}=?' for c in sets)} WHERE id=?",
                             (*sets.values(), vid))
            if previo["estado"] != rf.estado:
                self._hist(vid, "estado", rf.estado, rf.motivo)
            self.con.commit()
            return "duplicada" if previo["duplicada_de"] else "actualizada"
        dup = self.buscar_duplicado(h, vid)
        fila = {"id": vid, **{c: getattr(v, c) for c in _CAMPOS_VACANTE}, "etiquetas": json.dumps(v.etiquetas),
                "huella": h, "duplicada_de": dup, **resultado, "fecha_descubierta": ahora,
                "fecha_actualizada": ahora, "corrida_id": corrida_id}
        self.con.execute(f"INSERT INTO vacantes ({', '.join(fila)}) VALUES ({', '.join('?' * len(fila))})",
                         tuple(fila.values()))
        self._hist(vid, "estado", rf.estado, rf.motivo or ("duplicada de " + dup if dup else ""))
        self.con.commit()
        return "duplicada" if dup else "nueva"

    @staticmethod
    def _columnas_resultado(rf: ResultadoFiltro, p: Puntaje) -> dict:
        s, m = rf.salario, rf.modalidad
        return {
            "estado": rf.estado, "motivo": rf.motivo,
            "salario_original": s.original if s else None, "salario_moneda": s.moneda if s else None,
            "salario_periodo": s.periodo if s else None,
            "salario_pen_min": s.pen_mes_min if s else None, "salario_pen_max": s.pen_mes_max if s else None,
            "modalidad": m.tipo, "dias_presencial": m.dias,
            "puntaje": p.total, "desglose": json.dumps(p.desglose, ensure_ascii=False),
            "evidencia": json.dumps({**rf.evidencia, **{f"puntaje.{k}": v for k, v in p.evidencia.items()}},
                                    ensure_ascii=False),
            "senales": json.dumps(p.senales, ensure_ascii=False),
        }

    def obtener(self, vid: str) -> dict | None:
        r = self.con.execute("SELECT * FROM vacantes WHERE id=?", (vid,)).fetchone()
        return self._dict(r) if r else None

    @staticmethod
    def _dict(r: sqlite3.Row) -> dict:
        d = dict(r)
        for k in ("desglose", "evidencia", "senales", "etiquetas"):
            if d.get(k):
                d[k] = json.loads(d[k])
        return d

    def todas(self, estados: tuple[str, ...] | None = None, incluir_duplicadas: bool = False,
              incluir_cerradas: bool = False) -> list[dict]:
        sql, args = "SELECT * FROM vacantes WHERE 1=1", []
        if estados:
            sql += f" AND estado IN ({', '.join('?' * len(estados))})"
            args += list(estados)
        if not incluir_duplicadas:
            sql += " AND duplicada_de IS NULL"
        if not incluir_cerradas:
            sql += " AND cerrada=0"
        return [self._dict(r) for r in self.con.execute(sql + " ORDER BY puntaje DESC, id", args)]

    @staticmethod
    def a_vacante(d: dict) -> Vacante:
        return Vacante(**{c: d.get(c) or "" for c in _CAMPOS_VACANTE}, etiquetas=d.get("etiquetas") or [])

    def marcar(self, vid: str, marca: str, nota: str = "") -> None:
        if marca not in MARCAS:
            raise ValueError(f"marca inválida: {marca} (use {', '.join(MARCAS)})")
        if not self.existe(vid):
            raise KeyError(vid)
        self.con.execute("UPDATE vacantes SET marca=?, fecha_actualizada=? WHERE id=?", (marca, _ahora(), vid))
        self._hist(vid, "marca", marca, nota)
        self.con.commit()

    # ------------------------------------------------------------ cola de envío asistido

    def encolar(self, vid: str, canal: str, enlace: str, cv: str, mensaje: str) -> bool:
        """Agrega a la cola (pendiente_ok). Si ya estaba, solo actualiza datos sin tocar el estado."""
        if not self.existe(vid):
            raise KeyError(vid)
        previo = self.con.execute("SELECT estado FROM cola WHERE vacante_id=?", (vid,)).fetchone()
        if previo:
            self.con.execute("UPDATE cola SET canal=?, enlace=?, cv=?, mensaje=? WHERE vacante_id=?",
                             (canal, enlace, cv, mensaje, vid))
        else:
            self.con.execute("INSERT INTO cola (vacante_id, canal, enlace, cv, mensaje) VALUES (?,?,?,?,?)",
                             (vid, canal, enlace, cv, mensaje))
            self._hist(vid, "cola", "pendiente_ok")
        self.con.commit()
        return previo is None

    def cola(self, estados: tuple[str, ...] | None = None) -> list[dict]:
        sql, args = "SELECT * FROM cola", []
        if estados:
            sql += f" WHERE estado IN ({', '.join('?' * len(estados))})"
            args = list(estados)
        return [dict(r) for r in self.con.execute(sql + " ORDER BY vacante_id", args)]

    def aprobar_envio(self, vid: str) -> None:
        """Primer check del usuario. Solo desde pendiente_ok."""
        r = self.con.execute("SELECT estado FROM cola WHERE vacante_id=?", (vid,)).fetchone()
        if not r:
            raise KeyError(vid)
        if r["estado"] != "pendiente_ok":
            raise ValueError(f"{vid} está en estado {r['estado']}; solo se aprueba desde pendiente_ok")
        self.con.execute("UPDATE cola SET estado='ok', ok_fecha=? WHERE vacante_id=?", (_ahora(), vid))
        self._hist(vid, "cola", "ok")
        self.con.commit()

    def registrar_envio(self, vid: str, exito: bool, nota: str = "") -> None:
        """Cierra el envío. Exige el `ok` previo; si salió bien marca la vacante `postulada`."""
        r = self.con.execute("SELECT estado FROM cola WHERE vacante_id=?", (vid,)).fetchone()
        if not r:
            raise KeyError(vid)
        if r["estado"] != "ok":
            raise ValueError(f"{vid} no tiene el ok del usuario (estado {r['estado']})")
        estado = "enviada" if exito else "fallida"
        self.con.execute("UPDATE cola SET estado=?, envio_fecha=?, nota=? WHERE vacante_id=?",
                         (estado, _ahora(), nota, vid))
        self._hist(vid, "cola", estado, nota)
        self.con.commit()
        if exito:
            self.marcar(vid, "postulada", nota or "envío asistido")

    def marcar_cerrada(self, vid: str) -> None:
        self.con.execute("UPDATE vacantes SET cerrada=1, fecha_actualizada=? WHERE id=?", (_ahora(), vid))
        self._hist(vid, "cerrada", "1")
        self.con.commit()

    def repuntuar(self, perfil: dict) -> int:
        """Recalcula filtros y puntaje de todo lo guardado. No toca marca, cerrada ni duplicada_de."""
        from .puntuar import procesar
        cambios = 0
        for d in self.todas(incluir_duplicadas=True, incluir_cerradas=True):
            rf, p = procesar(self.a_vacante(d), perfil)
            cols = self._columnas_resultado(rf, p)
            if d["estado"] != rf.estado or d["puntaje"] != p.total:
                cambios += 1
            if d["estado"] != rf.estado:
                self._hist(d["id"], "estado", rf.estado, "repuntuar")
            self.con.execute(f"UPDATE vacantes SET {', '.join(f'{c}=?' for c in cols)} WHERE id=?",
                             (*cols.values(), d["id"]))
        self.con.commit()
        return cambios

    # ------------------------------------------------------------ corridas y fuentes

    def iniciar_corrida(self, fuentes: list[str], dry_run: bool = False) -> int:
        cur = self.con.execute("INSERT INTO corridas (inicio, fuentes, dry_run) VALUES (?,?,?)",
                               (_ahora(), json.dumps(fuentes), int(dry_run)))
        self.con.commit()
        return cur.lastrowid

    def cerrar_corrida(self, corrida_id: int) -> None:
        self.con.execute("UPDATE corridas SET fin=? WHERE id=?", (_ahora(), corrida_id))
        self.con.commit()

    def registrar_fuente(self, corrida_id: int, fuente: str, estado: str, conteos: dict | None = None,
                         error: str = "") -> None:
        c = conteos or {}
        self.con.execute("INSERT INTO corrida_fuentes VALUES (?,?,?,?,?,?,?,?,?)",
                         (corrida_id, fuente, estado, c.get("nueva", 0), c.get("aprobada", 0),
                          c.get("a_confirmar", 0), c.get("descartada", 0), c.get("duplicada", 0), error))
        self.con.commit()

    def estado_fuentes(self) -> list[dict]:
        """Estado de cada fuente en la última corrida."""
        r = self.con.execute("SELECT MAX(id) FROM corridas").fetchone()
        if not r or r[0] is None:
            return []
        return [dict(x) for x in self.con.execute(
            "SELECT * FROM corrida_fuentes WHERE corrida_id=? ORDER BY fuente", (r[0],))]

    # ------------------------------------------------------------ evaluaciones

    def guardar_evaluacion(self, vid: str, datos: dict) -> None:
        if not self.existe(vid):
            raise KeyError(vid)
        self.con.execute("INSERT INTO evaluaciones VALUES (?,?,?)",
                         (vid, _ahora(), json.dumps(datos, ensure_ascii=False)))
        self._hist(vid, "evaluada", "1")
        self.con.commit()

    def evaluacion(self, vid: str) -> dict | None:
        r = self.con.execute("SELECT datos FROM evaluaciones WHERE vacante_id=? ORDER BY fecha DESC, rowid DESC",
                             (vid,)).fetchone()
        return json.loads(r["datos"]) if r else None

    def embudo(self) -> dict:
        filas = self.con.execute(
            "SELECT estado, COUNT(*) n FROM vacantes WHERE duplicada_de IS NULL GROUP BY estado")
        return {r["estado"]: r["n"] for r in filas}

    def cerrar(self):
        self.con.close()
