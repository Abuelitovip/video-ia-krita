"""Ventana de ayuda de «Vídeo IA»: pestañas con iconos de color y una pestaña «Estado» que comprueba
servidor, modelos, RIFE y ffmpeg (solo mira el disco y lo que ya sabe el panel: no espera a la red).
Los textos salen de los archivos de idioma (carpeta «idiomas»); aquí solo está la estructura."""
import html
import os
import shutil
import sys
import subprocess

from PyQt5.QtCore import QPointF, QRectF, QSize, Qt
from PyQt5.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PyQt5.QtWidgets import (QApplication, QComboBox, QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QLabel,
                             QScrollArea, QTabWidget, QToolButton, QVBoxLayout, QWidget)

from . import idiomas, nucleo
from .idiomas import t

URL_AI_DIFFUSION = "https://github.com/Acly/krita-ai-diffusion"

# Pestañas de la ayuda: (identificador de la pestaña, icono, [icono de cada línea]). Los textos son
# «<id>_tab», «<id>_title» y «<id>_1», «<id>_2»… en los archivos de idioma. Icono vacío = viñeta.
AYUDA = [
    ("help_generate", "generar", ["", "", "generar", "detener", "", "ayuda"]),
    ("help_loop", "tab_bucle", ["", "tab_bucle", "pelicula"]),
    ("help_smooth", "tab_fluidez", ["", "rapido", "bueno", "lenta", ""]),
    ("help_videos", "tab_videos", ["vista", "", "carpeta", "engranaje", ""]),
]


# ---------------------------------------------------------------- estado
def estado(panel):
    """Lista de (tipo, texto) con tipo «ok», «aviso» o «mal». Rápido: no pregunta al servidor."""
    filas = []
    plugins = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if not os.path.isfile(os.path.join(plugins, "ai_diffusion", "__init__.py")):
        filas.append(("mal", t("status_ai_missing", link=URL_AI_DIFFUSION)))
        return filas
    filas.append(("ok", t("status_ai_ok")))

    try:
        base = nucleo.carpeta_servidor()
    except Exception:  # noqa: BLE001
        base = None
    if not base:
        filas.append(("mal", t("status_no_server")))
        return filas
    if getattr(panel, "faltan", None) == ["servidor"]:
        filas.append(("aviso", t("status_server_disconnected", folder=html.escape(base))))
    else:
        filas.append(("ok", t("status_server_ok", folder=html.escape(base))))

    try:
        faltan = nucleo.faltan_en_disco(list(nucleo.ARCHIVOS))
    except Exception:  # noqa: BLE001
        faltan = []
    if faltan:
        gb = sum(f[5] for f in faltan) / 1e9
        filas.append(("aviso", t("status_models_missing", count=len(faltan), gb=f"{gb:.1f}")))
    else:
        filas.append(("ok", t("status_models_ok")))

    try:
        rife = nucleo.rife_estado(info={})   # solo el disco
    except Exception:  # noqa: BLE001
        rife = "falta"
    if rife in ("listo", "reiniciar"):
        filas.append(("ok", t("status_rife_ok")))
    elif rife == "falta":
        filas.append(("aviso", t("status_rife_missing")))

    try:
        ffmpeg = nucleo.ruta_ffmpeg()
        hay_ffmpeg = os.path.isfile(ffmpeg) or bool(shutil.which(ffmpeg))
    except Exception:  # noqa: BLE001
        hay_ffmpeg = False
    if not hay_ffmpeg:
        filas.append(("mal", t("status_no_ffmpeg")))
    if not nucleo.python_servidor():
        filas.append(("mal", t("status_no_python")))

    carpeta = getattr(panel, "carpeta", "")
    if carpeta:
        filas.append(("ok", t("status_folder", folder=html.escape(carpeta))))
    return filas


# ---------------------------------------------------------------- ventana
class DialogoAyuda(QDialog):
    def __init__(self, panel=None):
        super().__init__(panel)
        self.reabrir = False   # True si se cierra para cambiar de idioma (el panel la vuelve a abrir)
        self.setWindowTitle(t("help_window_title"))
        fuente = QFont(self.font())
        if fuente.pointSizeF() > 0:
            fuente.setPointSizeF(fuente.pointSizeF() * 1.25)
        self.setFont(fuente)
        self.fuente = fuente

        pestanas = QTabWidget()
        pestanas.setIconSize(QSize(22, 22))

        # Pestaña «Estado»: su icono resume todo (verde, naranja o rojo).
        filas = estado(panel)
        tipos = {tipo for tipo, _ in filas}
        resumen = "mal" if "mal" in tipos else ("aviso" if "aviso" in tipos else "ok")
        pagina, capa = self._pagina(t("status_title"))

        # Idioma arriba del todo: es lo que más cuesta encontrar, así que va lo primero que se ve.
        fila_idioma = QHBoxLayout()
        fila_idioma.addWidget(QLabel(t("lang_label")))
        combo_idioma = QComboBox()
        combo_idioma.addItem(t("lang_auto"), "")
        for codigo, nombre_idioma in idiomas.idiomas_disponibles().items():
            combo_idioma.addItem(f"{nombre_idioma} ({codigo})", codigo)
        combo_idioma.setCurrentIndex(max(0, combo_idioma.findData(idiomas.idioma_elegido())))
        fila_idioma.addWidget(combo_idioma, 1)
        boton_carpeta = QToolButton()
        boton_carpeta.setText(t("lang_open_folder"))
        boton_carpeta.setIcon(icono("carpeta"))
        boton_carpeta.setIconSize(QSize(20, 20))
        boton_carpeta.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        boton_carpeta.clicked.connect(lambda: abrir(idiomas.CARPETA_IDIOMAS))
        fila_idioma.addWidget(boton_carpeta)
        capa.addLayout(fila_idioma)
        nota_idioma = QLabel(t("lang_note"))
        nota_idioma.setWordWrap(True)
        nota_idioma.setTextFormat(Qt.RichText)
        nota_idioma.setEnabled(False)
        capa.addWidget(nota_idioma)

        def cambio_idioma(_indice):
            idiomas.cambiar(combo_idioma.currentData() or "")   # retraduce también los paneles abiertos
            self.reabrir = True
            self.accept()
        combo_idioma.currentIndexChanged.connect(cambio_idioma)

        capa.addSpacing(10)
        linea = QFrame()
        linea.setFrameShape(QFrame.HLine)
        linea.setEnabled(False)
        capa.addWidget(linea)
        capa.addSpacing(6)

        intro = QLabel(t("status_intro"))
        intro.setWordWrap(True)
        capa.addWidget(intro)
        caja = QFrame()
        caja.setFrameShape(QFrame.StyledPanel)
        capa_caja = QVBoxLayout(caja)
        capa_caja.setContentsMargins(10, 8, 10, 8)
        capa_caja.setSpacing(6)
        for tipo, texto in filas:
            capa_caja.addLayout(self._fila(tipo, texto, 22))
        capa.addWidget(caja)
        leyenda = QLabel(t("status_legend"))
        leyenda.setWordWrap(True)
        leyenda.setEnabled(False)
        capa.addWidget(leyenda)

        capa.addSpacing(8)
        capa.addLayout(self._apartado(t("needs_title"), "chip"))
        capa.addLayout(self._fila("", t("needs_hardware"), 26))
        capa.addLayout(self._fila("", t("needs_downloads"), 26))
        leeme = QToolButton()
        leeme.setText(t("open_readme"))
        leeme.setIcon(icono("documento"))
        leeme.setIconSize(QSize(20, 20))
        leeme.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        leeme.clicked.connect(abrir_leeme)
        fila_leeme = QHBoxLayout()
        fila_leeme.addWidget(leeme)
        fila_leeme.addStretch(1)
        capa.addLayout(fila_leeme)

        capa.addStretch(1)
        pestanas.addTab(pagina, icono(resumen), t("status_tab"))

        for clave, nombre_icono, iconos_filas in AYUDA:
            pagina, capa = self._pagina(t(clave + "_title"))
            pestanas.addTab(pagina, icono(nombre_icono), t(clave + "_tab"))
            for n, icono_fila in enumerate(iconos_filas, 1):
                capa.addLayout(self._fila(icono_fila, t(f"{clave}_{n}"), 26))
            capa.addStretch(1)

        botones = QDialogButtonBox(QDialogButtonBox.Ok)
        botones.accepted.connect(self.accept)
        principal = QVBoxLayout(self)
        principal.addWidget(pestanas, 1)
        principal.addWidget(botones)
        # Ancho suficiente para que se vean todas las pestañas sin flechas.
        self.resize(max(700, pestanas.tabBar().sizeHint().width() + 60), 600)

    def _pagina(self, titulo):
        """Página de pestaña desplazable con su título; devuelve (página, capa donde añadir filas)."""
        contenido = QWidget()
        capa = QVBoxLayout(contenido)
        capa.setContentsMargins(18, 14, 18, 14)
        capa.setSpacing(10)
        etiqueta = QLabel(titulo)
        f = QFont(self.fuente)
        f.setBold(True)
        f.setPointSizeF(self.fuente.pointSizeF() * 1.15)
        etiqueta.setFont(f)
        capa.addWidget(etiqueta)
        desplazar = QScrollArea()
        desplazar.setWidgetResizable(True)
        desplazar.setFrameShape(QFrame.NoFrame)
        desplazar.setWidget(contenido)
        return desplazar, capa

    def _apartado(self, titulo, nombre_icono):
        fila = QHBoxLayout()
        fila.setSpacing(10)
        dibujo = QLabel()
        dibujo.setPixmap(icono(nombre_icono).pixmap(34, 34))
        texto = QLabel(titulo)
        f = QFont(self.fuente)
        f.setBold(True)
        texto.setFont(f)
        fila.addWidget(dibujo)
        fila.addWidget(texto, 1)
        return fila

    def _fila(self, clave, texto, lado):
        fila = QHBoxLayout()
        fila.setSpacing(10)
        marca = QLabel()
        marca.setFixedWidth(lado + 4)
        marca.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        if clave:
            marca.setPixmap(icono(clave).pixmap(lado, lado))
        else:
            marca.setText("•")
        etiqueta = QLabel(texto)
        etiqueta.setWordWrap(True)
        etiqueta.setTextFormat(Qt.RichText)
        etiqueta.setOpenExternalLinks(True)
        fila.addWidget(marca)
        fila.addWidget(etiqueta, 1)
        return fila


def abrir_leeme():
    """Abre el README en el idioma activo (LEEME.txt en español); si no está, el otro."""
    carpeta = os.path.dirname(os.path.abspath(__file__))
    for nombre in (t("readme_file"), "README.txt", "LEEME.txt"):
        ruta = os.path.join(carpeta, os.path.basename(nombre))
        if os.path.isfile(ruta):
            abrir(ruta)
            return


def abrir(ruta):
    """Abre un archivo o carpeta con el programa del sistema."""
    try:
        os.startfile(ruta) if sys.platform == "win32" else subprocess.Popen(
            ["open" if sys.platform == "darwin" else "xdg-open", ruta])
    except OSError:
        pass


# ---------------------------------------------------------------- iconos
def icono(nombre):
    """Dibuja con código los iconos de color (64x64; Qt los reduce sin perder nitidez)."""
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    blanco = QColor(255, 255, 255)

    def circulo(color):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawEllipse(2, 2, 60, 60)

    def letra(texto, tam):
        f = QFont(QApplication.font())
        f.setPixelSize(tam)
        f.setBold(True)
        p.setFont(f)
        p.setPen(blanco)
        p.drawText(pix.rect(), Qt.AlignCenter, texto)

    def relleno(color=blanco):
        p.setPen(Qt.NoPen)
        p.setBrush(color)

    def triangulo(x, y, ancho, alto):   # apuntando a la derecha
        p.drawPolygon(QPolygonF([QPointF(x, y), QPointF(x + ancho, y + alto / 2), QPointF(x, y + alto)]))

    if nombre == "ok":                       # estado: verde con ✓
        circulo("#43a047")
        p.setPen(QPen(blanco, 8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPolyline(QPolygonF([QPointF(18, 33), QPointF(28, 43), QPointF(46, 22)]))
    elif nombre == "aviso":                  # estado: naranja con "!"
        circulo("#fb8c00")
        letra("!", 44)
    elif nombre == "mal":                    # estado: rojo con ✗
        circulo("#e53935")
        p.setPen(QPen(blanco, 8, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(21, 21, 43, 43)
        p.drawLine(43, 21, 21, 43)
    elif nombre == "ayuda":                  # ámbar con "?"
        circulo("#f9a825")
        letra("?", 44)
    elif nombre == "generar":                # verde con ▶
        circulo("#43a047")
        relleno()
        triangulo(24, 17, 24, 30)
    elif nombre == "detener":                # rojo con ■
        circulo("#e53935")
        relleno()
        p.drawRoundedRect(21, 21, 22, 22, 3, 3)
    elif nombre == "tab_bucle":              # naranja con dos flechas en círculo (repetir)
        circulo("#fb8c00")
        p.setPen(QPen(blanco, 7, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawArc(15, 15, 34, 34, 20 * 16, 140 * 16)
        p.drawArc(15, 15, 34, 34, 200 * 16, 140 * 16)
        relleno()
        p.drawPolygon(QPolygonF([QPointF(47, 15), QPointF(49, 28), QPointF(37, 23)]))
        p.drawPolygon(QPolygonF([QPointF(17, 49), QPointF(15, 36), QPointF(27, 41)]))
    elif nombre == "pelicula":               # marrón con tira de película
        circulo("#6d4c41")
        relleno()
        p.drawRoundedRect(14, 16, 36, 32, 4, 4)
        p.setBrush(QColor("#6d4c41"))
        for y in (19, 27, 35, 43):
            p.drawRect(17, y - 1, 4, 4)
            p.drawRect(43, y - 1, 4, 4)
        p.setBrush(QColor("#bcaaa4"))
        p.drawRect(24, 20, 16, 24)
    elif nombre == "tab_fluidez":            # turquesa con fotogramas que se van aclarando
        circulo("#00897b")
        for x, alfa in ((13, 110), (26, 180), (39, 255)):
            relleno(QColor(255, 255, 255, alfa))
            p.drawRoundedRect(x, 19, 11, 26, 3, 3)
    elif nombre == "rapido":                 # azul con un rayo (rápido)
        circulo("#1e88e5")
        relleno()
        p.drawPolygon(QPolygonF([QPointF(35, 10), QPointF(18, 36), QPointF(29, 36), QPointF(25, 54),
                                 QPointF(46, 28), QPointF(34, 28)]))
    elif nombre == "bueno":                  # morado con una estrella (mejor calidad, IA)
        circulo("#8e24aa")
        relleno()
        cx, cy, r, c = 32, 32, 19, 19 * 0.28
        p.drawPolygon(QPolygonF([QPointF(cx, cy - r), QPointF(cx + c, cy - c), QPointF(cx + r, cy),
                                 QPointF(cx + c, cy + c), QPointF(cx, cy + r), QPointF(cx - c, cy + c),
                                 QPointF(cx - r, cy), QPointF(cx - c, cy - c)]))
    elif nombre == "lenta":                  # índigo con reloj de arena
        circulo("#5e35b1")
        relleno()
        p.drawRoundedRect(19, 13, 26, 5, 2, 2)
        p.drawRoundedRect(19, 46, 26, 5, 2, 2)
        p.drawPolygon(QPolygonF([QPointF(22, 18), QPointF(42, 18), QPointF(34, 32), QPointF(42, 46),
                                 QPointF(22, 46), QPointF(30, 32)]))
        relleno(QColor("#5e35b1"))
        p.drawPolygon(QPolygonF([QPointF(26, 21), QPointF(38, 21), QPointF(32, 29)]))
    elif nombre == "tab_videos":             # rojo oscuro con pantalla y ▶
        circulo("#c62828")
        relleno()
        p.drawRoundedRect(13, 18, 38, 28, 5, 5)
        relleno(QColor("#c62828"))
        triangulo(28, 24, 12, 16)
    elif nombre == "vista":                  # gris azulado con un ojo
        circulo("#546e7a")
        ojo = QPainterPath()
        ojo.moveTo(10, 32)
        ojo.quadTo(32, 10, 54, 32)
        ojo.quadTo(32, 54, 10, 32)
        relleno()
        p.drawPath(ojo)
        relleno(QColor("#263238"))
        p.drawEllipse(QPointF(32, 32), 8, 8)
    elif nombre == "engranaje":              # gris con rueda dentada
        circulo("#757575")
        relleno()
        p.save()
        p.translate(32, 32)
        for _ in range(8):
            p.drawRoundedRect(QRectF(-4, -21, 8, 10), 2, 2)
            p.rotate(45)
        p.restore()
        p.drawEllipse(QPointF(32, 32), 14, 14)
        relleno(QColor("#757575"))
        p.drawEllipse(QPointF(32, 32), 6, 6)
    elif nombre == "chip":                   # verde azulado con una tarjeta gráfica
        circulo("#00796b")
        relleno()
        p.drawRoundedRect(12, 21, 40, 22, 4, 4)
        relleno(QColor("#00796b"))
        p.drawEllipse(QPointF(25, 32), 7, 7)
        p.drawEllipse(QPointF(40, 32), 7, 7)
        relleno()
        for x in (16, 22, 28, 34, 40, 46):
            p.drawRect(x, 43, 3, 5)
    elif nombre == "documento":              # hoja con renglones
        relleno(QColor("#eceff1"))
        p.drawRoundedRect(14, 6, 36, 52, 5, 5)
        p.setPen(QPen(QColor("#78909c"), 4, Qt.SolidLine, Qt.RoundCap))
        for y in (19, 29, 39, 49):
            p.drawLine(21, y, 43 if y < 49 else 34, y)
    elif nombre == "carpeta":                # carpeta amarilla
        relleno(QColor("#d99a1e"))
        p.drawRoundedRect(4, 12, 26, 14, 4, 4)
        p.drawRoundedRect(4, 18, 56, 38, 5, 5)
        relleno(QColor("#f6c143"))
        p.drawRoundedRect(4, 25, 56, 31, 5, 5)
    elif nombre == "descargar":              # azul con flecha hacia abajo (instalar modelos)
        circulo("#1565c0")
        p.setPen(QPen(blanco, 7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawLine(32, 14, 32, 38)
        relleno()
        p.drawPolygon(QPolygonF([QPointF(18, 34), QPointF(46, 34), QPointF(32, 50)]))
    elif nombre == "refrescar":              # verde azulado con flecha circular (volver a comprobar)
        circulo("#00897b")
        p.setPen(QPen(blanco, 7, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawArc(14, 14, 36, 36, -20 * 16, 260 * 16)
        relleno()
        p.drawPolygon(QPolygonF([QPointF(44, 13), QPointF(50, 25), QPointF(37, 24)]))
    elif nombre == "papelera":               # rojo con papelera (borrar vistas previas)
        circulo("#c62828")
        p.setPen(QPen(blanco, 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(19, 20, 45, 20)
        p.drawLine(26, 20, 28, 13)
        p.drawLine(38, 20, 36, 13)
        p.drawLine(28, 13, 36, 13)
        relleno(blanco)
        p.drawRoundedRect(22, 22, 20, 28, 3, 3)
        p.setPen(QPen(QColor("#c62828"), 3, Qt.SolidLine, Qt.RoundCap))
        for x in (28, 32, 36):
            p.drawLine(x, 27, x, 45)
    p.end()
    return QIcon(pix)
