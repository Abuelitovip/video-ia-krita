"""Motor del plugin Vídeo IA: habla con el ComfyUI de AI Diffusion (Wan 2.2 imagen -> vídeo).

Solo usa la biblioteca estándar de Python, así que funciona dentro de Krita y fuera de él.
"""
import base64, json, os, random, socket, struct, subprocess, sys, threading, time, urllib.error, urllib.parse, urllib.request, uuid

try:
    from .idiomas import idioma, t as tr
except ImportError:   # fuera de Krita (el instalador importa este archivo suelto)
    from idiomas import idioma, t as tr

# ---------------------------------------------------------------- modelos necesarios
HF = "https://huggingface.co/"
REPACK = HF + "Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/"
GGUF = HF + "QuantStack/Wan2.2-I2V-A14B-GGUF/resolve/main/"
# (archivo, carpeta dentro de models, nodo que lo usa, campo del nodo, url, bytes)
ARCHIVOS = [
    ("Wan2.2-I2V-A14B-HighNoise-Q4_K_S.gguf", "unet", "UnetLoaderGGUF", "unet_name",
     GGUF + "HighNoise/Wan2.2-I2V-A14B-HighNoise-Q4_K_S.gguf", 8748151296),
    ("Wan2.2-I2V-A14B-LowNoise-Q4_K_S.gguf", "unet", "UnetLoaderGGUF", "unet_name",
     GGUF + "LowNoise/Wan2.2-I2V-A14B-LowNoise-Q4_K_S.gguf", 8748151296),
    ("wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors", "loras", "LoraLoaderModelOnly", "lora_name",
     REPACK + "loras/wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors", 1226977424),
    ("wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors", "loras", "LoraLoaderModelOnly", "lora_name",
     REPACK + "loras/wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors", 1226977424),
    ("umt5-xxl-encoder-Q4_K_M.gguf", "text_encoders", "CLIPLoaderGGUF", "clip_name",
     HF + "city96/umt5-xxl-encoder-gguf/resolve/main/umt5-xxl-encoder-Q4_K_M.gguf", 3655145312),
    ("wan_2.1_vae.safetensors", "vae", "VAELoader", "vae_name",
     REPACK + "vae/wan_2.1_vae.safetensors", 253815318),
]
MODELOS = {}   # nodo -> (campo, [archivos], carpeta)  (vista resumida de ARCHIVOS)
for _a, _c, _n, _f, _u, _b in ARCHIVOS:
    MODELOS.setdefault(_n, (_f, [], "models/" + _c))[1].append(_a)
NODOS = ["UnetLoaderGGUF", "CLIPLoaderGGUF", "LoraLoaderModelOnly", "ModelSamplingSD3", "KSamplerAdvanced",
         "WanImageToVideo", "WanFirstLastFrameToVideo", "VAEDecode", "SaveImage", "LoadImage"]

COMUN = ("static tripod camera, keep exact appearance of the reference image, "
         "consistent faces, no deformation, no morphing")
NEG = "camera shake, morphing, deformed, distorted face, extra limbs, flicker, text, watermark"
VUELTA = ", then smoothly returns to exactly the same starting pose, seamless loop, the last frame matches the first"
SIN_VENTANA = 0x08000000 if sys.platform == "win32" else 0   # que no salten consolas negras


def entorno_limpio():
    """Krita define PYTHONHOME/PYTHONPATH para su Python interno: el Python del servidor no debe heredarlos."""
    return {k: v for k, v in os.environ.items() if not k.upper().startswith("PYTHON")}


def config_ai():
    """(carpeta del servidor, dirección) tal como los tiene configurados AI Diffusion en ESTE PC."""
    ruta = url = None
    try:   # dentro de Krita: se pregunta al propio plugin AI Diffusion
        from ai_diffusion.settings import settings as ajustes  # type: ignore
        ruta, url = ajustes.server_path, ajustes.server_url
        try:
            from ai_diffusion.model.root import root  # type: ignore
            if root.server.state.name == "running" and root.server.url:
                url = root.server.url   # el servidor que gestiona AI Diffusion puede usar otro puerto
        except Exception:
            pass
    except Exception:   # fuera de Krita: su archivo de ajustes
        try:
            with open(os.path.join(os.environ.get("APPDATA", ""), "krita", "ai_diffusion", "settings.json"),
                      encoding="utf-8") as fh:
                datos = json.load(fh)
            ruta, url = datos.get("server_path"), datos.get("server_url")
        except Exception:
            pass
    if not ruta:   # valor por defecto de AI Diffusion
        ruta = os.path.join(os.environ.get("APPDATA", ""), "krita", "ai_diffusion", "server")
    return ruta, url or "127.0.0.1:8188"


class Cancelado(Exception):
    pass


class Comfy:
    def __init__(self, url=None):
        url = url or config_ai()[1]
        self.url = url if url.startswith("http") else "http://" + url
        self.cliente = uuid.uuid4().hex

    # --- HTTP
    def pedir(self, ruta, datos=None, crudo=False, timeout=30):
        cab = {"Content-Type": "application/json"} if datos is not None else {}
        req = urllib.request.Request(self.url + ruta, data=json.dumps(datos).encode() if datos is not None else None,
                                     headers=cab)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                cuerpo = r.read()
        except urllib.error.HTTPError as e:   # ComfyUI explica en el cuerpo qué nodo falla
            try:
                d = json.loads(e.read())
                fallos = [f"{v.get('class_type')}: {x.get('details') or x.get('message')}"
                          for v in d.get("node_errors", {}).values() for x in v.get("errors", [])]
                detalle = "; ".join(fallos) or d.get("error", {}).get("message", "")
            except Exception:
                detalle = ""
            raise RuntimeError(tr("err_comfy_rejected", code=e.code, detail=detalle).strip()) from None
        return cuerpo if crudo else json.loads(cuerpo or b"{}")

    def vivo(self):
        try:
            self.pedir("/system_stats", timeout=3)
            return True
        except Exception:
            return False

    def comprobar(self):
        """Devuelve (nodos_que_faltan, archivos_que_faltan). archivos = filas de ARCHIVOS."""
        info = self.pedir("/object_info", timeout=60)
        nodos = [n for n in NODOS if n not in info]
        archivos = []
        for fila in ARCHIVOS:
            nombre, _, nodo, campo = fila[:4]
            if nodo in info:
                disponibles = info[nodo]["input"]["required"][campo][0]
                if nombre in disponibles:
                    continue
            archivos.append(fila)
        return nodos, archivos

    def subir_imagen(self, datos, nombre="lienzo.png"):
        """`datos` son los bytes PNG en memoria: el lienzo no pasa por ningún archivo temporal."""
        limite = uuid.uuid4().hex
        cuerpo = (f"--{limite}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{nombre}\"\r\n"
                  f"Content-Type: image/png\r\n\r\n").encode() + datos + \
                 (f"\r\n--{limite}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue"
                  f"\r\n--{limite}--\r\n").encode()
        req = urllib.request.Request(self.url + "/upload/image", data=cuerpo,
                                     headers={"Content-Type": f"multipart/form-data; boundary={limite}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())["name"]

    def encolar(self, flujo):
        return self.pedir("/prompt", {"prompt": flujo, "client_id": self.cliente})["prompt_id"]

    def detener(self, prompt_id=None):
        try:
            if prompt_id:
                self.pedir("/queue", {"delete": [prompt_id]})
            self.pedir("/interrupt", {})
        except Exception:
            pass

    def descargar(self, img, destino):
        q = urllib.parse.urlencode({"filename": img["filename"], "subfolder": img["subfolder"], "type": img["type"]})
        with open(destino, "wb") as fh:
            fh.write(self.pedir("/view?" + q, crudo=True, timeout=60))

    # --- WebSocket mínimo, solo para leer el progreso
    def escuchar(self, alto, hora_limite=None):
        """Generador de mensajes JSON del servidor. `alto()` devuelve True para cortar."""
        u = urllib.parse.urlparse(self.url)
        s = socket.create_connection((u.hostname, u.port or 80), timeout=5)
        clave = base64.b64encode(os.urandom(16)).decode()
        s.sendall((f"GET /ws?clientId={self.cliente} HTTP/1.1\r\nHost: {u.netloc}\r\nUpgrade: websocket\r\n"
                   f"Connection: Upgrade\r\nSec-WebSocket-Key: {clave}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        cab = b""
        while b"\r\n\r\n" not in cab:
            trozo = s.recv(1024)
            if not trozo:
                raise ConnectionError("websocket cerrado")
            cab += trozo
        resto = cab.split(b"\r\n\r\n", 1)[1]
        s.settimeout(1.0)

        def leer(n):
            nonlocal resto
            while len(resto) < n:
                if alto():
                    raise Cancelado()
                try:
                    trozo = s.recv(65536)
                except socket.timeout:
                    continue
                if not trozo:
                    raise ConnectionError("websocket cerrado")
                resto += trozo
            dato, resto = resto[:n], resto[n:]
            return dato

        try:
            while True:
                b1, b2 = leer(2)
                op, largo = b1 & 0x0F, b2 & 0x7F
                if largo == 126:
                    largo = struct.unpack(">H", leer(2))[0]
                elif largo == 127:
                    largo = struct.unpack(">Q", leer(8))[0]
                carga = leer(largo)
                if op == 1:
                    yield json.loads(carga.decode("utf-8", "replace"))
                elif op == 8:
                    return
                elif op == 9:   # ping -> pong (enmascarado, como exige el protocolo al cliente)
                    m = os.urandom(4)
                    s.sendall(bytes([0x8A, 0x80 | len(carga)]) + m + bytes(c ^ m[i % 4] for i, c in enumerate(carga)))
        finally:
            s.close()


def flujo_wan(imagen, texto, seed, ancho, alto, fotogramas, bucle, rife=0):
    """Wan 2.2 14B en GGUF + LoRA LightX2V de 4 pasos (2 con ruido alto, 2 con ruido bajo).
    rife: 0 = sin RIFE; 2, 3 o 4 = multiplica los fotogramas (inventa 1, 2 o 3 entre cada dos)."""
    rife = 2 if rife is True else int(rife or 0)
    h, l = MODELOS["UnetLoaderGGUF"][1]
    lh, ll = MODELOS["LoraLoaderModelOnly"][1]
    comun = {"positive": ["8", 0], "negative": ["9", 0], "vae": ["10", 0], "start_image": ["11", 0],
             "width": ancho, "height": alto, "length": fotogramas, "batch_size": 1}
    video = ({"class_type": "WanFirstLastFrameToVideo", "inputs": {**comun, "end_image": ["11", 0]}} if bucle else
             {"class_type": "WanImageToVideo", "inputs": comun})
    muestreo = {"positive": ["12", 0], "negative": ["12", 1], "noise_seed": seed, "steps": 4, "cfg": 1.0,
                "sampler_name": "euler", "scheduler": "simple"}
    return {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": h}},
        "2": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": l}},
        "3": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": lh, "strength_model": 1.0}},
        "4": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["2", 0], "lora_name": ll, "strength_model": 1.0}},
        "5": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["3", 0], "shift": 5.0}},
        "6": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["4", 0], "shift": 5.0}},
        "7": {"class_type": "CLIPLoaderGGUF", "inputs": {"clip_name": MODELOS["CLIPLoaderGGUF"][1][0], "type": "wan"}},
        "8": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["7", 0], "text": texto}},
        "9": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["7", 0], "text": NEG}},
        "10": {"class_type": "VAELoader", "inputs": {"vae_name": MODELOS["VAELoader"][1][0]}},
        "11": {"class_type": "LoadImage", "inputs": {"image": imagen}},
        "12": video,
        "13": {"class_type": "KSamplerAdvanced", "inputs": {**muestreo, "model": ["5", 0], "latent_image": ["12", 2],
               "add_noise": "enable", "start_at_step": 0, "end_at_step": 2, "return_with_leftover_noise": "enable"}},
        "14": {"class_type": "KSamplerAdvanced", "inputs": {**muestreo, "model": ["6", 0], "latent_image": ["13", 0],
               "add_noise": "disable", "start_at_step": 2, "end_at_step": 10000, "return_with_leftover_noise": "disable"}},
        "15": {"class_type": "VAEDecode", "inputs": {"samples": ["14", 0], "vae": ["10", 0]}},
        "16": {"class_type": "SaveImage", "inputs": {"images": ["17", 0] if rife else ["15", 0],
                                                      "filename_prefix": "video_ia/f"}},
        **({"17": {"class_type": RIFE_NODO, "inputs": {   # N fotogramas -> (N-1)*multiplier+1
            "frames": ["15", 0], "ckpt_name": RIFE_CKPT[0], "clear_cache_after_n_frames": 10, "multiplier": rife,
            "fast_mode": True, "ensemble": True, "scale_factor": 1.0,
            # versiones nuevas del nodo los exigen; las antiguas los ignoran
            "dtype": "float32", "torch_compile": False, "batch_size": 1}}} if rife else {}),
    }


def medidas(ancho_doc, alto_doc, area=832 * 480):
    """Tamaño de vídeo con la proporción del lienzo, ~480p y múltiplo de 16."""
    prop = ancho_doc / max(alto_doc, 1)
    w = (area * prop) ** 0.5
    w = max(256, min(1280, int(round(w / 16)) * 16))
    h = max(256, min(1280, int(round(w / prop / 16)) * 16))
    return w, h


# ---------------------------------------------------------------- porcentaje de las fases sin progreso
# ComfyUI solo informa del avance en los pasos de muestreo. Para lo demás, el plugin cronometra cada fase y la vez
# siguiente enseña un porcentaje estimado que se va afinando solo. En las cargas largas usa además las líneas del
# registro de ComfyUI como hitos reales (archivo leído, diccionario creado...): al aparecer, el porcentaje salta a
# su sitio. La RAM no sirve: medida en un 4070 de 8 GB con 32 GB de RAM, sube y baja sin relación con el avance.
FASES = {"7": "Cargando textos", "8": "Preparando textos", "9": "Preparando textos", "10": "Cargando VAE",
         "1": "Cargando modelo", "2": "Cargando modelo", "3": "Cargando modelo", "4": "Cargando modelo",
         "5": "Cargando modelo", "6": "Cargando modelo", "11": "Cargando imagen", "12": "Preparando vídeo",
         "13": "Generando (ruido alto)", "14": "Generando (ruido bajo)", "15": "Decodificando vídeo",
         "17": "Suavizando con RIFE", "16": "Guardando"}
CON_PROGRESO = {"13", "14"}                       # estas sí envían progreso real (los pasos)
PREVISION_INICIAL = {"Cargando textos": 60, "Cargando modelo": 30, "Decodificando vídeo": 0.6,
                     "Suavizando con RIFE": 0.12, "Cargando modelo de vídeo": 35}   # s (o s por fotograma)
POR_FOTOGRAMA = {"Decodificando vídeo", "Suavizando con RIFE"}
# Tramos de la carga de textos (solo cuando el nodo 7 se ejecuta de verdad): (línea del registro que lo abre,
# nombre, segundos previstos la primera vez). Medido: 42-72 s, 19-69 s, 24-42 s, 4-9 s.
TRAMOS_TEXTO = [(None, "leyendo archivo", 55), ("recreate sentencepiece", "creando diccionario", 45),
                ("Dequantizing", "desempaquetando", 35), ("Requested to load WanTEModel", "pasando a la gráfica", 7)]
# Durante los pasos, ComfyUI carga cada modelo de vídeo sin avisar (20-45 s con el panel en «Paso n/4» quieto).
# Los nombres de arriba son también las claves de tiempos.json: no se traducen. Para enseñarlos se usan estos
# identificadores de los archivos de idioma.
VER_FASE = {"Cargando textos": "phase_loading_text", "Preparando textos": "phase_preparing_text",
            "Cargando VAE": "phase_loading_vae", "Cargando modelo": "phase_loading_model",
            "Cargando imagen": "phase_loading_image", "Preparando vídeo": "phase_preparing_video",
            "Generando (ruido alto)": "phase_generating_high", "Generando (ruido bajo)": "phase_generating_low",
            "Decodificando vídeo": "phase_decoding", "Suavizando con RIFE": "phase_rife", "Guardando": "phase_saving",
            "Cargando modelo de vídeo": "phase_loading_video_model"}
VER_TRAMO = {"leyendo archivo": "stage_reading", "creando diccionario": "stage_dictionary",
             "desempaquetando": "stage_unpacking", "pasando a la gráfica": "stage_to_gpu"}


def ver(nombre, mapa=VER_FASE):
    """Nombre interno de una fase (o tramo) en el idioma del usuario."""
    return tr(mapa[nombre]) if nombre in mapa else nombre


CARGA_MODELO = ("Requested to load WAN", ("loaded partially", "loaded completely"))
TIEMPOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tiempos.json")


class Cronometro:
    """Mide cuánto tarda cada fase y enseña el porcentaje de la que está en curso."""

    def __init__(self, avisar, fotogramas, rife, comfy=None):
        self.avisar, self.comfy, self.t0 = avisar, comfy, time.time()
        self.unidades = {"Decodificando vídeo": fotogramas, "Suavizando con RIFE": fotogramas * max(rife, 1)}
        try:
            with open(TIEMPOS, encoding="utf-8") as fh:
                self.tiempos = json.load(fh)
        except (OSError, ValueError):
            self.tiempos = {}
        self.cerrojo = threading.RLock()
        self.fase = self.clave = None
        self.inicio, self.prevista, self.pct = 0.0, 0.0, 0
        self.tramo, self.tramo_inicio = None, 0.0     # tramo de la carga de textos
        self.carga = None                             # (inicio) mientras carga un modelo de vídeo
        self.visto = self._ultima_linea()             # solo cuentan las líneas nuevas del registro
        self._fin = threading.Event()
        threading.Thread(target=self._reloj, daemon=True).start()

    # --- registro de ComfyUI
    def _registro(self):
        try:
            return self.comfy.pedir("/internal/logs/raw", timeout=5).get("entries", []) if self.comfy else []
        except Exception:   # versión de ComfyUI sin ese registro: se sigue solo con el tiempo
            return []

    def _ultima_linea(self):
        e = self._registro()
        return e[-1]["t"] if e else ""

    def _leer_registro(self):
        for e in self._registro():
            if e.get("t", "") <= self.visto:
                continue
            self.visto = e["t"]
            m = e.get("m", "")
            if self.tramo is not None:
                sig = self.tramo + 1
                if sig < len(TRAMOS_TEXTO) and TRAMOS_TEXTO[sig][0] in m:
                    self._aprender(f"{self.clave}|{TRAMOS_TEXTO[self.tramo][1]}", time.time() - self.tramo_inicio)
                    self.tramo, self.tramo_inicio = sig, time.time()
            if self.fase in ("Generando (ruido alto)", "Generando (ruido bajo)"):
                if self.carga is None and CARGA_MODELO[0] in m:
                    self.carga = time.time()
                elif self.carga is not None and any(t in m for t in CARGA_MODELO[1]):
                    self._aprender("Cargando modelo de vídeo", time.time() - self.carga)
                    self.carga = None
                    self.avisar(tr("prog_phase", phase=ver(self.fase), time=self.minutos()), -1, -1)

    # --- fases
    def minutos(self):
        t = int(time.time() - self.t0)
        return f"{t // 60}:{t % 60:02d}"

    def nodo(self, n):
        """Llega un 'executing' del nodo n."""
        with self.cerrojo:
            fase = FASES.get(n)
            if fase is None or fase == self.fase:
                return
            self._cerrar()
            self.fase, self.inicio, self.pct = fase, time.time(), 0
            # la carga de textos tarda mucho si el nodo 7 se ejecuta y poco si ComfyUI la tenía guardada
            self.clave = f"{fase}|{n}"
            if self.clave == "Cargando textos|7":
                self.tramo, self.tramo_inicio = 0, time.time()
            por_unidad = self.tiempos.get(self.clave, PREVISION_INICIAL.get(fase))
            self.prevista = (por_unidad * self.unidades.get(fase, 1)) if por_unidad and n not in CON_PROGRESO else 0.0
            self._pintar()

    def _previstos_tramos(self):
        return [self.tiempos.get(f"{self.clave}|{nombre}", ini) for _, nombre, ini in TRAMOS_TEXTO]

    def _pintar(self):
        if not self.fase:
            return
        ahora = time.time()
        if self.carga is not None:   # cargando un modelo de vídeo en medio de los pasos
            prev = self.tiempos.get("Cargando modelo de vídeo", PREVISION_INICIAL["Cargando modelo de vídeo"])
            pct = min(99, int(100 * (ahora - self.carga) / prev))
            self.avisar(tr("prog_phase_pct", phase=ver("Cargando modelo de vídeo"), pct=pct, time=self.minutos()), pct, 100)
            return
        if self.tramo is not None:
            prev = self._previstos_tramos()
            hecho = sum(prev[:self.tramo]) + min(ahora - self.tramo_inicio, prev[self.tramo] * 0.95)
            self.pct = max(self.pct, min(99, int(100 * hecho / sum(prev))))
            nombre = TRAMOS_TEXTO[self.tramo][1]
            self.avisar(tr("prog_phase_stage", phase=ver(self.fase), n=self.tramo + 1, total=len(TRAMOS_TEXTO),
                           stage=ver(nombre, VER_TRAMO), pct=self.pct, time=self.minutos()), self.pct, 100)
        elif self.prevista:
            self.pct = max(self.pct, min(99, int(100 * (ahora - self.inicio) / self.prevista)))
            self.avisar(tr("prog_phase_pct", phase=ver(self.fase), pct=self.pct, time=self.minutos()), self.pct, 100)
        elif self.fase not in ("Generando (ruido alto)", "Generando (ruido bajo)") or self.pct == 0:
            self.pct = 1   # pinta el nombre una vez; los pasos traen su propio aviso
            self.avisar(tr("prog_phase", phase=ver(self.fase), time=self.minutos()), -1, -1)

    def _reloj(self):
        while not self._fin.wait(1.0):
            with self.cerrojo:
                if self.tramo is not None or self.fase in ("Generando (ruido alto)", "Generando (ruido bajo)"):
                    self._leer_registro()
                if self.prevista or self.tramo is not None or self.carga is not None:
                    self._pintar()

    def _aprender(self, clave, segundos, unidades=1):
        nueva = segundos / unidades
        vieja = self.tiempos.get(clave)
        self.tiempos[clave] = round(nueva if vieja is None else 0.5 * vieja + 0.5 * nueva, 4)

    def _cerrar(self):
        if self.tramo is not None:
            self._aprender(f"{self.clave}|{TRAMOS_TEXTO[self.tramo][1]}", time.time() - self.tramo_inicio)
            self.tramo = None
        if self.fase and self.fase in PREVISION_INICIAL:
            self._aprender(self.clave, time.time() - self.inicio, self.unidades.get(self.fase, 1))
        self.carga = None
        self.fase, self.prevista = None, 0.0

    def terminar(self, guardar=True):
        self._fin.set()
        with self.cerrojo:
            if guardar:
                self._cerrar()
                try:
                    with open(TIEMPOS, "w", encoding="utf-8") as fh:
                        json.dump(self.tiempos, fh, indent=1)
                except OSError:
                    pass


def generar(comfy, imagen_png, movimiento, carpeta_tmp, fotogramas=81, bucle=True, seed=None,
            ancho=832, alto=480, alto_fn=lambda: False, avisar=lambda texto, valor, maximo: None, rife=False):
    """Sube la imagen (bytes PNG en memoria), genera y descarga los fotogramas. Devuelve (rutas, seed)."""
    seed = seed if seed is not None else random.randint(0, 2**31)
    avisar(tr("prog_uploading"), 0, 0)
    nombre = comfy.subir_imagen(imagen_png)
    texto = f"{movimiento.strip()}{VUELTA if bucle else ''}, {COMUN}"
    pid = comfy.encolar(flujo_wan(nombre, texto, seed, ancho, alto, fotogramas, bucle, rife))
    fase = {"13": 0, "14": 2}
    crono = Cronometro(avisar, fotogramas, 2 if rife is True else int(rife or 0), comfy)
    bien = False
    try:
        for m in comfy.escuchar(alto_fn):
            d = m.get("data", {})
            if d.get("prompt_id") not in (None, pid):
                continue
            tipo = m.get("type")
            if tipo == "progress" and d.get("node") in fase:
                paso = fase[d["node"]] + d["value"]
                avisar(tr("prog_step", step=paso, time=crono.minutos()), paso, 4)
            elif tipo == "executing" and d.get("node"):
                crono.nodo(d["node"])
            elif tipo == "execution_error" and d.get("prompt_id") == pid:
                raise RuntimeError(d.get("exception_message", tr("err_comfy")))
            elif tipo == "execution_interrupted" and d.get("prompt_id") == pid:
                raise Cancelado()
            elif tipo in ("execution_success",) and d.get("prompt_id") == pid:
                break
            elif tipo == "executing" and d.get("node") is None and d.get("prompt_id") == pid:
                break
        bien = True
    except Cancelado:
        comfy.detener(pid)
        raise
    except (ConnectionError, OSError):
        pass   # sin websocket: se sigue con el sondeo de abajo
    finally:
        crono.terminar(guardar=bien)   # solo se aprende de las generaciones que acaban bien
    while True:   # confirma el resultado en el historial
        if alto_fn():
            comfy.detener(pid)
            raise Cancelado()
        h = comfy.pedir(f"/history/{pid}")
        if pid in h:
            break
        time.sleep(2)
    estado = h[pid].get("status", {})
    if estado.get("status_str") == "error":
        raise RuntimeError(tr("err_comfy_history"))
    imgs = h[pid]["outputs"]["16"]["images"]
    os.makedirs(carpeta_tmp, exist_ok=True)
    rutas = []
    for i, img in enumerate(imgs):
        if alto_fn():
            raise Cancelado()
        destino = os.path.join(carpeta_tmp, f"f_{i:04d}.png")
        comfy.descargar(img, destino)
        rutas.append(destino)
        avisar(tr("prog_downloading_frames", n=i + 1, total=len(imgs)), i + 1, len(imgs))
    return rutas, seed


def python_servidor():
    """Python del servidor de AI Diffusion (tiene numpy y Pillow para el montaje)."""
    base = carpeta_servidor()
    for sub in (("venv", "Scripts", "python.exe"), ("venv", "bin", "python"), ("python", "python.exe")):
        p = os.path.join(base, *sub) if base else ""
        if p and os.path.isfile(p):
            return p
    return None


def ruta_ffmpeg():
    import shutil
    if shutil.which("ffmpeg"):       # el del sistema suele traer libx264 (mejor calidad por tamaño)
        return shutil.which("ffmpeg")
    junto_a_krita = os.path.join(os.path.dirname(sys.executable), "ffmpeg.exe")
    return junto_a_krita if os.path.isfile(junto_a_krita) else "ffmpeg"


def montar(rutas, mp4, gif, fps=16, repeticiones=3, bucle=True, pelicula=True, ffmpeg=None, fluidez="no",
           factor=2, lenta=False):
    """fluidez: 'no', 'ffmpeg' (interpola aquí, ×2) o 'rife' (los fotogramas ya vienen multiplicados ×factor).
    lenta: reproduce a la mitad de velocidad (el vídeo dura el doble)."""
    factor = 1 if fluidez == "no" else 2 if fluidez == "ffmpeg" else int(factor)
    fps = fps * factor // (2 if lenta else 1)
    py = python_servidor()
    if not py:
        raise RuntimeError(tr("err_no_server_python"))
    lista = mp4[:-4] + ".fotogramas.txt"
    with open(lista, "w", encoding="utf-8") as fh:
        fh.write("\n".join(rutas))
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "montaje.py")
    r = subprocess.run([py, "-I", script, lista, mp4, gif, str(fps), str(repeticiones if bucle else 1),
                        "1" if pelicula else "0", ffmpeg or ruta_ffmpeg(), fluidez, str(factor)],
                       capture_output=True, text=True, creationflags=SIN_VENTANA,
                       env=dict(entorno_limpio(), VIDEO_IA_IDIOMA=idioma()["codigo"]))   # idioma de sus mensajes
    os.remove(lista)
    if r.returncode != 0:
        raise RuntimeError(tr("err_assembly", detail=(r.stderr or r.stdout)[-1500:]))


# ---------------------------------------------------------------- instalación de modelos
def carpeta_servidor():
    """Carpeta del servidor local que gestiona AI Diffusion (None si no hay)."""
    ruta = config_ai()[0]
    return ruta if ruta and os.path.isdir(os.path.join(ruta, "models")) else None


def faltan_en_disco(archivos):
    """Quita de la lista los que ya están en disco con su tamaño correcto (p. ej. recién bajados)."""
    base = carpeta_servidor()
    if not base:
        return archivos
    return [f for f in archivos
            if not (os.path.isfile(p := os.path.join(base, "models", f[1], f[0])) and os.path.getsize(p) == f[5])]


def descargar_modelo(url, destino, total, alto_fn=lambda: False, avisar=lambda hechos, total, vel: None,
                     segmentos=4):
    """Descarga en varios trozos a la vez (como un gestor de descargas) y se puede reanudar."""
    import threading
    parte, estado_ruta = destino + ".part", destino + ".part.json"
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    trozo = -(-total // segmentos)
    rangos = [[i * trozo, min(total, (i + 1) * trozo) - 1] for i in range(segmentos)]
    hechos = [0] * segmentos
    if os.path.isfile(parte) and os.path.isfile(estado_ruta) and os.path.getsize(parte) == total:
        try:
            with open(estado_ruta) as fh:
                hechos = json.load(fh)["hechos"]
        except Exception:
            hechos = [0] * segmentos
    else:
        with open(parte, "wb") as fh:
            fh.truncate(total)
    parar, errores, cerrojo = threading.Event(), [], threading.Lock()

    def trabajar(i):
        ini, fin = rangos[i]
        intentos = 0
        while ini + hechos[i] <= fin and not parar.is_set():
            try:
                req = urllib.request.Request(url, headers={"Range": f"bytes={ini + hechos[i]}-{fin}",
                                                           "User-Agent": "video-ia-krita/1.0"})
                with urllib.request.urlopen(req, timeout=30) as r, open(parte, "r+b") as fh:
                    fh.seek(ini + hechos[i])
                    while not parar.is_set():
                        datos = r.read(1 << 20)
                        if not datos:
                            break
                        fh.write(datos)
                        with cerrojo:
                            hechos[i] += len(datos)
                intentos = 0
            except Exception as e:
                intentos += 1
                if intentos > 8:
                    errores.append(e)
                    parar.set()
                    return
                time.sleep(min(30, 2 * intentos))

    hilos = [threading.Thread(target=trabajar, args=(i,), daemon=True) for i in range(segmentos)]
    for h in hilos:
        h.start()
    t_ant, b_ant, vel = time.time(), sum(hechos), 0.0
    while any(h.is_alive() for h in hilos):
        time.sleep(1)
        if alto_fn():
            parar.set()
        ahora, b = time.time(), sum(hechos)
        vel = 0.7 * vel + 0.3 * (b - b_ant) / max(ahora - t_ant, 1e-3)
        t_ant, b_ant = ahora, b
        with open(estado_ruta, "w") as fh:
            json.dump({"hechos": hechos}, fh)
        avisar(b, total, vel)
    for h in hilos:
        h.join()
    if alto_fn():
        raise Cancelado()
    if errores:
        raise RuntimeError(tr("err_download_failed", error=errores[0]))
    if sum(hechos) != total:
        raise RuntimeError(tr("err_download_incomplete"))
    os.replace(parte, destino)
    os.remove(estado_ruta)


def instalar(archivos, alto_fn=lambda: False, avisar=lambda texto, valor, maximo: None):
    base = carpeta_servidor()
    if not base:
        raise RuntimeError(tr("err_install_needs_local"))
    for n, (nombre, carpeta, _, _, url, total) in enumerate(archivos, 1):
        destino = os.path.join(base, "models", carpeta, nombre)
        if os.path.isfile(destino) and os.path.getsize(destino) == total:
            continue

        def progreso(b, t, vel, n=n, nombre=nombre):
            falta = (t - b) / vel if vel > 1 else 0
            avisar(tr("prog_download_model", n=n, total=len(archivos), name=nombre, done=f"{b / 1e9:.2f}",
                      size=f"{t / 1e9:.2f}", speed=f"{vel / 1e6:.1f}", minutes=int(falta) // 60),
                   int(b / t * 1000), 1000)

        descargar_modelo(url, destino, total, alto_fn, progreso)


def guardar_plantilla(ruta):
    """Guarda el flujo de ComfyUI usado (formato API) para reutilizarlo o abrirlo en ComfyUI."""
    plantilla = flujo_wan("TU_IMAGEN.png", "DESCRIBE EL MOVIMIENTO" + VUELTA + ", " + COMUN, 0, 832, 480, 81, True)
    with open(ruta, "w", encoding="utf-8") as fh:
        json.dump(plantilla, fh, indent=1, ensure_ascii=False)


# ---------------------------------------------------------------- RIFE (fotogramas intermedios, más fluidez)
RIFE_NODO = "RIFE VFI"
RIFE_CARPETA = "ComfyUI-Frame-Interpolation"
RIFE_ZIP = "https://codeload.github.com/Fannovel16/ComfyUI-Frame-Interpolation/zip/refs/heads/main"
RIFE_CKPT = ("rife47.pth", "https://github.com/Fannovel16/ComfyUI-Frame-Interpolation/releases/download/models/rife47.pth",
             21344827)
RIFE_DEPENDENCIAS = "import einops, cv2, kornia, scipy, torchvision"


def _rutas_rife():
    base = carpeta_servidor()
    if not base:
        return None, None
    nodo = os.path.join(base, "ComfyUI", "custom_nodes", RIFE_CARPETA)
    return nodo, os.path.join(nodo, "ckpts", "rife", RIFE_CKPT[0])


def rife_estado(info=None, comfy=None):
    """'listo' | 'reiniciar' (instalado pero el servidor aún no lo ha cargado) | 'falta' | 'sin_servidor_local'."""
    nodo, ckpt = _rutas_rife()
    if info is None and comfy is not None:
        try:
            info = comfy.pedir("/object_info/" + urllib.parse.quote(RIFE_NODO), timeout=20)
        except Exception:
            info = {}
    cargado = bool(info) and RIFE_NODO in info
    en_disco = nodo is not None and os.path.isfile(os.path.join(nodo, "__init__.py"))
    modelo = ckpt is not None and os.path.isfile(ckpt) and os.path.getsize(ckpt) == RIFE_CKPT[2]
    if cargado and (modelo or nodo is None):
        return "listo"
    if nodo is None:
        return "sin_servidor_local"
    if en_disco and modelo:
        return "reiniciar"
    return "falta"


def instalar_rife(alto_fn=lambda: False, avisar=lambda texto, valor, maximo: None):
    """Descarga el nodo ComfyUI-Frame-Interpolation y el modelo rife47.pth. Devuelve True si hay que reiniciar."""
    import io, zipfile
    nodo, ckpt = _rutas_rife()
    if not nodo:
        raise RuntimeError(tr("msg_no_server_folder"))
    if not os.path.isfile(os.path.join(nodo, "__init__.py")):
        avisar(tr("prog_rife_node"), -1, -1)
        req = urllib.request.Request(RIFE_ZIP, headers={"User-Agent": "video-ia-krita/1.0"})
        datos = bytearray()
        with urllib.request.urlopen(req, timeout=60) as r:
            while True:
                if alto_fn():
                    raise Cancelado()
                trozo = r.read(1 << 20)
                if not trozo:
                    break
                datos += trozo
                avisar(tr("prog_rife_node_mb", mb=f"{len(datos) / 1e6:.1f}"), -1, -1)
        with zipfile.ZipFile(io.BytesIO(bytes(datos))) as z:
            raiz = z.namelist()[0].split("/")[0] + "/"
            for m in z.infolist():
                if not m.filename.startswith(raiz) or m.is_dir():
                    continue
                destino = os.path.join(nodo, *m.filename[len(raiz):].split("/"))
                if not os.path.abspath(destino).startswith(os.path.abspath(nodo)):
                    continue   # rutas raras dentro del zip: se ignoran
                os.makedirs(os.path.dirname(destino), exist_ok=True)
                with z.open(m) as src, open(destino, "wb") as dst:
                    dst.write(src.read())
    py = python_servidor()
    if py and subprocess.run([py, "-I", "-c", RIFE_DEPENDENCIAS], capture_output=True, creationflags=SIN_VENTANA,
                             env=entorno_limpio()).returncode:
        avisar(tr("prog_rife_deps"), -1, -1)
        reqs = os.path.join(nodo, "requirements-no-cupy.txt")
        r = subprocess.run([py, "-I", "-m", "pip", "install", "-r", reqs], capture_output=True, text=True,
                           creationflags=SIN_VENTANA, env=entorno_limpio())
        if r.returncode:
            raise RuntimeError(tr("err_rife_deps", detail=r.stderr[-800:]))
    if not (os.path.isfile(ckpt) and os.path.getsize(ckpt) == RIFE_CKPT[2]):
        def progreso(b, t, vel):
            avisar(tr("prog_rife_model", done=f"{b / 1e6:.1f}", size=f"{t / 1e6:.1f}"), int(b / t * 1000), 1000)
        descargar_modelo(RIFE_CKPT[1], ckpt, RIFE_CKPT[2], alto_fn, progreso, segmentos=2)
    return True


def reiniciar_externo(comfy, alto_fn=lambda: False, avisar=lambda texto, valor, maximo: None, limite=240):
    """Reinicia un servidor que no gestiona AI Diffusion usando ComfyUI-Manager (/manager/reboot)."""
    try:
        comfy.pedir("/manager/reboot", {}, timeout=10)
    except RuntimeError as e:
        raise RuntimeError(tr("err_restart_unsupported", error=e)) from None
    except Exception:
        pass   # al reiniciarse puede cortar la conexión antes de responder: es normal
    avisar(tr("prog_restarting"), -1, -1)
    t0, caido = time.time(), False
    while time.time() - t0 < limite:
        if alto_fn():
            raise Cancelado()
        vivo = comfy.vivo()
        caido = caido or not vivo
        if caido and vivo:
            return
        if not caido and time.time() - t0 > 20:   # nunca llegó a caerse: no se reinició
            raise RuntimeError(tr("err_restart_failed"))
        avisar(tr("prog_restarting_s", seconds=int(time.time() - t0)), -1, -1)
        time.sleep(2)
    raise RuntimeError(tr("err_restart_timeout"))
