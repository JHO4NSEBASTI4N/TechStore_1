"""Configuración de pytest a nivel de proyecto.

Los scripts heredados (``tests/test_regresiones.py`` y
``tests/reto_integrador.py``) necesitan una API en ejecución y una base
preparada, por lo que se ejecutan manualmente y no deben recogerse como
pruebas automáticas. ``collect_ignore`` se declara aquí porque pytest lo lee
desde el ``conftest.py`` del directorio raíz del proyecto.
"""

collect_ignore = [
    "tests/test_regresiones.py",
    "tests/reto_integrador.py",
]
