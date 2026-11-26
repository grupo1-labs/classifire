"""Errores de las entradas, con mensajes en castellano para quien sube las imágenes."""


class UnsupportedInput(ValueError):
    """La entrada no se admite todavía. La API la convierte en un 422 con este mensaje."""
