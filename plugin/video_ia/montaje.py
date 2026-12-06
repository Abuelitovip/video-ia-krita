"""Monta los fotogramas en MP4 (bucle con costura fundida + aspecto de película opcional) y crea un GIF de vista previa.

Lo ejecuta el plugin con el Python del servidor de AI Diffusion (tiene numpy y Pillow):
    python montaje.py lista.txt salida.mp4 vista.gif fps repeticiones pelicula(0/1) ffmpeg
"""
import math, os, random, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

FUNDIDO = 6          # fotogramas finales que se funden hacia el primero (costura invisible del bucle)
SATURACION, NEGRO, BLANCO, GRANO, SUAVIDAD, VINETA = 0.50, 0.07, 0.90, 0.028, 0.85, 0.28
SIN_VENTANA = 0x08000000 if sys.platform == "win32" else 0
# Corre en el Python del servidor, fuera del plugin: el panel le pasa el idioma en VIDEO_IA_IDIOMA.
MENSAJES = {"es": {"interp": "ffmpeg falló al interpolar: ", "mp4": "ffmpeg falló al crear el MP4",
                   "gif": "ffmpeg falló al crear el GIF: "},
            "en": {"interp": "ffmpeg failed to interpolate: ", "mp4": "ffmpeg failed to create the MP4",
                   "gif": "ffmpeg failed to create the GIF: "}}
MSG = MENSAJES.get(os.environ.get("VIDEO_IA_IDIOMA", "es")[:2], MENSAJES["en"])


def pelicula(im):
    w, h = im.size
    im = im.resize((int(w * SUAVIDAD), int(h * SUAVIDAD)), Image.BILINEAR).resize((w, h), Image.BICUBIC)
    im = im.filter(ImageFilter.GaussianBlur(0.8))
    x = np.asarray(im).astype(np.float32) / 255.0
    lum = (x * [0.299, 0.587, 0.114]).sum(axis=2, keepdims=True)
    x = lum + (x - lum) * SATURACION
    x = x + (1 - lum) ** 2 * np.array([-0.010, 0.012, -0.020]) + lum ** 2 * np.array([0.020, 0.012, -0.030])
    x = NEGRO + x * (BLANCO - NEGRO)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    x = x * (1 - VINETA * np.clip(d - 0.45, 0, 1)[..., None] ** 1.5)
    ruido = np.random.default_rng().normal(0, 1, (h // 2 + 1, w // 2 + 1)).astype(np.float32)
    ruido = np.asarray(Image.fromarray(ruido).resize((w, h), Image.BILINEAR))[..., None]
    x = x + ruido * GRANO * (0.5 + 4 * lum * (1 - lum))
    return Image.fromarray((np.clip(x, 0, 1) * 255).astype(np.uint8))


def polvo(im, raya):
    W, H = im.size
    capa, oscuro = Image.new("L", (W, H), 0), Image.new("L", (W, H), 0)
    d, do = ImageDraw.Draw(capa), ImageDraw.Draw(oscuro)
    for _ in range(random.choice([0, 0, 1, 1, 2, 4])):
        x, y, r = random.uniform(0, W), random.uniform(0, H), random.uniform(0.8, 3.0)
        (d if random.random() < 0.5 else do).ellipse((x - r, y - r * 0.8, x + r, y + r * 0.8), fill=200)
    if random.random() < 0.06:
        x, y = random.uniform(0, W), random.uniform(0, H)
        do.line([(x + 25 * math.sin(i / 3) + i * 2, y + i * 3) for i in range(15)], fill=170, width=1)
    if raya is not None:
        d.line([(raya, 0), (raya + random.uniform(-2, 2), H)], fill=110, width=1)
    capa, oscuro = capa.filter(ImageFilter.GaussianBlur(0.6)), oscuro.filter(ImageFilter.GaussianBlur(0.6))
    x = np.asarray(im).astype(np.float32)
    x = x + np.asarray(capa, np.float32)[..., None] * 0.5 - np.asarray(oscuro, np.float32)[..., None] * 0.6
    return Image.fromarray(np.clip(x, 0, 255).astype(np.uint8))


def codificador(ffmpeg):
    """libx264 si está; si no (el ffmpeg de Krita no lo trae), OpenH264; si no, MPEG-4."""
    lista = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True,
                           creationflags=SIN_VENTANA).stdout
    if " libx264 " in lista:
        return ["-c:v", "libx264", "-crf", "18"]
    if " libopenh264 " in lista:
        return ["-c:v", "libopenh264", "-b:v", "8M"]
    return ["-c:v", "mpeg4", "-q:v", "3"]


def interpolar_ffmpeg(rutas, ffmpeg, fps=16):
    """Inventa un fotograma entre cada dos con minterpolate (sin descargas). Devuelve la nueva lista."""
    import os, shutil, tempfile
    tmp = tempfile.mkdtemp(prefix="video_ia_interp_")
    for i, r in enumerate(rutas):   # copia numerada para que ffmpeg lea la secuencia
        shutil.copyfile(r, os.path.join(tmp, f"e_{i:05d}.png"))
    shutil.copyfile(rutas[-1], os.path.join(tmp, f"e_{len(rutas):05d}.png"))   # minterpolate se come el final
    salida = subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-framerate", str(fps), "-i",
                             os.path.join(tmp, "e_%05d.png"), "-vf",
                             f"minterpolate=fps={fps * 2}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1",
                             os.path.join(tmp, "s_%05d.png")], capture_output=True, text=True, creationflags=SIN_VENTANA)
    if salida.returncode:
        sys.exit(MSG["interp"] + salida.stderr[-500:])
    nuevas = sorted(os.path.join(tmp, f) for f in os.listdir(tmp) if f.startswith("s_"))
    return nuevas[:2 * len(rutas) - 1]   # (N-1)*2+1, como RIFE: el último sigue siendo el final del clip


def main(lista, mp4, gif, fps, repeticiones, con_pelicula, ffmpeg, fluidez="no", factor=1):
    """fps: velocidad final de reproducción. factor: fotogramas de salida por cada fotograma generado
    (2 con ffmpeg, 2-4 con RIFE); el fundido del bucle se alarga en la misma proporción."""
    global FUNDIDO
    rutas = [r for r in open(lista, encoding="utf-8").read().splitlines() if r.strip()]
    if fluidez == "ffmpeg":
        rutas = interpolar_ffmpeg(rutas, ffmpeg)
    FUNDIDO *= max(1, factor)
    primero = Image.open(rutas[0]).convert("RGB")
    W, H = primero.size
    bucle = repeticiones > 1
    unicos = len(rutas) - 1 if bucle else len(rutas)
    orden = rutas[:-1] * repeticiones if bucle else rutas
    ff = subprocess.Popen([ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(fps), "-i", "-", *codificador(ffmpeg), "-pix_fmt", "yuv420p",
                           "-movflags", "+faststart", mp4], stdin=subprocess.PIPE, creationflags=SIN_VENTANA)
    brillo, raya, vida = 1.0, None, 0
    for i, r in enumerate(orden):
        im = Image.open(r).convert("RGB")
        if bucle:
            j = i % unicos
            if j >= unicos - FUNDIDO:
                im = Image.blend(im, primero, (j - (unicos - FUNDIDO) + 1) / (FUNDIDO + 1))
        if con_pelicula:
            if vida <= 0 and random.random() < 0.04:
                raya, vida = random.uniform(0.1, 0.9) * W, random.randint(4, 12)
            if vida > 0:
                raya += random.uniform(-1.5, 1.5); vida -= 1
            else:
                raya = None
            im = pelicula(polvo(im, raya))
            brillo = 0.6 * brillo + 0.4 * (1 + random.gauss(0, 0.035))
            im = Image.fromarray(np.clip(np.asarray(im, np.float32) * brillo, 0, 255).astype(np.uint8))
        ff.stdin.write(im.tobytes())
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit(MSG["mp4"])
    # vista previa: una sola vuelta, pequeña y ligera
    duracion = unicos / fps
    r = subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-t", f"{duracion:.3f}", "-i", mp4, "-vf",
                        "fps=12,scale=320:-2:flags=lanczos,split[a][b];[a]palettegen=max_colors=128[p];"
                        "[b][p]paletteuse=dither=bayer:bayer_scale=3", "-loop", "0", gif],
                       capture_output=True, text=True, creationflags=SIN_VENTANA)
    if r.returncode != 0:
        sys.exit(MSG["gif"] + r.stderr[-500:])


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0], a[1], a[2], int(a[3]), int(a[4]), a[5] == "1", a[6], a[7] if len(a) > 7 else "no",
         int(a[8]) if len(a) > 8 else 1)
