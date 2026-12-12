# Coworker de selección de personal

Agente de línea de comandos que automatiza tu búsqueda de empleo, sea cual sea tu rol: consulta fuentes públicas de vacantes, aplica filtros duros, puntúa cada oferta con evidencia citada del propio aviso y prepara la postulación. **Nunca envía nada sin la aprobación explícita de una persona.**

Lo construí aplicando mi formación en Ingeniería Industrial a un proceso real: buscar trabajo tiene un cuello de botella (leer decenas de avisos para descartar casi todos) que se puede resolver con reglas deterministas, y dejar el criterio humano solo donde importa.

## Qué problema resuelve

| Antes | Con el Coworker |
|---|---|
| Revisar a mano avisos de 8+ portales | Una sola consulta (`coworker buscar`) y un ranking |
| Descartar por intuición | Compuertas duras y puntaje con desglose por componente |
| Gastar tokens de IA en todo | Python decide primero; el modelo solo ve lo que sobrevive (0 tokens en la rutina diaria) |
| Postular de forma impulsiva | Doble aprobación humana antes de cualquier envío |

## Cómo funciona

```mermaid
flowchart TD
    P["Tu perfil<br/>coworker iniciar"] --> B
    F["Fuentes públicas sin login<br/>Remotive · RemoteOK · Himalayas · Jobicy<br/>Get on Board · WWR · Arbeitnow · ATS"] --> B["buscar"]
    B --> N["Normalizar y deduplicar"]
    N --> C{"Compuertas duras"}
    C -->|"1 relevancia al rol"| C2["2 salario mínimo"]
    C2 --> C3["3 modalidad remoto/híbrido"]
    C3 --> C4["4 autonomía: sin vigilancia"]
    C4 --> S["Puntaje 0-100<br/>con evidencia citada del aviso"]
    S --> R["Ranking y reporte.md"]
    R --> E["/evaluar (opcional, con LLM)<br/>tesis de valor y riesgos"]
    E --> Q["Cola de envío"]
    R --> Q
    Q --> H1{"coworker ok<br/>primer check"}
    H1 --> H2{"Sí en el chat<br/>segundo check"}
    H2 --> X["/postular<br/>envío asistido"]
    C -.->|"no pasa"| D["Descartada con motivo"]
```

- **Fuentes (sin login):** Remotive, RemoteOK, Himalayas, Jobicy, Get on Board, We Work Remotely, Arbeitnow y ATS públicos (Greenhouse, Lever, Ashby). LinkedIn en modo invitado existe, pero viene **apagado**. Para portales con login (Computrabajo, Bumeran, Indeed) hay carga manual con `coworker agregar`.
- **Compuertas duras, en orden:** relevancia al rol → salario mínimo (sin dato queda como `a_confirmar`) → modalidad remota o híbrida → autonomía (las banderas rojas duras, como software de monitoreo, descartan).
- **Puntaje:** encaje técnico, impacto de proceso, autonomía, compensación y modalidad, con pesos configurables. Cada componente cita frases textuales del aviso; **no se inventa evidencia**.
- **Triage opcional:** `coworker economico --triage` manda un solo lote a un modelo pequeño (Haiku vía `claude -p`). La rutina `coworker diario` (buscar, sincronizar, pre-filtrar) no gasta tokens.
- **Seguimiento:** reporte en Markdown y Excel de seguimiento de postulaciones.

## Lo único que personalizas

Solo tu **perfil**. `coworker iniciar` te pregunta el rol, los términos que aparecen en los avisos, tus años de experiencia y tu salario mínimo, y escribe `config/perfil.yaml`; también puedes pasar los datos como opciones (`--rol`, `--terminos`, `--anios`, `--piso`). Después solo corres `coworker hoy` y revisas el reporte. Las skills `/evaluar` y `/postular` (carpeta `.claude/skills/`) leen ese mismo perfil: no hay que editarlas.

## Principios de diseño

1. **Sin login ni evasión.** Solo APIs, feeds y HTML públicos. Pausa de 1–3 s entre peticiones, agente de usuario genérico, tiempo de espera y parada ante HTTP 429.
2. **Anti-fabricación.** El reporte solo cita lo que dice el aviso.
3. **Humano en el bucle.** Un envío necesita `coworker ok <id>` en la terminal **y** una confirmación en el chat con el formulario ya lleno. Sin captcha-evasión.
4. **Datos personales fuera del repo.** `config/perfil.yaml`, `data/` y `salidas/` están en `.gitignore`; solo se publica `perfil.example.yaml`.
5. **Determinista primero.** Si una tarea se puede resolver con reglas, no se le delega a un modelo.

## Instalación

```bash
git clone https://github.com/adriano02536-dev/coworker-seleccion-personal.git
cd coworker-seleccion-personal
python -m venv .venv
.venv\Scripts\activate          # en Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m coworker iniciar      # te hace unas preguntas y crea tu perfil (config/perfil.yaml)
pytest -q                       # 118 pruebas
```

## Uso

```bash
python -m coworker hoy             # todo en uno: buscar, prefiltrar y generar el reporte
python -m coworker buscar          # consulta las fuentes habilitadas
python -m coworker listar          # ranking de vacantes
python -m coworker reporte         # genera salidas/reporte.md
python -m coworker excel           # Excel de seguimiento
python -m coworker diario          # rutina sin tokens, apta para tarea programada
python -m coworker --help          # todos los comandos
```

Las fuentes y las consultas se editan en `config/fuentes.yaml`; los pesos, el piso salarial y las palabras clave, en `config/perfil.yaml`.

## Estructura

```
coworker/        código (CLI, fuentes, filtros, puntaje, ranking, reporte)
coworker/fuentes un módulo por portal
tests/           118 pruebas con fixtures de cada fuente
config/          fuentes.yaml y perfil.example.yaml
.claude/skills/  /evaluar y /postular para Claude Code (plantillas)
scripts/         rutina diaria (PowerShell)
```

## Stack

Python 3.13 · requests · selectolax · polars · rapidfuzz · PyYAML · openpyxl · pytest

## Licencia

MIT. Ver [LICENSE](LICENSE).

## Autor

Franchesco Adriano Valenzuela Castillo · Ingeniería Industrial · agentes de IA y automatización de procesos.
Otro proyecto relacionado: [linkedin-agentops](https://github.com/adriano02536-dev/linkedin-agentops).
