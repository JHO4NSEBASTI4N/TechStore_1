"""Utilidades de texto para comparar nombres de productos sin falsos negativos."""

import re
import unicodedata

_ESPACIOS = re.compile(r"\s+")


def normalizar(texto: str | None) -> str:
    """Devuelve el texto en minúsculas, sin acentos y con espacios simples.

    Se usa para detectar productos repetidos aunque el usuario escriba el
    nombre con mayúsculas distintas, tildes o espacios de más.
    """
    if not texto:
        return ""
    sin_acentos = "".join(
        caracter
        for caracter in unicodedata.normalize("NFKD", texto)
        if not unicodedata.combining(caracter)
    )
    return _ESPACIOS.sub(" ", sin_acentos).strip().lower()
