"""Ayudas para los scripts de consola (build, publicación, empaquetado)."""
import sys


def salir(mensaje):
    """Muestra el error y termina el script con código 1."""
    print(f"\n*** {mensaje}")
    sys.exit(1)
