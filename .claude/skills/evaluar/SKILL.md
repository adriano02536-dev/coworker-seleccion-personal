---
name: evaluar
description: Análisis fino del top N de vacantes del Coworker con la lente definida en tu perfil (campo `lente` de config/perfil.yaml): encaje con el rol, tesis de valor, riesgos de autonomía/modalidad y ángulo de pitch. Produce un JSON validado por vacante y lo guarda con `coworker evaluar-guardar`. Úsala con /evaluar [N | id1,id2] o cuando el usuario diga "evalúa el top" o "analiza estas vacantes".
---

# /evaluar — Análisis fino del top N con tu lente

Complementa las reglas deterministas (filtros + puntaje) con criterio de negocio. **No navega, no envía nada, no postula.** Solo lee el insumo local y escribe evaluaciones. La decisión es del usuario.

Comandos siempre con el intérprete del proyecto, desde la raíz del proyecto: `python -m coworker <cmd>`.

## Pasos

1. **Insumo.** Argumento: número N (por defecto 3) o ids separados por coma.
   - N → `python -m coworker exportar --top N` (añade `--incluir-confirmar` si el usuario lo pide).
   - ids → `python -m coworker exportar --ids <ids>`.
   - Lee `config/perfil.yaml` (campos `rol_objetivo` y `lente`: son tu criterio de evaluación) y `salidas/evaluar/insumo.json` con Read. Si trae 0 vacantes, dilo y sugiere `buscar` o `--reevaluar`. No repitas el JSON en el chat.
2. **Por cada vacante** (una a la vez): lee el JD completo (`descripcion`) y el contexto de reglas (`puntaje`, `desglose`, `senales`, `motivo`, `salario`, `modalidad`). Razona con la lente de abajo y escribe `salidas/evaluar/<id con ":" cambiado por "_">.json` con Write, siguiendo el esquema.
3. **Validar y guardar:** `python -m coworker evaluar-guardar <id> <archivo>`.
   - Si responde "Evaluación inválida", corrige **solo** los campos señalados (casi siempre una cita que no es literal: cópiala exacta del JD o quítala) y reintenta **una vez**. Si vuelve a fallar, detente y reporta .
4. **Cierre en el chat (≤ 15 líneas):** una línea por vacante `veredicto · título — empresa · id · razón en ≤ 12 palabras`, luego "Reporte: salidas/reporte.md". Sin pegar los JSON.

## Lente de evaluación

Toda la evaluación se hace **desde el rol y la lente del perfil** (`rol_objetivo`, `lente`). No supongas una profesión: léela del perfil.

**Encaje con el rol (nivel 0–5).** ¿Qué piden realmente y cuánto coincide con el rol objetivo y los términos del perfil? 5 = el núcleo del puesto es el rol buscado; 3 = es parte importante; 1 = coincide solo de nombre. `brechas` = lo que piden y el usuario tendría que demostrar o aprender.

**Tesis de valor** (qué aportaría el usuario desde su lente). Una hipótesis concreta, no genérica:
- `proceso`: qué proceso del empleador o del cliente mejoraría.
- `cuello_de_botella`: dónde se atasca hoy probablemente.
- `palanca_costo_roi`: cómo lo medirías (horas liberadas, tiempo de ciclo, costo por transacción, tasa de error).
- `expansion_valor`: qué se abre después.
- `kpis`: 2–4 indicadores para los primeros 90 días.
- Si el aviso no da base, marca la hipótesis como tal ("Hipótesis: …") o escribe `"sin dato en el JD"`. Nunca la presentes como hecho de la empresa.

**Riesgos que las reglas no ven.** Autonomía (reportes por hora, exceso de reuniones, guardias sin pago), modalidad (remoto restringido a un país, zona horaria, viajes), salario (rango que toca el piso, equity en lugar de sueldo), alcance (varios roles en uno), estabilidad. Solo lo que el aviso sugiere; sin especular sobre la empresa.

**Veredicto.**
- `postular`: encaje ≥ 4, sin riesgos duros abiertos, tesis creíble.
- `explorar`: encaje 3+ con dudas resolubles → `preguntas` dice qué confirmar.
- `descartar`: encaje ≤ 2 o un riesgo incompatible con las compuertas del perfil (modalidad, vigilancia de presencia, piso salarial).

**Ángulo de pitch.** 1–2 frases en primera persona que conecten el perfil del usuario con la tesis de valor, sin inventar logros ni métricas que no tenga.

## Reglas anti-fabricación (no negociables)

- Todo `evidencia` es una **cita literal y contigua** del JD (≥ 8 caracteres, sin "…" ni paráfrasis). El validador la rechaza si no aparece en el texto. Mejor 1 cita exacta que 3 aproximadas.
- `encaje_tecnico.nivel ≥ 3` exige al menos una cita.
- No inventes datos de la empresa (tamaño, clientes, financiamiento, stack) que no estén en el JD. Si `sin_descripcion` es true (p. ej. LinkedIn invitado), evalúa solo por título con `confianza: "baja"` y `veredicto: "explorar"`, con evidencias vacías.
- Si `descripcion_recortada` es true, dilo en `resumen`.

## Esquema (todos los campos obligatorios salvo `riesgos[].evidencia`)

```json
{
  "vacante_id": "remotive:123456",
  "veredicto": "postular | explorar | descartar",
  "confianza": "alta | media | baja",
  "resumen": "≤ 300 caracteres: por qué este veredicto",
  "encaje_tecnico": {
    "nivel": 4,
    "piden": ["SQL", "dashboards", "stakeholder reporting"],
    "brechas": ["dbt en producción"],
    "evidencia": ["build dashboards for the sales team"]
  },
  "tesis_valor": {
    "proceso": "…",
    "cuello_de_botella": "…",
    "palanca_costo_roi": "…",
    "expansion_valor": "…",
    "kpis": ["tiempo de ciclo por reporte", "% de reportes automatizados"],
    "evidencia": ["reduce manual reporting time"]
  },
  "riesgos": [
    {"tipo": "autonomia | modalidad | salario | alcance | estabilidad | otro",
     "detalle": "…", "evidencia": "cita literal opcional"}
  ],
  "preguntas": ["1 a 5 preguntas para confirmar antes de postular"],
  "angulo_pitch": "…"
}
```

`riesgos` puede ir vacío (`[]`). No agregues campos fuera del esquema.
