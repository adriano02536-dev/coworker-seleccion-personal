import pytest

from coworker.config import CONFIG, cargar_perfil
from coworker.modelos import Vacante


@pytest.fixture(scope="session")
def perfil():
    # Siempre el ejemplo versionado: los tests no dependen del perfil.yaml privado.
    return cargar_perfil(CONFIG / "perfil.example.yaml")


@pytest.fixture
def vac():
    def _crear(descripcion="", titulo="AI Engineer", empresa="Acme", fuente="remotive", id_externo="1", **kw):
        return Vacante(fuente=fuente, id_externo=id_externo, titulo=titulo, empresa=empresa,
                       url=f"https://ejemplo.test/{id_externo}", descripcion=descripcion, **kw)
    return _crear
