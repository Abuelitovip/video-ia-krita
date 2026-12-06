"""Panel de Krita «Vídeo IA»: genera un vídeo a partir del lienzo con Wan 2.2 (vía el ComfyUI de AI Diffusion)."""
import os, shutil, subprocess, sys, tempfile, time

from krita import DockWidget, DockWidgetFactory, DockWidgetFactoryBase, Krita  # type: ignore
from PyQt5.QtCore import QBuffer, QEvent, QIODevice, QObject, QSize, QStandardPaths, Qt, QThread, QTimer, pyqtSignal
from PyQt5.QtGui import QCursor, QIcon, QMovie
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit,
                             QProgressBar, QSizePolicy, QSpinBox, QStyle, QToolButton, QToolTip, QVBoxLayout, QWidget)

from . import ayuda as ventana_ayuda, idiomas, nucleo
from .idiomas import t

AJUSTES = "video_ia"
RETARDO_AYUDA_MS = 600            # tiempo con el ratón encima antes de mostrar la ayuda
URL_AI_DIFFUSION = "https://github.com/Acly/krita-ai-diffusion"


# ---------------------------------------------------------------- ayuda con retardo
class AyudaRetardada(QObject):
    """Muestra el texto de ayuda solo si el ratón se queda quieto encima RETARDO_AYUDA_MS."""

    def __init__(self, padre):
        super().__init__(padre)
        self._reloj = QTimer(self, singleShot=True, interval=RETARDO_AYUDA_MS)
        self._reloj.timeout.connect(self._mostrar)
        self._widget = None

    def poner(self, widget, texto):
        widget.setProperty("ayuda", texto)
        widget.installEventFilter(self)

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t == QEvent.ToolTip:            # anula la ayuda inmediata de Qt
            return True
        if t == QEvent.Enter:
            self._widget = obj
            self._reloj.start()
        elif t in (QEvent.Leave, QEvent.MouseButtonPress, QEvent.Hide):
            self._reloj.stop()
            QToolTip.hideText()
        return False

    def _mostrar(self):
        w = self._widget
        if w is not None and w.underMouse():
            QToolTip.showText(QCursor.pos(), w.property("ayuda"), w)


def icono(nombres, reserva):
    for n in nombres:
        ic = Krita.instance().icon(n)
        if not ic.isNull() and not ic.pixmap(16, 16).isNull():
            return ic
    return QWidget().style().standardIcon(reserva)


# ---------------------------------------------------------------- trabajo en segundo plano
class Trabajo(QThread):
    aviso = pyqtSignal(str, int, int)
    listo = pyqtSignal(str, str)
    fallo = pyqtSignal(str)
    cancelado = pyqtSignal()
    comprobado = pyqtSignal(list, list)

    def __init__(self, modo, **datos):
        super().__init__()
        self.modo, self.datos, self.parar = modo, datos, False

    def run(self):
        try:
            getattr(self, "_" + self.modo)(**self.datos)
        except nucleo.Cancelado:
            self.cancelado.emit()
        except Exception as e:  # noqa: BLE001 — cualquier error se enseña en el panel
            self.fallo.emit(str(e))

    def _comprobar(self):
        c = nucleo.Comfy()
        if not c.vivo():
            raise ConnectionError("sin servidor")
        nodos, archivos = c.comprobar()
        self.comprobado.emit(nodos, nucleo.faltan_en_disco(archivos) if archivos else [])

    def _instalar(self, archivos):
        nucleo.instalar(archivos, lambda: self.parar, self.aviso.emit)
        self.listo.emit("", "")

    def _reiniciar_externo(self):
        nucleo.reiniciar_externo(nucleo.Comfy(), lambda: self.parar, self.aviso.emit)
        self.listo.emit("", "")

    def _instalar_rife(self):
        nucleo.instalar_rife(lambda: self.parar, self.aviso.emit)
        self.listo.emit("", "")

    def _generar(self, png, movimiento, fotogramas, bucle, repeticiones, pelicula, ancho, alto, mp4, fluidez="no",
                 multiplicador=2, lenta=False):
        c = nucleo.Comfy()
        tmp = tempfile.mkdtemp(prefix="video_ia_")
        try:
            rutas, seed = nucleo.generar(c, png, movimiento, tmp, fotogramas, bucle, None, ancho, alto,
                                         lambda: self.parar, self.aviso.emit,
                                         rife=multiplicador if fluidez == "rife" else 0)
            self.aviso.emit(t("prog_assembling"), -1, -1)
            gif = os.path.join(tmp_gifs(), time.strftime("vista_%Y%m%d_%H%M%S.gif"))   # nombre nuevo: el GIF anterior puede seguir abierto en el panel
            # ffmpeg monta en la carpeta temporal y luego Krita lo mueve: así funciona aunque Windows tenga
            # activado el «Acceso controlado a carpetas», que no deja a ffmpeg escribir en Vídeos/Documentos.
            provisional = os.path.join(tmp, "video.mp4")
            nucleo.montar(rutas, provisional, gif, 16, repeticiones, bucle, pelicula, fluidez=fluidez,
                          factor=multiplicador, lenta=lenta)
            try:
                shutil.move(provisional, mp4)
            except OSError:
                raise RuntimeError(t("err_save_blocked", folder=os.path.dirname(mp4)))
            self.listo.emit(mp4, gif)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- panel
class PanelVideoIA(DockWidget):
    def __init__(self):
        super().__init__()
        self.trabajo, self.ultimo_mp4, self.faltan = None, None, []
        self.ayuda = AyudaRetardada(self)
        self.carpeta = os.path.normpath(Krita.instance().readSetting(AJUSTES, "carpeta", "") or os.path.join(
            QStandardPaths.writableLocation(QStandardPaths.MoviesLocation), "GeneradosIA"))

        raiz = QWidget(self)
        v = QVBoxLayout(raiz)
        v.setContentsMargins(4, 4, 4, 4)

        # aviso de requisitos (servidor / modelos)
        fila = QHBoxLayout()
        self.aviso = QLabel(wordWrap=True, openExternalLinks=True, textFormat=Qt.RichText)
        self.aviso.setObjectName("aviso"); self.aviso.setStyleSheet("#aviso { color: #e0a040; }")
        self.b_instalar = self._boton(["download", "arrow-down", "document-import"], QStyle.SP_ArrowDown,
                                      "", self.instalar, color="descargar")
        self.b_recomprobar = self._boton(["view-refresh", "reload-preset"], QStyle.SP_BrowserReload,
                                         "", self.comprobar, color="refrescar")
        self.b_ayuda = QToolButton(autoRaise=True)
        self.b_ayuda.setIcon(ventana_ayuda.icono("ayuda"))
        self.b_ayuda.setIconSize(QSize(18, 18))
        self.b_ayuda.clicked.connect(self.mostrar_ayuda)
        fila.addWidget(self.aviso, 1)
        fila.addWidget(self.b_instalar)
        fila.addWidget(self.b_recomprobar)
        fila.addWidget(self.b_ayuda, 0, Qt.AlignRight | Qt.AlignTop)
        v.addLayout(fila)

        self.texto = QPlainTextEdit()
        self.texto.setFixedHeight(64)
        v.addWidget(self.texto)

        # fila 1: rápido, bueno, tiempo (reloj de arena), bucle
        fila = QHBoxLayout()
        self.b_ffmpeg = self._boton(["interpolation_linear", "interpolation_sharp"], QStyle.SP_MediaSeekForward,
                                    "",
                                    lambda: self._fluidez("ffmpeg"), color="rapido", texto=True)
        self.b_rife = self._boton(["interpolation_smooth", "interpolation_bezier"], QStyle.SP_MediaSkipForward,
                                  "",
                                  lambda: self._fluidez("rife"), color="bueno", texto=True)
        for b in (self.b_ffmpeg, self.b_rife):
            b.setCheckable(True)
        modo = Krita.instance().readSetting(AJUSTES, "fluidez", "no")
        self.b_ffmpeg.setChecked(modo == "ffmpeg")
        self.b_rife.setChecked(modo == "rife")
        self.l_tiempo = self._icono_label("lenta")
        self.duracion = QSpinBox(minimum=1, maximum=10, suffix=" s",
                                 value=int(Krita.instance().readSetting(AJUSTES, "segundos", "4")))
        self.duracion.valueChanged.connect(self._aviso_duracion)
        self.c_bucle = QCheckBox(checked=Krita.instance().readSetting(AJUSTES, "bucle", "1") == "1")
        self.c_bucle.setIcon(ventana_ayuda.icono("tab_bucle"))
        self.c_bucle.setIconSize(QSize(16, 16))
        fila.addWidget(self.b_ffmpeg)
        fila.addWidget(self.b_rife)
        fila.addSpacing(8)
        fila.addWidget(self.l_tiempo)
        fila.addWidget(self.duracion)
        fila.addSpacing(8)
        fila.addWidget(self.c_bucle)
        fila.addStretch(1)
        v.addLayout(fila)

        # fila 2: cámara lenta, película, cuántos fotogramas inventa RIFE
        fila = QHBoxLayout()
        self.c_lenta = QCheckBox(checked=Krita.instance().readSetting(AJUSTES, "lenta", "0") == "1")
        self.c_lenta.setIcon(ventana_ayuda.icono("lenta"))
        self.c_lenta.setIconSize(QSize(16, 16))
        self.c_peli = QCheckBox(checked=Krita.instance().readSetting(AJUSTES, "pelicula", "1") == "1")
        self.c_peli.setIcon(ventana_ayuda.icono("pelicula"))
        self.c_peli.setIconSize(QSize(16, 16))
        self.l_fotogramas = QLabel()
        self.l_fotogramas.setStyleSheet("color: gray; font-size: 11px;")
        self.multiplicador = QComboBox()
        for n in (2, 3, 4):
            self.multiplicador.addItem(f"×{n}", n)
        self.multiplicador.setCurrentIndex(
            max(0, self.multiplicador.findData(int(Krita.instance().readSetting(AJUSTES, "multiplicador", "2")))))
        fila.addWidget(self.c_lenta)
        fila.addSpacing(8)
        fila.addWidget(self.c_peli)
        fila.addSpacing(8)
        fila.addWidget(self.l_fotogramas)
        fila.addWidget(self.multiplicador)
        fila.addStretch(1)
        v.addLayout(fila)
        self.multiplicador.currentIndexChanged.connect(self._cambio_fluidez)
        self._antes_lenta = None    # multiplicador que había antes de que la cámara lenta lo subiera
        self.c_lenta.toggled.connect(self._al_cambiar_lenta)

        # fila 3: el resumen de lo que va a tardar / durar
        fila = QHBoxLayout()
        self.l_resumen = QLabel()
        self.l_resumen.setObjectName("resumen"); self.l_resumen.setStyleSheet("#resumen { font-size: 11px; color: gray; }")
        fila.addWidget(self.l_resumen, 1)
        v.addLayout(fila)

        fila = QHBoxLayout()
        self.b_generar = self._boton(["animation_play", "media-playback-start", "krita_tool_smart_patch"],
                                     QStyle.SP_MediaPlay, "", self.generar, 28, color="generar")
        self.b_detener = self._boton(["animation_stop", "media-playback-stop"], QStyle.SP_MediaStop,
                                     "", self.detener, 28, color="detener")
        self.b_detener.setEnabled(False)
        self.barra = QProgressBar(textVisible=False, maximumHeight=10)
        fila.addWidget(self.b_generar)
        fila.addWidget(self.b_detener)
        fila.addWidget(self.barra, 1)
        v.addLayout(fila)
        self.estado = QLabel("", wordWrap=True)
        self.estado.setObjectName("estado"); self.estado.setStyleSheet("#estado { font-size: 11px; }")
        self.estado.setMinimumHeight(self.estado.fontMetrics().height() * 2 + 2)   # nunca se aplasta
        v.addWidget(self.estado)

        self.vista = QLabel(alignment=Qt.AlignCenter, minimumHeight=120)
        self.vista.setObjectName("vista"); self.vista.setStyleSheet("#vista { background: rgba(0,0,0,40); border-radius: 4px; }")
        self.vista.setCursor(Qt.PointingHandCursor)
        # que el tamaño del GIF no empuje al resto: si no, aplasta las líneas de texto de arriba y abajo
        self.vista.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.vista.mousePressEvent = lambda ev: self.abrir_video()
        self.pelicula_gif, self.ultimo_gif = None, None
        v.addWidget(self.vista, 1)
        # hueco que ocupa el sitio de la vista previa cuando está oculta: así lo de arriba no se descoloca
        v.addStretch(0)
        self.v, self.i_hueco = v, v.count() - 1
        # nombre del último vídeo: queda fijo (la línea de estado se usa para el progreso)
        self.l_ultimo = QLabel()
        self.l_ultimo.setObjectName("ultimo")
        self.l_ultimo.setStyleSheet("#ultimo { font-size: 11px; color: #7ab0ff; }")
        self.l_ultimo.setCursor(Qt.PointingHandCursor)
        self.l_ultimo.mousePressEvent = lambda ev: self.abrir_video()
        self.l_ultimo.setMinimumHeight(self.l_ultimo.fontMetrics().height() + 2)
        v.addWidget(self.l_ultimo)
        ultimo = Krita.instance().readSetting(AJUSTES, "ultimo", "")
        self._poner_ultimo(ultimo if ultimo and os.path.isfile(ultimo) else None)

        fila = QHBoxLayout()
        self.b_abrir = self._boton(["document-open", "folder"], QStyle.SP_DirOpenIcon,
                                   "", self.abrir_carpeta, color="carpeta")
        self.b_cambiar = self._boton(["configure", "folder-new", "document-save-as"], QStyle.SP_FileDialogNewFolder,
                                     "", self.cambiar_carpeta, color="engranaje")
        self.l_carpeta = QLabel()
        self.l_carpeta.setObjectName("carpeta"); self.l_carpeta.setStyleSheet("#carpeta { font-size: 11px; color: gray; }")
        fila.addWidget(self.b_abrir)
        self.b_vista = self._boton(["visible", "view-preview"], QStyle.SP_DesktopIcon,
                                   "", self.alternar_vista, color="vista")
        self.b_vista.setCheckable(True)
        self.b_vista.setChecked(Krita.instance().readSetting(AJUSTES, "vista", "1") == "1")
        self.b_limpiar = self._boton(["edit-delete", "user-trash"], QStyle.SP_TrashIcon,
                                     "", self.limpiar_gifs, color="papelera")
        fila.addWidget(self.b_cambiar)
        fila.addWidget(self.l_carpeta, 1)
        fila.addWidget(self.b_vista)
        fila.addWidget(self.b_limpiar)
        v.addLayout(fila)
        self._mostrar_carpeta()
        self._mostrar_vista(self.b_vista.isChecked())

        # los botones activables se ven claramente cuando están activos, y el resto de controles
        # recibe un toque de color a juego con los iconos (checkboxes, combo, barra de progreso)
        raiz.setStyleSheet("""
            QToolButton:checked { background: rgba(90, 150, 255, 110); border-radius: 3px; }
            QCheckBox::indicator { width: 15px; height: 15px; border-radius: 3px;
                border: 1px solid rgba(140, 140, 140, 150); }
            QCheckBox::indicator:checked { background: #43a047; border-color: #43a047; }
            QCheckBox::indicator:hover { border-color: #7ab0ff; }
            QComboBox { border: 1px solid rgba(140, 140, 140, 120); border-radius: 4px; padding: 1px 4px; }
            QComboBox:focus, QComboBox:on { border-color: #8e24aa; }
            QSpinBox { border: 1px solid rgba(140, 140, 140, 120); border-radius: 4px; padding: 1px 2px; }
            QSpinBox:focus { border-color: #7ab0ff; }
            QProgressBar { background: rgba(140, 140, 140, 40); border-radius: 5px; }
            QProgressBar::chunk { background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #43a047, stop:1 #7ab0ff); border-radius: 5px; }
        """)
        self.setWidget(raiz)
        self._requisitos(None)
        self._traducir()
        idiomas.PANELES.add(self)   # para cambiar de idioma al instante desde la ayuda
        QTimer.singleShot(1500, self.comprobar)

    def _traducir(self):
        """Pone todos los textos fijos del panel en el idioma activo."""
        p = self.ayuda.poner
        self.setWindowTitle(t("app_title"))
        self.texto.setPlaceholderText(t("prompt_placeholder"))
        for w, clave in ((self.c_bucle, "chk_loop"), (self.c_peli, "chk_film"), (self.c_lenta, "chk_slow")):
            w.setText(t(clave))
        self.l_fotogramas.setText(t("lbl_multiplier"))
        self.b_ffmpeg.setText(t("lbl_fast"))
        self.b_rife.setText(t("lbl_good"))
        for w, clave in ((self.b_instalar, "tip_install_models"), (self.b_recomprobar, "tip_recheck"),
                         (self.b_ayuda, "tip_help"), (self.texto, "tip_prompt"), (self.c_bucle, "tip_loop"),
                         (self.c_peli, "tip_film"), (self.duracion, "tip_duration"), (self.l_tiempo, "tip_duration"),
                         (self.b_ffmpeg, "tip_ffmpeg"), (self.b_rife, "tip_rife"),
                         (self.l_fotogramas, "tip_multiplier"), (self.multiplicador, "tip_multiplier"),
                         (self.c_lenta, "tip_slow"),
                         (self.l_resumen, "tip_summary"), (self.b_generar, "tip_generate"),
                         (self.b_detener, "tip_stop"), (self.l_ultimo, "tip_last"),
                         (self.b_abrir, "tip_open_folder"), (self.b_cambiar, "tip_change_folder"),
                         (self.b_vista, "tip_preview"), (self.b_limpiar, "tip_clear_previews")):
            p(w, t(clave))
        self._actualizar_resumen()
        self._poner_ultimo(self.ultimo_mp4)

    def retraducir(self):
        """Tras cambiar de idioma en la ayuda: textos fijos y, si no está trabajando, el aviso y el estado."""
        self._traducir()
        if not (self.trabajo and self.trabajo.isRunning()):
            self.estado.setText("")
            self.comprobar()

    def _modo_fluidez(self):
        return "ffmpeg" if self.b_ffmpeg.isChecked() else "rife" if self.b_rife.isChecked() else "no"

    def _fluidez(self, modo):
        """Los dos botones se excluyen; se pueden dejar los dos apagados."""
        try:
            if modo == "ffmpeg" and self.b_ffmpeg.isChecked():
                self.b_rife.setChecked(False)
            if modo == "rife" and self.b_rife.isChecked():
                self.b_ffmpeg.setChecked(False)
                if not self._rife_disponible():
                    self.b_rife.setChecked(False)
        except Exception as e:  # noqa: BLE001
            self.b_rife.setChecked(False)
            self.estado.setText(t("st_rife_error", error=e))
            return
        actual = self._modo_fluidez()
        Krita.instance().writeSetting(AJUSTES, "fluidez", actual)
        self._cambio_fluidez()
        self.estado.setText(t({"no": "st_smooth_none", "ffmpeg": "st_smooth_ffmpeg", "rife": "st_smooth_rife"}[actual]))

    def _cambio_fluidez(self, *_):
        k = Krita.instance()
        k.writeSetting(AJUSTES, "multiplicador", str(self.multiplicador.currentData()))
        k.writeSetting(AJUSTES, "lenta", "1" if self.c_lenta.isChecked() else "0")
        self._actualizar_resumen()

    def _al_cambiar_lenta(self, activa):
        """A mitad de velocidad, ×2 se queda en 16 fps (se nota a saltos): se sube a ×4 para seguir a 32 fps,
        igual de fluido que sin cámara lenta. Al quitarla vuelve a lo que había."""
        if activa and self.multiplicador.currentData() == 2:
            self._antes_lenta = 2
            self.multiplicador.setCurrentIndex(self.multiplicador.findData(4))
            if self._modo_fluidez() == "rife":
                self.estado.setText(t("st_slow_rife4"))
        elif not activa and self._antes_lenta and self.multiplicador.currentData() == 4:
            self.multiplicador.setCurrentIndex(self.multiplicador.findData(self._antes_lenta))
        if not activa:
            self._antes_lenta = None
        self._cambio_fluidez()

    def _plan(self):
        """(fotogramas a generar, factor, fps final, segundos generados) según los controles."""
        modo = self._modo_fluidez()
        lenta = self.c_lenta.isChecked() and modo != "no"
        seg = self.duracion.value()
        factor = 1 if modo == "no" else 2 if modo == "ffmpeg" else self.multiplicador.currentData()
        generados = seg / 2 if lenta else seg
        return int(16 * generados) + 1, factor, 16 * factor // (2 if lenta else 1), generados

    def _actualizar_resumen(self):
        modo = self._modo_fluidez()
        ocupado = bool(self.trabajo and self.trabajo.isRunning())
        self.multiplicador.setEnabled(modo == "rife" and not ocupado)
        self.c_lenta.setEnabled(modo != "no" and not ocupado)
        _, factor, fps, generados = self._plan()
        g = f"{generados:g}".replace(".", t("decimal_point"))
        lenta = t("summary_half_speed") if generados != self.duracion.value() else ""
        self.l_resumen.setText(t("summary", gen=g, secs=self.duracion.value(), fps=fps, slow=lenta))

    def _rife_disponible(self):
        estado = nucleo.rife_estado(comfy=nucleo.Comfy())
        if estado == "listo":
            return True
        if estado == "sin_servidor_local":
            QMessageBox.information(self, t("app_title"), t("msg_rife_needs_local"))
        elif estado == "reiniciar":
            self._aviso_reinicio()
        elif not (self.trabajo and self.trabajo.isRunning()):
            r = QMessageBox.question(self, t("dlg_install_rife_title"),
                                     t("dlg_install_rife", model=nucleo.RIFE_CKPT[0],
                                       mb=f"{nucleo.RIFE_CKPT[2] / 1e6:.0f}"))
            if r == QMessageBox.Yes:
                self._lanzar(Trabajo("instalar_rife"))
        return False

    def _aviso_reinicio(self):
        r = QMessageBox.question(self, t("app_title"), t("dlg_restart_server"))
        if r == QMessageBox.Yes:
            self.reiniciar_servidor()

    def _ai_diffusion(self):
        """Devuelve (root, ...) si el servidor lo gestiona AI Diffusion y está en marcha; si no, None."""
        try:
            from ai_diffusion.model.root import root  # type: ignore
            from ai_diffusion.backend.server import ServerState  # type: ignore
            if root.server.state is ServerState.running:
                return root
        except Exception:  # noqa: BLE001 — sin AI Diffusion o versión distinta: se trata como externo
            pass
        return None

    def reiniciar_servidor(self):
        if self.trabajo and self.trabajo.isRunning():
            return
        root = self._ai_diffusion()
        if root is None:   # servidor arrancado aparte: se reinicia con ComfyUI-Manager
            self._lanzar(Trabajo("reiniciar_externo"))
            return
        try:
            from ai_diffusion import eventloop  # type: ignore
            eventloop.run(self._reinicio_ai(root))
        except Exception as e:  # noqa: BLE001
            self.estado.setText(t("st_restart_failed", error=e))

    async def _reinicio_ai(self, root):
        from ai_diffusion.backend.comfy_client import ComfyClient  # type: ignore
        from ai_diffusion.model.connection import ConnectionState  # type: ignore
        self._ocupado(True)
        self.barra.setRange(0, 0)
        try:
            self.estado.setText(t("st_restarting_ai"))
            if root.connection.state is ConnectionState.connected:
                await root.connection.disconnect()
            await root.server.stop()
            url = await root.server.start()
            self.estado.setText(t("st_server_connecting"))
            await root.connection._connect(ComfyClient(url))
            self._tras_reinicio()
        except Exception as e:  # noqa: BLE001
            self.estado.setText(t("st_restart_failed", error=e))
        finally:
            self._ocupado(False)

    def _tras_reinicio(self):
        if nucleo.rife_estado(comfy=nucleo.Comfy()) == "listo":
            self.b_ffmpeg.setChecked(False)
            self.b_rife.setChecked(True)
            Krita.instance().writeSetting(AJUSTES, "fluidez", "rife")
            self._actualizar_resumen()
            self.estado.setText(t("st_restarted_rife"))
        else:
            self.estado.setText(t("st_restarted"))
        self.comprobar()

    def _aviso_duracion(self, _=None):
        self._actualizar_resumen()
        if self.trabajo and self.trabajo.isRunning():
            return
        seg = self._plan()[3]   # lo que cuesta son los segundos que genera Wan
        self.estado.setText(t("st_long_warning", minutes=f"{2 ** ((seg - 5) / 2.5) * 6:.0f}") if seg > 5 else "")

    # --- utilidades de interfaz
    def _boton(self, nombres, reserva, ayuda, accion, tam=22, color=None, texto=False):
        b = QToolButton()
        b.setIcon(ventana_ayuda.icono(color) if color else icono(nombres, reserva))
        b.setIconSize(QSize(tam - 4, tam - 4))
        b.setAutoRaise(True)
        if texto:
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        b.clicked.connect(accion)
        self.ayuda.poner(b, ayuda)
        return b

    def _icono_label(self, nombre, tam=16):
        l = QLabel()
        l.setPixmap(ventana_ayuda.icono(nombre).pixmap(tam, tam))
        return l

    def _mostrar_carpeta(self):
        txt = self.carpeta
        self.l_carpeta.setText(txt if len(txt) < 34 else "…" + txt[-33:])
        self.ayuda.poner(self.l_carpeta, txt)

    def _ocupado(self, si):
        self.b_generar.setEnabled(not si and not self.faltan)
        self.b_instalar.setEnabled(not si)
        self.b_recomprobar.setEnabled(not si)
        self.b_rife.setEnabled(not si)
        self.b_ffmpeg.setEnabled(not si)
        self.b_detener.setEnabled(si)
        self.multiplicador.setEnabled(not si and self._modo_fluidez() == "rife")
        self.c_lenta.setEnabled(not si and self._modo_fluidez() != "no")
        if not si:
            self.barra.setRange(0, 1)
            self.barra.setValue(0)

    def _requisitos(self, texto, instalar=False):
        self.aviso.setVisible(bool(texto))
        self.aviso.setText(texto or "")
        self.b_instalar.setVisible(instalar)
        self.b_recomprobar.setVisible(bool(texto))
        self.b_generar.setEnabled(not texto)

    # --- comprobación de servidor y modelos
    def comprobar(self):
        if self.trabajo and self.trabajo.isRunning():
            return
        self.estado.setText(t("st_checking"))
        self.trabajo = Trabajo("comprobar")
        self.trabajo.comprobado.connect(self._comprobado)
        self.trabajo.fallo.connect(self._sin_servidor)
        self.trabajo.start()

    def _sin_servidor(self, _):
        self.faltan = ["servidor"]
        hay_plugin = os.path.isdir(os.path.join(os.path.dirname(os.path.dirname(__file__)), "ai_diffusion"))
        if hay_plugin:
            msg = t("req_no_server", url=nucleo.config_ai()[1])
        else:
            msg = t("req_no_plugin", link=URL_AI_DIFFUSION)
        self._requisitos(msg)
        self.estado.setText("")

    def _comprobado(self, nodos, archivos):
        self.faltan = nodos + archivos
        self.estado.setText("")
        if nodos:
            self._requisitos(t("req_missing_nodes", nodes=", ".join(nodos)))
        elif archivos:
            gb = sum(a[5] for a in archivos) / 1e9
            self.faltan_archivos = archivos
            self._requisitos(t("req_missing_models", count=len(archivos), gb=f"{gb:.1f}"), instalar=True)
        else:
            self._requisitos(None)
            self.estado.setText(t("st_ready"))

    def instalar(self):
        archivos = getattr(self, "faltan_archivos", [])
        if not archivos:
            return
        base = nucleo.carpeta_servidor()
        if not base:
            QMessageBox.warning(self, t("app_title"), t("msg_no_server_folder"))
            return
        lineas = "\n".join(t("dlg_install_models_line", name=a[0], gb=f"{a[5] / 1e9:.2f}",
                             source=a[4].split('/resolve')[0], folder=a[1]) for a in archivos)
        total = sum(a[5] for a in archivos) / 1e9
        r = QMessageBox.question(self, t("dlg_install_models_title"),
                                 t("dlg_install_models", count=len(archivos), gb=f"{total:.1f}",
                                   folder=os.path.join(base, "models"), lines=lineas))
        if r != QMessageBox.Yes:
            return
        self._lanzar(Trabajo("instalar", archivos=archivos))

    # --- generación
    def _lienzo(self, ancho_max=None):
        doc = Krita.instance().activeDocument()
        if doc is None:
            raise RuntimeError(t("err_no_document"))
        x, y, w, h = 0, 0, doc.width(), doc.height()
        sel = doc.selection()
        if sel is not None and sel.width() > 8 and sel.height() > 8:
            x, y, w, h = sel.x(), sel.y(), sel.width(), sel.height()
        ancho, alto = nucleo.medidas(w, h)
        img = doc.projection(x, y, w, h) if hasattr(doc, "projection") else doc.thumbnail(w, h)
        img = img.scaled(ancho, alto, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        buffer = QBuffer()
        buffer.open(QIODevice.WriteOnly)
        if not img.save(buffer, "PNG"):
            raise RuntimeError(t("err_save_canvas"))
        png = bytes(buffer.data())   # bytes en memoria: el lienzo no toca disco
        return png, ancho, alto

    def generar(self):
        movimiento = self.texto.toPlainText().strip()
        if not movimiento:
            self.estado.setText(t("st_write_prompt"))
            return
        try:
            png, ancho, alto = self._lienzo()
            os.makedirs(self.carpeta, exist_ok=True)
        except Exception as e:  # noqa: BLE001
            self.estado.setText(str(e))
            return
        k = Krita.instance()
        k.writeSetting(AJUSTES, "bucle", "1" if self.c_bucle.isChecked() else "0")
        k.writeSetting(AJUSTES, "pelicula", "1" if self.c_peli.isChecked() else "0")
        k.writeSetting(AJUSTES, "segundos", str(self.duracion.value()))
        fluidez = self._modo_fluidez()
        if fluidez == "rife" and nucleo.rife_estado(comfy=nucleo.Comfy()) != "listo":
            self.b_rife.setChecked(False)
            self._rife_disponible()
            return
        mp4 = os.path.join(self.carpeta, time.strftime("video_%Y%m%d_%H%M%S.mp4"))
        fotogramas = self._plan()[0]
        self._lanzar(Trabajo("generar", png=png, movimiento=movimiento, fotogramas=fotogramas,
                             bucle=self.c_bucle.isChecked(), repeticiones=1,
                             pelicula=self.c_peli.isChecked(), ancho=ancho, alto=alto, mp4=mp4,
                             fluidez=fluidez, multiplicador=self.multiplicador.currentData(),
                             lenta=self.c_lenta.isChecked() and fluidez != "no"))
        self.estado.setText(t("st_starting", width=ancho, height=alto))

    def _lanzar(self, trabajo):
        self.trabajo = trabajo
        self.t0 = time.time()
        trabajo.aviso.connect(self._aviso)
        trabajo.listo.connect(self._listo)
        trabajo.fallo.connect(self._fallo)
        trabajo.cancelado.connect(self._cancelado)
        self._ocupado(True)
        self.barra.setRange(0, 0)
        trabajo.start()

    def detener(self):
        if self.trabajo and self.trabajo.isRunning():
            self.trabajo.parar = True
            if self.trabajo.modo == "generar":
                nucleo.Comfy().detener()
            self.estado.setText(t("st_stopping"))

    def _aviso(self, texto, valor, maximo):
        self.estado.setText(texto)
        if maximo > 0:
            self.barra.setRange(0, maximo)
            self.barra.setValue(valor)
        elif maximo < 0:
            self.barra.setRange(0, 0)

    def _listo(self, mp4, gif):
        self._ocupado(False)
        minutos = int(time.time() - self.t0)
        if self.trabajo.modo == "instalar":
            self.estado.setText(t("st_models_installed"))
            self.comprobar()
            return
        if self.trabajo.modo == "reiniciar_externo":
            self._tras_reinicio()
            return
        if self.trabajo.modo == "instalar_rife":
            self.estado.setText(t("st_rife_installed"))
            self._aviso_reinicio()
            return
        self._poner_ultimo(mp4)
        Krita.instance().writeSetting(AJUSTES, "ultimo", mp4)
        self.estado.setText(t("st_saved", name=os.path.basename(mp4), time=f"{minutos // 60}:{minutos % 60:02d}"))
        self.ultimo_gif = gif
        if self.vista.isVisible():
            self._cargar_gif()

    def _poner_ultimo(self, mp4):
        self.ultimo_mp4 = mp4
        self.l_ultimo.setVisible(bool(mp4))
        self.l_ultimo.setText(t("last_video", name=os.path.basename(mp4)) if mp4 else "")

    def _cargar_gif(self):
        gif = self.ultimo_gif
        if not gif or not os.path.isfile(gif):
            return
        if self.pelicula_gif:
            self.pelicula_gif.stop()
        self.pelicula_gif = QMovie(gif)
        self.pelicula_gif.setCacheMode(QMovie.CacheAll)
        self.pelicula_gif.jumpToFrame(0)
        tam = self.pelicula_gif.currentImage().size()
        if tam.width() > 0:   # cabe entero en el recuadro, sin recortar
            k = min((self.vista.width() - 8) / tam.width(), (self.vista.height() - 8) / tam.height())
            self.pelicula_gif.setScaledSize(QSize(max(40, int(tam.width() * k)), max(24, int(tam.height() * k))))
        self.vista.setMovie(self.pelicula_gif)
        self.pelicula_gif.start()

    def _fallo(self, msg):
        self._ocupado(False)
        self.estado.setText(t("st_error", error=msg))

    def _cancelado(self):
        self._ocupado(False)
        self.estado.setText(t("st_stopped") + (t("st_download_resume") if self.trabajo.modo == "instalar" else ""))

    def _mostrar_vista(self, visible):
        self.vista.setVisible(visible)
        self.v.setStretch(self.i_hueco, 0 if visible else 1)

    def alternar_vista(self):
        visible = self.b_vista.isChecked()
        Krita.instance().writeSetting(AJUSTES, "vista", "1" if visible else "0")
        self._mostrar_vista(visible)
        if visible:
            QTimer.singleShot(50, self._cargar_gif)   # tras mostrarse, para conocer el tamaño del recuadro
        elif self.pelicula_gif:
            self.pelicula_gif.stop()

    # --- carpeta y vídeo
    def abrir_video(self):
        if self.ultimo_mp4 and os.path.isfile(self.ultimo_mp4):
            os.startfile(self.ultimo_mp4) if sys.platform == "win32" else subprocess.Popen(["xdg-open", self.ultimo_mp4])

    def mostrar_ayuda(self):
        try:
            dialogo = ventana_ayuda.DialogoAyuda(self)
            dialogo.exec_()
            if dialogo.reabrir:   # se cerró para cambiar de idioma: se vuelve a abrir ya traducida
                QTimer.singleShot(0, self.mostrar_ayuda)
        except Exception as e:  # noqa: BLE001 — si la ayuda fallara, al menos queda el LEEME
            self.estado.setText(t("st_help_failed", error=e))
            ventana_ayuda.abrir_leeme()

    def abrir_carpeta(self):
        os.makedirs(self.carpeta, exist_ok=True)
        if sys.platform == "win32":
            if self.ultimo_mp4 and os.path.isfile(self.ultimo_mp4):
                subprocess.Popen(["explorer", "/select,", os.path.normpath(self.ultimo_mp4)])
            else:
                os.startfile(self.carpeta)
        else:
            subprocess.Popen(["xdg-open", self.carpeta])

    def limpiar_gifs(self):
        if self.pelicula_gif:
            self.pelicula_gif.stop()
            self.vista.setMovie(None)
            self.pelicula_gif = None
        self.ultimo_gif = None
        borrados, fallidos = 0, 0
        for f in os.listdir(tmp_gifs()):
            if f.lower().endswith(".gif"):
                try:
                    os.remove(os.path.join(tmp_gifs(), f))
                    borrados += 1
                except OSError:
                    fallidos += 1
        # también las imágenes sueltas que haya en la raíz de Temp (de este plugin u otros):
        # solo archivos directos de la carpeta, nunca dentro de subcarpetas de otros programas
        raiz = tempfile.gettempdir()
        for f in os.listdir(raiz):
            ruta = os.path.join(raiz, f)
            if os.path.isfile(ruta) and f.lower().endswith((".png", ".jpg", ".jpeg")):
                try:
                    os.remove(ruta)
                    borrados += 1
                except OSError:
                    fallidos += 1
        self.estado.setText(t("st_previews_cleared", n=borrados) if not fallidos
                            else t("st_previews_cleared_some", n=borrados, fallidos=fallidos))

    def cambiar_carpeta(self):
        nueva = QFileDialog.getExistingDirectory(self, t("dlg_choose_folder"), self.carpeta)
        if nueva:
            self.carpeta = os.path.normpath(nueva)
            Krita.instance().writeSetting(AJUSTES, "carpeta", self.carpeta)
            self._mostrar_carpeta()
        self._mostrar_vista(self.b_vista.isChecked())

    def canvasChanged(self, canvas):
        pass


def registrar():
    Krita.instance().addDockWidgetFactory(
        DockWidgetFactory("videoIA", DockWidgetFactoryBase.DockRight, PanelVideoIA))


def tmp_gifs():
    """Carpeta temporal de vistas previas; borra las de más de un día."""
    carpeta = os.path.join(tempfile.gettempdir(), "video_ia_vistas")
    os.makedirs(carpeta, exist_ok=True)
    for f in os.listdir(carpeta):
        ruta = os.path.join(carpeta, f)
        try:
            if time.time() - os.path.getmtime(ruta) > 86400:
                os.remove(ruta)
        except OSError:
            pass
    return carpeta
