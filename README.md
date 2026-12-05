# SLIP: Scriptable Layered Image Processor

**SLIP** is a desktop image editor built on a layer stack that is also a text file. Every project is plain YAML: edit it in the inspector, on the canvas, in the built-in text editor, or in any editor you like, and the views stay in sync.

## Features

- **Non-destructive layer stack**: image, group, shape, noise, polygon, text and draw layers, plus adjustments (exposure, saturation, color grading, tint, black point, invert, vignette, outline, dither and more). Every layer and its settings are listed in [docs/layers](docs/layers/README.md).
- **Several outputs per project**: each output texture has its own size, format (8 or 16 bit, RGBA or grayscale) and export path, and can draw another output as a Render Texture layer.
- **GPU compositing** (OpenGL 3.3) with an automatic CPU fallback.
- **Godot-style transforms**: position, rotation, scale, pivot and anchors (including stretch presets), with an on-canvas gizmo and snapping.
- **Draw layers**: brush, eraser, line and fill tools on a layer with its own resolution.
- **Crop and horizon tools** with automatic suggestions.
- **Custom layers**: write a small Python class and use it like a built-in layer (it runs only after you trust it).
- **Chat assistant** (optional): describe a change and Gemini edits the project YAML for you; every change can be reverted.

## Download

Get `slip.exe` from the [Releases](https://github.com/SentientDragon5/SLIP/releases) page.

**Requirements**
- Windows 10 or 11, 64-bit.
- A graphics driver with OpenGL 3.3 for GPU rendering (falls back to the CPU otherwise).
- Optional: a Google Gemini API key for the chat assistant. The key is stored in the Windows Credential Manager, never in project files.

Windows SmartScreen may warn about an unsigned download; choose "More info", then "Run anyway".

## Projects

A project is a folder:

```
my_project/
    project.slip      the whole document as YAML
    textures/         images the project uses
    layers/           custom layer scripts
    chat_hist.yaml    the chat transcript
```

## Run from source

Requires Python 3.10 to 3.12 (64-bit).

> switch these to python commands
```
make install
make run
```

make build

## Keyboard Shortcuts

| Shortcut | Action |
| :--- | :--- |
| `Ctrl+N` | New project |
| `Ctrl+O` | Open a project or image |
| `Ctrl+S` / `Ctrl+Shift+S` | Save / Save As |
| `Ctrl+Shift+E` | Export composite as |
| `Ctrl+Shift+A` | Quick-add layer palette |
| `Ctrl+Z` / `Ctrl+Shift+Z` or `Ctrl+Y` | Undo / Redo |
| `.` | Recenter the canvas |
| `X` / `Delete` | Delete selected layers |
| `Ctrl+Up` / `Ctrl+Down` | Move the selected layer up / down |
| `F1` | Layer reference |
| `Ctrl+Q` | Quit |

## Credits

Libraries and icons listed in [credits.md](credits.md).
