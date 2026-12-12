"""Modelos de datos del núcleo (contrato entre fuentes, filtros, puntaje y db)."""
from dataclasses import dataclass, field

ESTADOS = ("nueva", "aprobada", "a_confirmar", "descartada")
MARCAS = ("interesa", "postulada", "archivada")


@dataclass
class Vacante:
    """Vacante cruda tal como la entrega un adaptador. `descripcion` ya es texto plano."""
    fuente: str
    id_externo: str
    titulo: str
    empresa: str
    url: str
    descripcion: str = ""
    ubicacion: str = ""
    salario_texto: str = ""      # campo estructurado del portal, si existe (ej. "USD 60000-80000 /año")
    modalidad_texto: str = ""    # etiqueta del portal, si existe (ej. "remote")
    publicada: str = ""          # ISO 8601
    etiquetas: list[str] = field(default_factory=list)

    @property
    def id(self) -> str:
        return f"{self.fuente}:{self.id_externo}"

    def texto_completo(self) -> str:
        partes = [self.titulo, self.ubicacion, self.modalidad_texto, self.salario_texto,
                  " ".join(self.etiquetas), self.descripcion]
        return "\n".join(p for p in partes if p)


@dataclass
class Salario:
    minimo: float
    maximo: float
    moneda: str          # PEN | USD | EUR
    periodo: str         # mes | año | hora | semana
    original: str        # fragmento literal del texto
    periodo_inferido: bool = False
    pen_mes_min: float = 0.0
    pen_mes_max: float = 0.0


@dataclass
class Modalidad:
    tipo: str                      # remoto | hibrido | presencial | desconocida
    dias: int | None = None        # días presenciales por semana (None = no especificado)
    evidencia: list[str] = field(default_factory=list)


@dataclass
class ResultadoFiltro:
    estado: str                    # aprobada | a_confirmar | descartada
    motivo: str                    # descartada: "relevancia" | "salario" | "modalidad" | "autonomia:<flag>"
                                   # a_confirmar: "salario,modalidad" ; aprobada: ""
    salario: Salario | None
    modalidad: Modalidad
    senales: list[str] = field(default_factory=list)
    evidencia: dict[str, list[str]] = field(default_factory=dict)


@dataclass
class Puntaje:
    total: int
    desglose: dict[str, float] = field(default_factory=dict)
    evidencia: dict[str, list[str]] = field(default_factory=dict)
    senales: list[str] = field(default_factory=list)
