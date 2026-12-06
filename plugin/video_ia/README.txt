AI VIDEO (Wan 2.2) for Krita
============================

(En español: LEEME.txt)

Unofficial plugin. It adds an "AI Video" panel to Krita that turns the canvas into a
short video with Wan 2.2 (image to video), using the local Krita AI Diffusion server.
  - Write what should move and press the generate button. The video is saved in
    Videos\GeneradosIA (the folder can be changed) and never replaces an earlier one.
  - Length from 1 to 10 seconds (4 s by default). Over 5 s takes much longer.
  - "Loop": the last frame goes back to the first, so it repeats without jumps (×N times;
    always starts at ×1).
  - "Film": grain, dust and the colour of an old film.
  - Smoothness: ffmpeg button (fast, no downloads) or RIFE (better quality; if it is
    missing, the panel asks whether you want to install it, ~40 MB, and then restart the
    server). With RIFE you choose ×2, ×3 or ×4
    (1, 2 or 3 invented frames between every two real ones).
  - "Slow motion": the video plays at half speed. It generates half the seconds (much
    faster) and the invented frames fill the rest: a 10 s video takes as long as a 5 s
    one. Ideal for gentle motion (hair, smoke, breathing).
    When turned on, RIFE goes from ×2 to ×4 to stay just as smooth (32 fps).
  - GIF preview inside the panel (hide it with the eye); click it to open the video.
    Buttons to stop, open the folder and change it.
  - Help when resting the mouse 2 seconds on each button, and a "?" button (top right):
    help with tabs and a "Status" tab that says whether the server, models, RIFE and
    ffmpeg are there. This README also opens from there.
  - Below the smoothness buttons you see what you will get: how many seconds Wan
    generates (what takes time) and how long the final video is, at how many fps.

Languages
---------
  The panel is in English and Spanish. By default it follows Krita's language; you can
  pick one in the help ("?" > Status > Language) and it changes at once.
  To add your language: open the "idiomas" folder (button in that same place), copy
  en.json, rename it with your language code (fr.json, de.json…) and translate only the
  text on the right of each line. Anything missing is shown in English.

Requirements
------------
  - Krita 5.2 or later with the AI Diffusion plugin (Acly) and its LOCAL server installed
    (Configure > Local server). The one the plugin installs works, wherever it is:
    AI Video reads its folder and address from the AI Diffusion settings.
  - An NVIDIA graphics card with 8 GB of VRAM or more and about 32 GB of RAM.
  - About 24 GB free for the video models. The installer does NOT download them: the first
    time, the panel says which are missing, how big they are, and asks before downloading
    (Wan 2.2 I2V 14B as GGUF Q4_K_S, 4-step LightX2V LoRAs, umt5 encoder and VAE).
  - Rough time on a laptop RTX 4070: about 10 minutes for a 5 s clip.

How to install
--------------
  1. Close Krita completely.
  2. Unzip this file into any folder.
  3. (Optional) Double-click COMPROBAR.bat ("check"): says what is there and what is
     missing, without changing anything.
  4. Double-click INSTALAR.bat ("install").
     - Copies the plugin to %APPDATA%\krita\pykrita\video_ia and enables it in Krita.
     - If there was a previous version, it first saves it in
       %APPDATA%\krita\copias_plugin\video_ia_antes_DATE
       and keeps the times the panel has learned from your videos, and any language
       files you added.
     - At the end it tells you what is missing: server, video models (which ones and how
       big) and RIFE. It downloads nothing: the models and RIFE are installed from the
       panel, which asks first.
     The installer messages are in Spanish if Windows is in Spanish, otherwise English.
  5. Open Krita. If the panel does not appear: Settings > Dockers > AI Video.

How to uninstall
----------------
  Close Krita and double-click DESINSTALAR.bat ("uninstall"). It deletes the plugin and
  disables it. It does NOT delete the video models or RIFE (they live in the AI Diffusion
  server and are large), nor your videos.

Special cases
-------------
  - If Krita keeps its data in another folder, run from a console:
      INSTALAR.bat --krita-datos "PATH\krita" --kritarc "PATH\kritarc"
  - If you use your own ComfyUI (not the plugin's), the panel uses the address set in
    AI Diffusion. The models and RIFE can only install themselves on a local server.
  - Windows "Controlled folder access": the video is assembled in the temp folder and
    Krita moves it into Videos, so you do not need to turn that protection off.

Contents
--------
  INSTALAR.bat / DESINSTALAR.bat / COMPROBAR.bat     launchers (double-click)
  herramientas\instalar.py, herramientas\lanzar.ps1  the installer
  plugin\video_ia, plugin\video_ia.desktop           the Krita plugin
  plugin\video_ia\idiomas\*.json                     the panel texts (one file per language)

Wan 2.2 is by Alibaba (Apache-2.0); RIFE / ComfyUI-Frame-Interpolation, by Fannovel16.
