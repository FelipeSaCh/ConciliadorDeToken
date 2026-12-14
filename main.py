import sys

from core.errors import logger, registrar_excepcion_no_controlada


def main():
    sys.excepthook = registrar_excepcion_no_controlada
    from core.config import PORTABLE
    logger.info("Iniciando aplicación" + (" (portable)" if PORTABLE else ""))

    if PORTABLE:
        from ui.acceso import solicitar_clave
        if not solicitar_clave():
            logger.warning("Versión portable: acceso denegado o cancelado")
            return

    from ui.app import ConciliadorApp

    ConciliadorApp().mainloop()


if __name__ == "__main__":
    main()