# 🎬 AI Video (Wan 2.2) for Krita

*(En español: [LEEME.md](LEEME.md))*

![Krita](https://img.shields.io/badge/Krita-5.2%2B-3860A8?logo=krita&logoColor=white)
![Platform](https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white)
![GPU](https://img.shields.io/badge/GPU-NVIDIA%208GB%2B%20VRAM-76B900?logo=nvidia&logoColor=white)
![Wan 2.2](https://img.shields.io/badge/model-Wan%202.2-FF6F00)
![License](https://img.shields.io/badge/license-Apache--2.0-blue)

[![Watch the demo](assets/demo_thumb.jpg)](https://raw.githubusercontent.com/Abuelitovip/video-ia-krita/main/assets/demo.mp4)
<br><sub>▶️ Click the image to play the demo video</sub>

An unofficial Krita plugin that adds an **🎥 AI Video** panel, turning your canvas into a short video with **Wan 2.2** (image-to-video), using the local server from Krita AI Diffusion.

Write what should move, press generate, and get a video — no rendering pipeline to set up.

## ✨ Features

- 🖱️ **One click to generate.** Describe the motion and press the button. The video is saved to `Videos\GeneradosIA` (configurable) and never overwrites an earlier one.
- ⏱️ **Length**: 1 to 10 seconds (4 s by default). Clips over 5 s take much longer.
- 🔁 **Loop**: the last frame blends back into the first so it repeats without a jump cut (×1 to ×N).
- 🎞️ **Film look**: grain, dust and the colour of old film stock.
- 🪄 **Smoothness**: a fast ffmpeg pass (no downloads), or RIFE for better quality — the panel offers to install it (~40 MB) the first time it's needed. With RIFE you pick ×2, ×3 or ×4 interpolation.
- 🐢 **Slow motion**: plays the video at half speed by generating half the seconds (much faster) and filling the rest with interpolated frames — a 10 s slow-mo clip costs about as much as a 5 s one. Great for gentle motion (hair, smoke, breathing). RIFE automatically steps up to ×4 to keep it just as smooth (32 fps).
- 👁️ **Live preview**: a GIF preview inside the panel (toggle with the eye icon), click to open the video. Buttons to stop, open the output folder, or change it.
- ❓ **Built-in help**: hover any button for a moment for a tooltip, or open the "?" panel for a guided walkthrough and a **Status** tab that checks whether the server, models, RIFE and ffmpeg are all in place. This README is also linked from there.
- 📊 **Time estimate**: shown live below the smoothness controls — how many seconds Wan has to generate (the slow part) and how long the final video will be, at what fps.

## 🌐 Languages

The panel supports English and Spanish, following Krita's own language by default (override it in "?" → Status → Language).

To add your own language: open the `idiomas` folder (there's a button for it in the same place), copy `en.json`, rename it to your language code (`fr.json`, `de.json`, …) and translate only the text to the right of each line. Anything left untranslated falls back to English.

## 🧰 Requirements

- 🖌️ Krita 5.2+ with the [AI Diffusion plugin](https://github.com/Acly/krita-ai-diffusion) and its **local server** installed (Configure → Local server). Wherever it lives, AI Video reads the folder and address straight from the AI Diffusion settings.
- 🎮 An NVIDIA GPU with 8 GB+ VRAM and roughly 32 GB of system RAM.
- 💾 ~24 GB free disk space for the video models. The installer does **not** download them — the panel tells you what's missing and how big it is, and asks before downloading anything (Wan 2.2 I2V 14B as GGUF Q4_K_S, 4-step LightX2V LoRAs, umt5 encoder and VAE).
- ⏳ Rough timing on a laptop RTX 4070: about 10 minutes for a 5 s clip.

## 📦 Installation

1. Close Krita completely.
2. Unzip this project into any folder.
3. *(Optional)* Double-click `COMPROBAR.bat` ("check") to see what's already installed without changing anything.
4. Double-click `INSTALAR.bat` ("install").
   - Copies the plugin to `%APPDATA%\krita\pykrita\video_ia` and enables it in Krita.
   - If a previous version exists, it's backed up first to `%APPDATA%\krita\copias_plugin\video_ia_antes_DATE`, keeping any learned timing data and extra language files.
   - At the end, it reports what's still missing (server, which video models and their size, RIFE) — nothing is downloaded here; models and RIFE install from the panel itself, which always asks first.
   - Installer messages appear in Spanish on Spanish Windows, English otherwise.
5. Open Krita. If the panel doesn't show up: **Settings → Dockers → AI Video**.

## 🗑️ Uninstalling

Close Krita and double-click `DESINSTALAR.bat` ("uninstall"). It removes and disables the plugin, but leaves the video models, RIFE (they live in the AI Diffusion server and are large) and your rendered videos untouched.

## 🧩 Special cases

- If Krita keeps its data in a non-default folder, run from a console:
  ```
  INSTALAR.bat --krita-datos "PATH\krita" --kritarc "PATH\kritarc"
  ```
- If you run your own ComfyUI instance instead of the plugin's bundled one, the panel still uses the address configured in AI Diffusion. Models and RIFE can only install themselves onto a **local** server.
- Windows "Controlled folder access": the video is assembled in a temp folder and Krita moves it into `Videos`, so you don't need to disable that protection.

## 📁 Contents

| Path | What it is |
|---|---|
| `INSTALAR.bat` / `DESINSTALAR.bat` / `COMPROBAR.bat` | 🚀 Launchers (double-click) |
| `herramientas/instalar.py`, `herramientas/lanzar.ps1` | ⚙️ The installer |
| `plugin/video_ia`, `plugin/video_ia.desktop` | 🎥 The Krita plugin itself |
| `plugin/video_ia/idiomas/*.json` | 🌐 Panel text, one file per language |

## 🙏 Credits

Built on [Wan 2.2](https://github.com/Wan-Video/Wan2.2) (Alibaba, Apache-2.0) and [RIFE / ComfyUI-Frame-Interpolation](https://github.com/Fannovel16/ComfyUI-Frame-Interpolation) (Fannovel16).
