"""CLI: coworker buscar | listar | agregar | marcar | reporte | fuentes | repuntuar | exportar | evaluar-guardar | encolar | ok | cola | enviada.

Salidas ≤ 50 líneas salvo `--todas`.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

from .config import RAIZ, cargar_fuentes, cargar_perfil
from .db import Registro
from .evaluacion import exportar, validar
from .modelos import MARCAS, Vacante
from .puntuar import procesar
from .ranking import ranking, salario_texto
from .reporte import generar
from .seguimiento import _paquete, canal_de, enlace_postulacion, exportar_excel

LIMITE = 50


def _imprimir(lineas: list[str], todas: bool) -> None:
    for ln in (lineas if todas else lineas[:LIMITE]):
        print(ln)
    if not todas and len(lineas) > LIMITE:
        print(f"... {len(lineas) - LIMITE} líneas omitidas (use --todas)")


def _fila(f: dict) -> str:
    m = f"[{f['marca']}] " if f.get("marca") else ""
    ev = "★ " if f.get("evaluada") else ""
    return (f"{f['puntaje'] or 0:>3} {f['estado']:<11} {ev}{m}{(f['titulo'] or '')[:45]} — "
            f"{(f['empresa'] or '')[:20]} · {salario_texto(f)} · {f['id']}")


def cmd_buscar(a, reg: Registro) -> int:
    from .fuentes import ejecutar
    perfil, cfg = cargar_perfil(), cargar_fuentes()
    res = ejecutar(cfg, a.solo.split(",") if a.solo else None)
    cid = None if a.dry_run else reg.iniciar_corrida([r.fuente for r in res])
    lineas = [f"Perfil: {perfil['_origen']}" + (" (dry-run: no se guarda)" if a.dry_run else "")]
    for r in res:
        c = {"nueva": 0, "aprobada": 0, "a_confirmar": 0, "descartada": 0, "duplicada": 0}
        for v in r.vacantes:
            rf, p = procesar(v, perfil)
            if a.dry_run:
                c[rf.estado] += 1
                continue
            resultado = reg.guardar(v, rf, p, cid)
            if resultado == "duplicada":
                c["duplicada"] += 1
                continue
            if resultado == "nueva":
                c["nueva"] += 1
            c[rf.estado] += 1
        if cid:
            reg.registrar_fuente(cid, r.fuente, r.estado, c, r.detalle)
        lineas.append(f"{r.fuente:<15} {r.estado:<13} vistas {len(r.vacantes):>3} · nuevas {c['nueva']} · "
                      f"aprob {c['aprobada']} · a_conf {c['a_confirmar']} · desc {c['descartada']}"
                      + (f" · {r.detalle}" if r.detalle else ""))
    if cid:
        reg.cerrar_corrida(cid)
        generar(reg)
        lineas.append("Reporte: salidas/reporte.md")
    _imprimir(lineas, a.todas)
    return 0


def cmd_listar(a, reg: Registro) -> int:
    estados = tuple(a.estado.split(",")) if a.estado else ("aprobada", "a_confirmar")
    df = ranking(reg, estados, incluir_archivadas=a.archivadas)
    _imprimir([_fila(f) for f in df.iter_rows(named=True)] or ["(sin resultados)"], a.todas)
    return 0


def cmd_agregar(a, reg: Registro) -> int:
    texto = open(a.archivo, encoding="utf-8").read() if a.archivo else sys.stdin.read()
    idx = hashlib.sha1(a.url.encode()).hexdigest()[:12]
    v = Vacante(fuente=a.portal, id_externo=idx, titulo=a.titulo, empresa=a.empresa, url=a.url,
                descripcion=texto.strip(), salario_texto=a.salario or "")
    rf, p = procesar(v, cargar_perfil())
    r = reg.guardar(v, rf, p)
    print(f"{r}: {v.id} → {rf.estado} {rf.motivo} · puntaje {p.total}")
    return 0


def cmd_marcar(a, reg: Registro) -> int:
    try:
        reg.marcar(a.id, a.marca, a.nota or "")
    except KeyError:
        print(f"No existe la vacante {a.id}", file=sys.stderr)
        return 1
    print(f"{a.id} → {a.marca}")
    return 0


def cmd_reporte(a, reg: Registro) -> int:
    print(generar(reg, top=a.top))
    return 0


def cmd_fuentes(a, reg: Registro) -> int:
    _imprimir([f"{f['fuente']:<15} {f['estado']:<13} {f['error'] or ''}" for f in reg.estado_fuentes()]
              or ["(sin corridas)"], a.todas)
    return 0


def cmd_repuntuar(a, reg: Registro) -> int:
    print(f"{reg.repuntuar(cargar_perfil())} vacantes cambiaron")
    return 0


def cmd_exportar(a, reg: Registro) -> int:
    datos = exportar(reg, a.top, a.ids.split(",") if a.ids else None, a.incluir_confirmar, a.reevaluar,
                     cargar_perfil())
    texto = json.dumps(datos, ensure_ascii=False, indent=2)
    if a.json:
        print(texto)
        return 0
    destino = Path(a.salida) if a.salida else RAIZ / "salidas" / "evaluar" / "insumo.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(texto, encoding="utf-8")
    lineas = [f"{v['puntaje'] or 0:>3} {v['estado']:<11} {(v['titulo'] or '')[:45]} — {(v['empresa'] or '')[:20]}"
              f" · {v['id']}" + (" · SIN JD" if v["sin_descripcion"] else "") for v in datos["vacantes"]]
    lineas.append(f"{len(datos['vacantes'])} vacantes → {destino}")
    _imprimir(lineas, a.todas)
    return 0


def cmd_evaluar_guardar(a, reg: Registro) -> int:
    d = reg.obtener(a.id)
    if not d:
        print(f"No existe la vacante {a.id}", file=sys.stderr)
        return 1
    try:
        datos = json.loads(Path(a.archivo).read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"No se pudo leer {a.archivo}: {e}", file=sys.stderr)
        return 1
    errores = validar(datos, d)
    if errores:
        _imprimir([f"Evaluación inválida ({len(errores)} errores):"] + [f"- {e}" for e in errores], a.todas)
        return 2
    if a.validar:
        print(f"Válida: {a.id} → {datos['veredicto']} (no guardada)")
        return 0
    reg.guardar_evaluacion(a.id, {**datos, "_esquema": 1})
    generar(reg)
    print(f"Guardada: {a.id} → {datos['veredicto']} ({datos['confianza']}) · reporte actualizado")
    return 0


def cmd_excel(a, reg: Registro) -> int:
    ruta, n = exportar_excel(reg, Path(a.salida) if a.salida else None, a.incluir_confirmar)
    print(f"{n} postulaciones → {ruta}")
    return 0


def cmd_encolar(a, reg: Registro) -> int:
    base = RAIZ / "salidas" / "postulacion"
    ids = [i for i in (a.ids or "").split(",") if i] or [f["id"] for f in reg.todas(("aprobada",))
                                                           if f.get("marca") not in ("archivada", "postulada")]
    nuevas, sin = 0, []
    for vid in ids:
        f = reg.obtener(vid)
        if not f:
            print(f"No existe {vid}", file=sys.stderr)
            return 1
        _, msg, cv, _b = _paquete(base, vid)
        if not (msg and cv):
            sin.append(vid)
            continue
        url = enlace_postulacion(f)
        nuevas += reg.encolar(vid, canal_de(url), url, str(cv), str(msg))
    print(f"{nuevas} nuevas en la cola · {len(ids) - len(sin)} con paquete")
    for vid in sin:
        print(f"  sin paquete (CV y mensaje): {vid}")
    return 0


def cmd_ok(a, reg: Registro) -> int:
    rc = 0
    for vid in [i for i in a.ids.split(",") if i]:
        try:
            reg.aprobar_envio(vid)
            print(f"{vid} → ok")
        except (KeyError, ValueError) as e:
            print(f"{vid}: {e}", file=sys.stderr)
            rc = 1
    return rc


def cmd_cola(a, reg: Registro) -> int:
    filas = reg.cola(tuple(a.estado.split(",")) if a.estado else None)
    if a.json:
        print(json.dumps([{"id": c["vacante_id"], "canal": c["canal"], "enlace": c["enlace"],
                           "cv": c["cv"], "mensaje": c["mensaje"]} for c in filas], ensure_ascii=False))
        return 0
    _imprimir([f"{c['estado']:<12} {c['canal']:<8} {c['vacante_id']}" for c in filas] or ["(cola vacía)"], a.todas)
    return 0


def cmd_enviada(a, reg: Registro) -> int:
    try:
        reg.registrar_envio(a.id, not a.fallo, a.nota or "")
    except (KeyError, ValueError) as e:
        print(f"{a.id}: {e}", file=sys.stderr)
        return 1
    print(f"{a.id} → {'fallida' if a.fallo else 'enviada · postulada'}")
    return 0


def cmd_sync(a, reg: Registro) -> int:
    from . import sync
    co = Path(a.career_ops) if a.career_ops else RAIZ / "career-ops"
    sync.crear(reg.con)
    n = sync.sincronizar_tracker(reg.con, co / "data" / "applications.md")
    estados = ("aprobada", "a_confirmar") if a.incluir_confirmar else ("aprobada",)
    m = 0 if a.solo_tracker else sync.migrar_pipeline(reg.con, co / "data" / "pipeline.md", estados)
    print(f"tracker career-ops: {n} filas · pipeline.md: +{m} URLs pendientes")
    return 0


def cmd_mapa(a, reg: Registro) -> int:
    from . import sync
    sync.crear(reg.con)
    if a.empresa:
        sync.fijar_empresa(reg.con, a.empresa, a.prioridad, a.nota)
    filas = sync.mapa(reg.con)
    if not a.vacias:
        filas = [f for f in filas if f["aprobadas"] or f["a_confirmar"] or f["co_n"] or f["prioridad"]]
    lineas = [f"{f['prioridad'] or '-':>2} {f['empresa'][:28]:<28} vac {f['vacantes']:>2} "
              f"(ap {f['aprobadas']}, ?{f['a_confirmar']}) mejor {f['mejor'] or 0:>3} · "
              f"co {f['co_score'] or '-'} {f['co_estados'] or ''} {('· ' + f['nota']) if f['nota'] else ''}"
              for f in filas]
    _imprimir(lineas or ["(mapa vacío)"], a.todas)
    return 0


def cmd_economico(a, reg: Registro) -> int:
    from . import economico as eco
    filas = reg.todas(("aprobada", "a_confirmar"))
    pf = cargar_perfil()
    pasan, mot = eco.prefiltrar(filas, (pf.get("palabras_ia_fuertes") or []) + pf["palabras_relevancia_ia"] or None)
    idx = eco.cargar_cv(RAIZ / "config" / "cv_maestro.md")
    for f in pasan:
        f["ats_pct"] = eco.ats(f.get("descripcion") or "", idx)["pct"]
    pasan.sort(key=lambda f: (-f["ats_pct"], -(f.get("puntaje") or 0)))
    lote = pasan[:a.lote]
    print(f"prefiltro: {len(filas)} → {len(pasan)} (fuera: {mot}) · lote triage: {len(lote)}")
    if a.triage:
        res, uso = eco.triage(lote)
        for f in lote:
            f["triage"] = float(res.get(f["id"], {}).get("score") or 0)
        print(f"triage Haiku: {len(res)} puntuadas · uso: {uso}")
        top = eco.top_sonnet(lote, a.umbral, a.top)
        print(f"top para Sonnet (≥{a.umbral}): {','.join(f['id'] for f in top) or '(ninguna)'}")
    lineas = [f"ats {f['ats_pct']:>3}% tri {f.get('triage', '-')} {(f['titulo'] or '')[:40]} — "
              f"{(f['empresa'] or '')[:18]} · {f['id']}" for f in lote]
    _imprimir(lineas, a.todas)
    return 0


def cmd_diario(a, reg: Registro) -> int:
    """Rutina determinista (apta para tarea programada): buscar → sync → economico sin triage. 0 tokens."""
    pasos = [
        ("buscar", cmd_buscar, argparse.Namespace(solo=None, dry_run=False, todas=False)),
        ("sync", cmd_sync, argparse.Namespace(career_ops=None, incluir_confirmar=False, solo_tracker=False)),
        ("economico", cmd_economico, argparse.Namespace(triage=False, lote=20, umbral=4.0, top=5, todas=False)),
    ]
    rc = 0
    if not (RAIZ / "career-ops").exists():     # integración opcional: sin career-ops se omite en silencio
        pasos = [p for p in pasos if p[0] != "sync"]
    for nombre, fn, ns in pasos:
        print(f"== {nombre} ==")
        try:
            r = fn(ns, reg)
        except Exception as e:  # un paso caído no tumba los demás (la regla 6 se aplica al agente, no al cron)
            print(f"{nombre} falló: {e}", file=sys.stderr)
            r = 1
        rc = rc or r
    en_cola = len(reg.cola(("pendiente_ok", "ok")))
    print(f"cola de envío: {en_cola} por revisar (coworker ok <id> → /postular)")
    return rc


def cmd_iniciar(a, reg: Registro) -> int:
    from .iniciar import iniciar
    return iniciar(a)


def cmd_hoy(a, reg: Registro) -> int:
    """Un solo comando: rutina diaria + reporte. Si falta el perfil, guía a `coworker iniciar`."""
    if not (RAIZ / "config" / "perfil.yaml").exists():
        print("Aún no tienes perfil. Corre primero: coworker iniciar")
        return 1
    rc = cmd_diario(a, reg)
    cmd_reporte(argparse.Namespace(top=10), reg)
    return rc


def construir() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="coworker", description="Coworker de selección de personal: búsqueda de empleo asistida")
    p.add_argument("--db", help="ruta de la base SQLite (por defecto data/coworker.db)")
    sub = p.add_subparsers(dest="cmd", required=True)

    def nuevo(nombre, fn, ayuda):
        s = sub.add_parser(nombre, help=ayuda)
        s.add_argument("--todas", action="store_true", help="sin límite de 50 líneas")
        s.set_defaults(fn=fn)
        return s

    s = nuevo("buscar", cmd_buscar, "consulta las fuentes habilitadas, filtra y guarda")
    s.add_argument("--solo", help="fuentes separadas por coma")
    s.add_argument("--dry-run", action="store_true", help="no guarda nada")
    s = nuevo("listar", cmd_listar, "ranking de vacantes")
    s.add_argument("--estado", help="aprobada,a_confirmar,descartada,nueva")
    s.add_argument("--archivadas", action="store_true")
    s = nuevo("agregar", cmd_agregar, "añade una vacante manual (Computrabajo, Bumeran, Indeed)")
    s.add_argument("--portal", default="manual")
    s.add_argument("--titulo", required=True)
    s.add_argument("--empresa", required=True)
    s.add_argument("--url", required=True)
    s.add_argument("--salario")
    s.add_argument("--archivo", help="archivo con el JD; si falta, se lee de stdin")
    s = nuevo("marcar", cmd_marcar, "marca una vacante")
    s.add_argument("id")
    s.add_argument("marca", choices=MARCAS)
    s.add_argument("--nota")
    s = nuevo("reporte", cmd_reporte, "genera salidas/reporte.md")
    s.add_argument("--top", type=int, default=20)
    nuevo("fuentes", cmd_fuentes, "estado de las fuentes en la última corrida")
    nuevo("repuntuar", cmd_repuntuar, "recalcula filtros y puntaje con el perfil actual")
    s = nuevo("exportar", cmd_exportar, "insumo JSON de /evaluar (top N sin evaluar)")
    s.add_argument("--top", type=int, default=10)
    s.add_argument("--ids", help="ids separados por coma (ignora --top)")
    s.add_argument("--incluir-confirmar", action="store_true", help="incluye las a_confirmar")
    s.add_argument("--reevaluar", action="store_true", help="incluye las ya evaluadas")
    s.add_argument("--json", action="store_true", help="imprime el JSON en vez de escribir el archivo")
    s.add_argument("--salida", help="archivo destino (por defecto salidas/evaluar/insumo.json)")
    s = nuevo("excel", cmd_excel, "Excel de seguimiento de postulaciones (envío manual)")
    s.add_argument("--incluir-confirmar", action="store_true")
    s.add_argument("--salida")
    s = nuevo("evaluar-guardar",cmd_evaluar_guardar, "valida y guarda la evaluación de /evaluar")
    s.add_argument("id")
    s.add_argument("archivo")
    s.add_argument("--validar", action="store_true", help="solo valida, no guarda")
    s = nuevo("encolar", cmd_encolar, "pasa a la cola de envío las aprobadas con paquete (CV y mensaje)")
    s.add_argument("--ids", help="ids separados por coma (por defecto, todas las aprobadas)")
    s = nuevo("ok", cmd_ok, "primer check del usuario: aprueba el envío asistido")
    s.add_argument("ids", help="ids separados por coma")
    s = nuevo("cola", cmd_cola, "cola de envío (--json: lo mínimo que lee Claude)")
    s.add_argument("--estado", help="pendiente_ok,ok,enviada,fallida")
    s.add_argument("--json", action="store_true")
    s = nuevo("enviada", cmd_enviada, "cierra un envío asistido (marca postulada)")
    s.add_argument("id")
    s.add_argument("--fallo", action="store_true")
    s.add_argument("--nota")
    s = nuevo("sync", cmd_sync, "espeja el tracker de career-ops y migra vacantes a su pipeline.md")
    s.add_argument("--career-ops", help="carpeta de career-ops (por defecto ./career-ops)")
    s.add_argument("--incluir-confirmar", action="store_true", help="también las a_confirmar")
    s.add_argument("--solo-tracker", action="store_true", help="no toca pipeline.md")
    s = nuevo("mapa", cmd_mapa, "tablero por empresa (coworker + career-ops + tu prioridad)")
    s.add_argument("--empresa", help="empresa a mapear")
    s.add_argument("--prioridad", type=int, help="1 = más alta")
    s.add_argument("--nota")
    s.add_argument("--vacias", action="store_true", help="incluye empresas solo con descartadas")
    s = nuevo("economico", cmd_economico, "prefiltro Python + %%ATS; --triage llama a Haiku (1 lote)")
    s.add_argument("--triage", action="store_true", help="gasta tokens: claude -p --model haiku")
    s.add_argument("--lote", type=int, default=20)
    s.add_argument("--umbral", type=float, default=4.0)
    s.add_argument("--top", type=int, default=5)
    s = nuevo("iniciar", cmd_iniciar, "asistente: te pregunta tu perfil y crea config/perfil.yaml")
    s.add_argument("--rol", help="rol objetivo (p. ej. 'analista de datos'); omite la pregunta")
    s.add_argument("--terminos", help="términos del rol separados por coma")
    s.add_argument("--anios", type=int, help="años de experiencia")
    s.add_argument("--piso", type=int, help="salario mínimo mensual en PEN")
    s.add_argument("--no-interactivo", action="store_true", help="usa solo las opciones dadas")
    s.add_argument("--forzar", action="store_true", help="sobrescribe un perfil.yaml existente")
    nuevo("hoy", cmd_hoy, "rutina completa: buscar, sincronizar, prefiltrar y generar el reporte")
    nuevo("diario", cmd_diario, "buscar + sync + economico sin triage (0 tokens; para tarea programada)")
    return p


def main(argv: list[str] | None = None) -> int:
    a = construir().parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    reg = Registro(a.db)
    try:
        return a.fn(a, reg)
    finally:
        reg.cerrar()


if __name__ == "__main__":
    sys.exit(main())
