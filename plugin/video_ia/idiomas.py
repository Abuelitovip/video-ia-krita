"""Textos de Vídeo IA en varios idiomas.

Cada archivo de la carpeta «idiomas» (es.json, en.json…) es una lista de {identificador: texto}. Para añadir
un idioma basta con copiar en.json, renombrarlo (fr.json…) y traducir los textos de la derecha.
Solo usa la biblioteca estándar (Qt y Krita son opcionales), así que también sirve fuera de Krita.
"""
import json
import locale
import os
import weakref

CARPETA_IDIOMAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "idiomas")
AJUSTES = "video_ia"
_IDIOMA = None
PANELES = weakref.WeakSet()   # paneles abiertos: se retraducen al cambiar de idioma


def _leer(ruta):
    try:
        with open(ruta, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _normalizar(codigo):
    return str(codigo).strip().lower().replace("-", "_")


def idiomas_disponibles():
    """{código: nombre visible} de los archivos de la carpeta de idiomas."""
    res = {}
    try:
        archivos = sorted(os.listdir(CARPETA_IDIOMAS))
    except OSError:
        return res
    for archivo in archivos:
        if archivo.lower().endswith(".json"):
            codigo = _normalizar(archivo[:-5])
            res[codigo] = _leer(os.path.join(CARPETA_IDIOMAS, archivo)).get("_language", codigo)
    return res


def idioma_elegido():
    """Idioma elegido a mano en la ayuda ("" = automático)."""
    try:
        from krita import Krita  # type: ignore
        return Krita.instance().readSetting(AJUSTES, "idioma", "") or ""
    except Exception:  # noqa: BLE001 — fuera de Krita
        return ""


def idiomas_de_krita():
    """Idiomas de la interfaz de Krita por orden de preferencia. Krita puede estar en un idioma distinto
    al de Windows: primero se mira el que se eligió en Krita (Preferencias → Cambiar el idioma de la aplicación)."""
    lista = []
    try:
        from PyQt5.QtCore import QLocale, QSettings, QStandardPaths
        config = QStandardPaths.writableLocation(QStandardPaths.GenericConfigLocation)
        valor = QSettings(os.path.join(config, "klanguageoverridesrc"), QSettings.IniFormat).value("Language/krita", "")
        if isinstance(valor, (list, tuple)):
            valor = ":".join(valor)
        lista += [v for v in str(valor or "").split(":") if v]
        lista += [v for v in os.environ.get("LANGUAGE", "").split(":") if v]
        lista.append(QLocale().name())                  # Krita ajusta el idioma por defecto al suyo
        lista += list(QLocale.system().uiLanguages())   # último recurso: el idioma de Windows
    except Exception:  # noqa: BLE001 — sin Qt (fuera de Krita): el idioma del sistema
        lista += [v for v in os.environ.get("LANGUAGE", "").split(":") if v]
        try:
            lista.append(locale.getlocale()[0] or "")
        except Exception:  # noqa: BLE001
            pass
    return lista


def codigo_idioma():
    disponibles = idiomas_disponibles()
    manual = idioma_elegido()
    for candidato in ([manual] if manual else []) + idiomas_de_krita():
        c = _normalizar(candidato)
        for prueba in (c, c.split("_")[0]):
            if prueba in disponibles:
                return prueba
    return "en" if "en" in disponibles else "es"


def idioma():
    """{"codigo", "textos"} del idioma activo. Lo que falte en un archivo incompleto sale en inglés."""
    global _IDIOMA
    if _IDIOMA is None:
        codigo = codigo_idioma()
        textos = {}
        for c in ("es", "en", codigo):              # el último manda
            datos = _leer(os.path.join(CARPETA_IDIOMAS, c + ".json"))
            textos.update({k: v for k, v in datos.items() if not k.startswith("_") and isinstance(v, str)})
        _IDIOMA = {"codigo": codigo, "textos": textos}
    return _IDIOMA


def cambiar(codigo):
    """Guarda el idioma elegido ("" = automático) y olvida el anterior."""
    global _IDIOMA
    try:
        from krita import Krita  # type: ignore
        Krita.instance().writeSetting(AJUSTES, "idioma", codigo)
    except Exception:  # noqa: BLE001
        pass
    _IDIOMA = None
    for panel in list(PANELES):
        try:
            panel.retraducir()
        except Exception:  # noqa: BLE001 — un panel ya cerrado no debe impedir el cambio
            pass


def t(clave, **datos):
    """Texto traducido; los {nombre} del texto se rellenan con «datos» (p. ej. t("st_saved", name=n))."""
    texto = idioma()["textos"].get(clave, clave)
    if datos:
        try:
            return texto.format(**datos)
        except (KeyError, IndexError, ValueError):   # llaves mal escritas en una traducción
            return texto
    return texto
