# 🎬 Vídeo IA (Wan 2.2) para Krita

*(In English: [README.md](README.md))*

![Krita](https://img.shields.io/badge/Krita-5.2%2B-3860A8?logo=krita&logoColor=white)
![Plataforma](https://img.shields.io/badge/plataforma-Windows-0078D6?logo=windows&logoColor=white)
![GPU](https://img.shields.io/badge/GPU-NVIDIA%208GB%2B%20VRAM-76B900?logo=nvidia&logoColor=white)
![Wan 2.2](https://img.shields.io/badge/modelo-Wan%202.2-FF6F00)
![Licencia](https://img.shields.io/badge/licencia-Apache--2.0-blue)

[![Ver la demo](assets/demo_thumb.jpg)](https://raw.githubusercontent.com/Abuelitovip/video-ia-krita/main/assets/demo.mp4)
<br><sub>▶️ Haz clic en la imagen para reproducir el vídeo de la demo</sub>

Complemento no oficial que añade a Krita un panel **🎥 Vídeo IA**, convirtiendo tu lienzo en un vídeo corto con **Wan 2.2** (imagen a vídeo), usando el servidor local de Krita AI Diffusion.

Escribe qué debe moverse, pulsa generar, y obtén un vídeo — sin montar ningún pipeline de renderizado.

## ✨ Funciones

- 🖱️ **Generar con un clic.** Describe el movimiento y pulsa el botón. El vídeo se guarda en `Vídeos\GeneradosIA` (carpeta configurable) y nunca reemplaza a uno anterior.
- ⏱️ **Duración**: de 1 a 10 segundos (4 s por defecto). Más de 5 s tarda bastante más.
- 🔁 **Bucle**: el último fotograma vuelve al primero, para repetirlo sin saltos (×1 a ×N).
- 🎞️ **Película**: grano, polvo y color de película antigua.
- 🪄 **Fluidez**: un paso rápido con ffmpeg (sin descargas), o RIFE para mejor calidad — el panel ofrece instalarlo (~40 MB) la primera vez que haga falta. Con RIFE eliges ×2, ×3 o ×4 de interpolación.
- 🐢 **Cámara lenta**: reproduce a mitad de velocidad generando la mitad de segundos (mucho más rápido) y rellenando el resto con fotogramas interpolados — un vídeo a cámara lenta de 10 s cuesta casi lo mismo que uno de 5 s. Ideal para movimientos suaves (pelo, humo, respiración). RIFE sube automáticamente a ×4 para seguir igual de fluido (32 fps).
- 👁️ **Vista previa en vivo**: un GIF dentro del panel (se oculta con el icono del ojo), clic para abrir el vídeo. Botones para detener, abrir la carpeta de salida o cambiarla.
- ❓ **Ayuda integrada**: deja el ratón un momento sobre cualquier botón para ver un consejo, o abre el panel "?" para una guía con pestañas y una pestaña **Estado** que comprueba si el servidor, los modelos, RIFE y ffmpeg están todos listos. Este LEEME también se abre desde ahí.
- 📊 **Estimación de tiempo**: se ve en vivo bajo los controles de fluidez — cuántos segundos tiene que generar Wan (la parte lenta) y cuánto durará el vídeo final, a cuántos fotogramas por segundo.

## 🌐 Idiomas

El panel está en español e inglés, y sigue el idioma de Krita por defecto (se puede cambiar en "?" → Estado → Idioma).

Para añadir tu idioma: abre la carpeta `idiomas` (hay un botón en ese mismo sitio), copia `en.json`, renómbralo con el código de tu idioma (`fr.json`, `de.json`, …) y traduce solo el texto a la derecha de cada línea. Lo que falte por traducir se muestra en inglés.

## 🧰 Requisitos

- 🖌️ Krita 5.2 o superior con el [plugin AI Diffusion](https://github.com/Acly/krita-ai-diffusion) y su servidor **local** instalado (Configurar → Servidor local). Vale el que instala el propio plugin, esté en la carpeta que esté: Vídeo IA lee la carpeta y la dirección directamente de los ajustes de AI Diffusion.
- 🎮 Tarjeta gráfica NVIDIA con 8 GB o más de VRAM y unos 32 GB de RAM.
- 💾 Unos 24 GB libres para los modelos de vídeo. El instalador NO los descarga — el panel dice qué falta y cuánto pesa, y pregunta antes de descargar nada (Wan 2.2 I2V 14B en GGUF Q4_K_S, LoRAs LightX2V de 4 pasos, codificador umt5 y VAE).
- ⏳ Tiempo orientativo con una RTX 4070 portátil: unos 10 minutos para un clip de 5 s.

## 📦 Cómo instalar

1. Cierra Krita del todo.
2. Descomprime este proyecto en cualquier carpeta.
3. *(Opcional)* Doble clic en `COMPROBAR.bat`: dice qué hay y qué falta, sin cambiar nada.
4. Doble clic en `INSTALAR.bat`.
   - Copia el complemento a `%APPDATA%\krita\pykrita\video_ia` y lo activa en Krita.
   - Si ya había una versión, antes la guarda en `%APPDATA%\krita\copias_plugin\video_ia_antes_FECHA`, conservando los tiempos que el panel ha aprendido de tus vídeos y los idiomas que hayas añadido.
   - Al terminar, dice qué falta: servidor, modelos de vídeo (cuáles y cuánto pesan) y RIFE — no descarga nada aquí; los modelos y RIFE se instalan desde el propio panel, que siempre pregunta antes.
   - Los mensajes del instalador salen en español si Windows está en español, en inglés si no.
5. Abre Krita. Si el panel no aparece: **Preferencias → Paneles → Vídeo IA**.

## 🗑️ Cómo desinstalar

Cierra Krita y haz doble clic en `DESINSTALAR.bat`. Borra el complemento y lo desactiva, pero deja intactos los modelos de vídeo, RIFE (están en el servidor de AI Diffusion y pesan mucho) y tus vídeos.

## 🧩 Casos especiales

- Si Krita guarda sus datos en otra carpeta, ejecuta desde una consola:
  ```
  INSTALAR.bat --krita-datos "RUTA\krita" --kritarc "RUTA\kritarc"
  ```
- Si usas un ComfyUI propio (no el del plugin), el panel usa la dirección que tenga configurada AI Diffusion. Los modelos y RIFE solo se pueden instalar solos en un servidor local.
- Windows "Acceso controlado a carpetas": el vídeo se monta en la carpeta temporal y Krita lo mueve a `Vídeos`, así que no hace falta desactivar esa protección.

## 📁 Contenido

| Ruta | Qué es |
|---|---|
| `INSTALAR.bat` / `DESINSTALAR.bat` / `COMPROBAR.bat` | 🚀 Lanzadores (doble clic) |
| `herramientas/instalar.py`, `herramientas/lanzar.ps1` | ⚙️ El instalador |
| `plugin/video_ia`, `plugin/video_ia.desktop` | 🎥 El complemento para Krita |
| `plugin/video_ia/idiomas/*.json` | 🌐 Los textos del panel, uno por idioma |

## 🙏 Créditos

Basado en [Wan 2.2](https://github.com/Wan-Video/Wan2.2) (Alibaba, Apache-2.0) y [RIFE / ComfyUI-Frame-Interpolation](https://github.com/Fannovel16/ComfyUI-Frame-Interpolation) (Fannovel16).
