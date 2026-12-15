# publicar.py — publica la versión compilada de Auditor en el servidor para que los usuarios la reciban.
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))
import actualizador as act  # noqa: E402
from actualizador import __version__  # noqa: E402
from motor_auditor.comun.archivos import escritura_atomica, guardar_json_atomico  # noqa: E402
from consola import salir  # noqa: E402


def main() -> None:
    instalador = RAIZ / "instaladores" / f"{act.PREFIJO_INSTALADOR}_{__version__}.exe"
    if not instalador.exists():
        salir(f"No existe {instalador}. Ejecuta primero build.bat.")

    destino = act.ruta_servidor()
    print(f"Servidor: {destino}")
    try:
        destino.mkdir(parents=True, exist_ok=True)
        prueba = destino / ".prueba_escritura"
        prueba.write_text("ok", encoding="utf-8")
        prueba.unlink()
    except OSError as e:
        salir(f"No se puede escribir en el servidor ({e}).\n"
               "Verifica que el equipo esté conectado a la red empresarial (o VPN) y que tengas permiso de escritura.")

    publicada = act.leer_publicada(destino)
    if publicada:
        print(f"Versión publicada actualmente: v{publicada.get('version')}")
        if act.tupla(publicada.get("version", "0")) >= act.tupla(__version__):
            if input(f"La v{__version__} no es mayor que la publicada. ¿Publicar de todas formas? (s/N): ").strip().lower() != "s":
                salir("Publicación cancelada. Sube el número en version.py y vuelve a ejecutar build.bat.")

    notas = input(f"Novedades de la versión {__version__} (Enter para omitir): ").strip()
    obligatoria = input("¿Actualización obligatoria? (s/N): ").strip().lower() == "s"

    print("Copiando instalador al servidor...")
    huella = act.sha256(instalador)
    final = destino / instalador.name
    # Se copia a un temporal y solo se pone en su lugar si la huella coincide (si no, el temporal se borra)
    with escritura_atomica(final, prefijo=f"{instalador.name}.parcial_") as parcial:
        shutil.copy2(instalador, parcial)
        if act.sha256(parcial) != huella:
            salir("La copia al servidor quedó incompleta. Intenta de nuevo.")

    info = {
        "version": __version__,
        "instalador": final.name,
        "notas": notas,
        "obligatoria": obligatoria,
        "sha256": huella,
        "publicado": datetime.now().isoformat(timespec="seconds"),
        "publicado_por": os.getenv("USERNAME", ""),
    }
    guardar_json_atomico(destino / act.ARCHIVO_VERSION, info)  # al final: los clientes ven la versión ya copiada
    print(f"\nVersión {__version__} publicada en {destino}")


if __name__ == "__main__":
    main()