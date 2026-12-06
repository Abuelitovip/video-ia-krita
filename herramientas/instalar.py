"""Instalador de "Vídeo IA (Wan 2.2)" para Krita.  /  Installer for "AI Video (Wan 2.2)" for Krita.

Copia el plugin a la carpeta de plugins de Python de Krita y lo activa. No toca el plugin
AI Diffusion ni descarga nada: los modelos de vídeo y RIFE los instala el propio panel
(enseñando antes qué descarga), porque pesan mucho y conviene que lo decidas tú.
Los mensajes salen en español si Windows está en español, y si no en inglés.

Uso / usage:  python instalar.py [--desinstalar] [--probar] [--krita-datos RUTA] [--kritarc RUTA]
"""

import argparse
import ctypes
import datetime
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # carpeta del paquete
APPDATA = Path(os.environ.get("APPDATA", ""))
LOCALAPPDATA = Path(os.environ.get("LOCALAPPDATA", ""))
NOMBRE = "video_ia"
CLAVE = f"enable_{NOMBRE}"

sys.dont_write_bytecode = True   # no dejar __pycache__ en el paquete
sys.path.insert(0, str(HERE / "plugin" / NOMBRE))
import nucleo  # noqa: E402  (solo biblioteca estándar: sirve fuera de Krita)


def _windows_en_espanol():
    try:
        return ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x0A
    except Exception:
        return True


ES = _windows_en_espanol()


def say(es="", en=None):
    """Escribe el mensaje en español, o en inglés si Windows no está en español."""
    print(es if ES or en is None else en, flush=True)


def krita_running():
    if os.name != "nt":
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq krita.exe"], capture_output=True, text=True).stdout
        return "krita.exe" in out.lower()
    except Exception:
        return False


def activar(kritarc: Path, valor: bool, probar: bool):
    """Pone enable_video_ia=true/false en la sección [python] de kritarc."""
    linea = f"{CLAVE}={'true' if valor else 'false'}"
    if not kritarc.exists():
        say(f"AVISO: no encuentro {kritarc} (¿Krita no se ha abierto nunca?).",
            f"WARNING: {kritarc} not found (has Krita never been opened?).")
        say("Actívalo a mano: Preferencias > Configurar Krita > Gestor de complementos de Python > Vídeo IA.",
            "Enable it by hand: Settings > Configure Krita > Python Plugin Manager > Vídeo IA.")
        return
    texto = kritarc.read_text(encoding="utf-8-sig", errors="surrogateescape")
    if re.search(rf"^{CLAVE}=", texto, flags=re.M):
        nuevo = re.sub(rf"^{CLAVE}=.*$", linea, texto, flags=re.M)
    elif re.search(r"^\[python\]\s*$", texto, flags=re.M):
        nuevo = re.sub(r"^(\[python\]\s*)$", rf"\1\n{linea}", texto, count=1, flags=re.M)
    else:
        nuevo = texto.rstrip("\n") + f"\n\n[python]\n{linea}\n"
    if nuevo == texto:
        say(f"Krita: el complemento ya estaba {'activado' if valor else 'desactivado'}.",
            f"Krita: the plugin was already {'enabled' if valor else 'disabled'}.")
        return
    if probar:
        say(f"Krita: se {'activaría' if valor else 'desactivaría'} el complemento en {kritarc}",
            f"Krita: the plugin would be {'enabled' if valor else 'disabled'} in {kritarc}")
        return
    copia = kritarc.with_name(kritarc.name + f".antes_{NOMBRE}")
    shutil.copy2(kritarc, copia)
    kritarc.write_text(nuevo, encoding="utf-8", errors="surrogateescape", newline="")
    say(f"Krita: complemento {'activado' if valor else 'desactivado'} (copia de la configuración: {copia.name}).",
        f"Krita: plugin {'enabled' if valor else 'disabled'} (settings backup: {copia.name}).")


def informe_servidor():
    """Dice qué hay en el servidor de AI Diffusion. No cambia nada."""
    say("")
    base = nucleo.carpeta_servidor()
    if not base:
        say("Servidor: no encuentro el servidor local de AI Diffusion.",
            "Server: the local AI Diffusion server was not found.")
        say("  El panel necesita Krita AI Diffusion con su servidor local (o un ComfyUI con los mismos\n"
            "  nodos). Instálalo desde su panel: Configurar > Servidor local.",
            "  The panel needs Krita AI Diffusion with its local server (or a ComfyUI with the same\n"
            "  nodes). Install it from its panel: Configure > Local server.")
        return
    say(f"Servidor: {base}", f"Server: {base}")
    faltan = nucleo.faltan_en_disco(list(nucleo.ARCHIVOS))
    if faltan:
        gb = sum(f[5] for f in faltan) / 1e9
        say(f"  Modelos de vídeo: faltan {len(faltan)} ({gb:.1f} GB). El panel te ofrecerá instalarlos:",
            f"  Video models: {len(faltan)} missing ({gb:.1f} GB). The panel will offer to install them:")
        for f in faltan:
            say(f"    - {f[0]} ({f[5] / 1e9:.2f} GB)")
    else:
        say("  Modelos de vídeo (Wan 2.2): todos instalados.", "  Video models (Wan 2.2): all installed.")
    if nucleo.rife_estado(info={}) != "falta":   # sin preguntar al servidor: solo mira el disco
        say("  RIFE (fluidez buena): instalado.", "  RIFE (good smoothing): installed.")
    else:
        say("  RIFE (fluidez buena): no instalado. Es opcional; el botón de RIFE del panel lo instala (~40 MB).",
            "  RIFE (good smoothing): not installed. It is optional; the panel's RIFE button installs it (~40 MB).")
    if not nucleo.python_servidor():
        say("  AVISO: no encuentro el Python del servidor: el montaje del vídeo no funcionaría.",
            "  WARNING: the server's Python was not found: assembling the video would not work.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--desinstalar", action="store_true")
    ap.add_argument("--probar", action="store_true", help="solo comprobar, sin cambiar nada / only check")
    ap.add_argument("--krita-datos", default=str(APPDATA / "krita"), help="carpeta de recursos de Krita")
    ap.add_argument("--kritarc", default=str(LOCALAPPDATA / "kritarc"))
    ap.add_argument("--sin-comprobar-krita", action="store_true")
    args = ap.parse_args()
    if args.probar:
        say("=== Comprobar 'Vídeo IA (Wan 2.2)' para Krita ===", "=== Check 'AI Video (Wan 2.2)' for Krita ===")
    elif args.desinstalar:
        say("=== Desinstalar 'Vídeo IA (Wan 2.2)' para Krita ===", "=== Uninstall 'AI Video (Wan 2.2)' for Krita ===")
    else:
        say("=== Instalar 'Vídeo IA (Wan 2.2)' para Krita ===", "=== Install 'AI Video (Wan 2.2)' for Krita ===")

    datos = Path(args.krita_datos)
    pykrita = datos / "pykrita"
    if not datos.exists():
        say(f"ERROR: no encuentro la carpeta de Krita en {datos}", f"ERROR: Krita's folder not found at {datos}")
        say('Abre Krita una vez o indica la ruta con --krita-datos "RUTA\\krita".',
            'Open Krita once or give the path with --krita-datos "PATH\\krita".')
        return 1
    say(f"Carpeta de plugins de Krita: {pykrita}", f"Krita plugins folder: {pykrita}")
    if not (pykrita / "ai_diffusion" / "__init__.py").exists():
        say("AVISO: no encuentro el plugin Krita AI Diffusion. Vídeo IA usa su servidor: instálalo antes\n"
            "       (https://github.com/Acly/krita-ai-diffusion).",
            "WARNING: the Krita AI Diffusion plugin was not found. AI Video uses its server: install it first\n"
            "         (https://github.com/Acly/krita-ai-diffusion).")

    if not args.probar and not args.sin_comprobar_krita and krita_running():
        say("ERROR: Krita está abierto. Ciérralo del todo y vuelve a ejecutar esto.",
            "ERROR: Krita is open. Close it completely and run this again.")
        return 1

    destino = pykrita / NOMBRE
    escritorio = pykrita / f"{NOMBRE}.desktop"
    kritarc = Path(args.kritarc)

    if args.desinstalar:
        if args.probar:
            if destino.exists():
                say(f"Se borraría: {destino}", f"Would delete: {destino}")
            else:
                say("Se borraría: (nada, no está instalado)", "Would delete: (nothing, it is not installed)")
        else:
            if destino.exists():
                shutil.rmtree(destino)
            if escritorio.exists():
                escritorio.unlink()
            say(f"Plugin eliminado de {pykrita}", f"Plugin removed from {pykrita}")
        activar(kritarc, False, args.probar)
        say("")
        say("No se borran los modelos de vídeo ni RIFE (están en el servidor de AI Diffusion y pesan\n"
            "mucho). Tus vídeos de la carpeta GeneradosIA tampoco se tocan.",
            "The video models and RIFE are not deleted (they live in the AI Diffusion server and are\n"
            "large). Your videos in the GeneradosIA folder are not touched either.")
        return 0

    if args.probar:
        if destino.exists():
            say(f"Plugin: ya instalado, se actualizaría en {destino}", f"Plugin: already installed, would be updated in {destino}")
        else:
            say(f"Plugin: se instalaría en {destino}", f"Plugin: would be installed in {destino}")
    else:
        pykrita.mkdir(parents=True, exist_ok=True)
        copia = None
        if destino.exists():
            sello = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
            copia = datos / "copias_plugin" / f"{NOMBRE}_antes_{sello}"
            copia.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(destino, copia, ignore=shutil.ignore_patterns("__pycache__"))
            shutil.rmtree(destino)
            say(f"Copia de la versión anterior: {copia}", f"Backup of the previous version: {copia}")
        shutil.copytree(HERE / "plugin" / NOMBRE, destino, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy2(HERE / "plugin" / f"{NOMBRE}.desktop", escritorio)
        if copia is not None:
            # tiempos.json lo va rellenando el panel con lo que tardan tus vídeos (para calcular el tiempo
            # que falta): no viene en el paquete, así que se recupera de la copia.
            if (copia / "tiempos.json").is_file():
                shutil.copy2(copia / "tiempos.json", destino / "tiempos.json")
                say("Tiempos de generación aprendidos: conservados.", "Learned generation times: kept.")
            # idiomas que añadiste tú (fr.json…): se conservan; los que trae el paquete se actualizan
            propios = [f for f in (copia / "idiomas").glob("*.json") if not (destino / "idiomas" / f.name).exists()]
            for f in propios:
                shutil.copy2(f, destino / "idiomas" / f.name)
            if propios:
                nombres = ", ".join(f.name for f in propios)
                say(f"Idiomas añadidos por ti: conservados ({nombres}).", f"Languages you added: kept ({nombres}).")
        say(f"Plugin instalado en {destino}", f"Plugin installed in {destino}")
    activar(kritarc, True, args.probar)
    informe_servidor()
    if not args.probar:
        say("")
        say("Listo. Abre Krita: el panel 'Vídeo IA' sale a la derecha (si no, Preferencias > Paneles > Vídeo IA).",
            "Done. Open Krita: the 'AI Video' panel appears on the right (if not, Settings > Dockers > AI Video).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
