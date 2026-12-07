# SLIP: Scriptable Layered Image Processor

**SLIP** is a desktop image editor built on a layer stack that is also a text file. Every project is plain YAML: edit it in the inspector, on the canvas, in the built-in text editor, or in any editor you like, and the views stay in sync.

## Features

- **Non-destructive layer stack**: image, group, shape, noise, polygon, text and draw layers, plus adjustments (exposure, saturation, color grading, tint, black point, invert, vignette, outline, dither and more). Every layer and its settings are listed in [docs/layers](docs/layers/README.md).
- **Several outputs per project**: each output texture has its own size, format (8 or 16 bit, RGBA or grayscale), export path and compression (GIMP's export options for PNG, JPEG, WebP and TIFF; high quality by default), and can draw another output as a Render Texture layer.
- **GPU compositing** (OpenGL 3.3) in float precision. Machines without a capable graphics driver render with the bundled Mesa software renderer instead; the status bar names the renderer in use.
- **Godot-style transforms**: position, rotation, scale, pivot and anchors (including stretch presets), with an on-canvas gizmo and snapping.
- **Draw layers**: brush, eraser, line and fill tools on a layer with its own resolution.
- **Crop and horizon tools** with automatic suggestions.
- **Custom layers**: in the quick-add palette (Ctrl+Shift+A) type `custom` and press Enter for a new Python layer, or pick Custom (GLSL) for a shader. SLIP writes a commented template into the project's `layers/` folder, adds the layer and opens the file in VS Code. A Python layer is a class with a `process(rgba)` method working on a NumPy array (it runs only after you trust it); a GLSL layer is one `.frag` file whose `// @prop` lines become its fields, and runs on the GPU.
- **Chat assistant** (optional): describe a change and Gemini edits the project YAML for you; every change can be reverted.

## Download

Get the archive for your system from the [Releases](https://github.com/SentientDragon5/SLIP/releases) page and unpack it: `SLIP-<version>-win64.zip` (`slip.exe`), `SLIP-<version>-linux64.tar.gz` (`slip`) or `SLIP-<version>-macos-arm64.zip` (`SLIP.app`). The example projects are in the `examples` folder beside the app.

**Requirements**
- Windows 10 or 11, 64-bit; Linux x86-64 with glibc 2.35 or newer (Ubuntu 22.04 or later) and X11 or XWayland; or macOS on Apple silicon.
- OpenGL 3.3. Windows falls back to built-in software rendering without it; Linux renders through Mesa.
- Linux: Qt needs `libxcb-cursor0` (`sudo apt install libxcb-cursor0` on Ubuntu).
- Optional: a Google Gemini API key for the chat assistant. The key is stored in the system's credential store (Windows Credential Manager, macOS Keychain, or the Linux Secret Service), never in project files.

The downloads are not signed. Windows SmartScreen may warn: choose "More info", then "Run anyway". macOS blocks the first launch: right-click `SLIP.app`, choose Open, then Open again.

## Projects

A project is a folder:

```
my_project/
    project.slip      the whole document as YAML
    textures/         images the project uses
    layers/           custom layer scripts (.py) and shaders (.frag)
    chat_hist.yaml    the chat transcript
```

"Texture" always means a raster image (pixels): an Output Texture (`type: output_texture`) renders and exports pixels, and texture variables are image files. An Output Vector (`type: output_vector`) holds shapes (Rect, Shape, Polygon, SDF Group, Group) and exports SVG.

## Run from source

Requires Python 3.10 to 3.12 (64-bit).

```
make install
make run
make build
```

`make build` builds for the system it runs on. `.github/workflows/release.yml` builds all three on GitHub: pushing a tag such as `v0.1.0` (matching `slip/__init__.py`) makes a draft release with the Windows, Linux and macOS archives.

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
| `Ctrl+D` | Duplicate the selected layers |
| `H` | Show / hide the selected layers |
| `W` / `G` / `R` / `S` (canvas) | Select / Move / Rotate / Scale tool; `G`, `R` and `S` also move, rotate or scale the selection by following the mouse (click or `Enter` confirms, `Esc` or right-click cancels) |
| `F1` | Layer reference |
| `Ctrl+Q` | Quit |

## Credits

Libraries and icons listed in [credits.md](credits.md).

SLIP uses Qt for Python (PySide6), licensed under the [LGPLv3](https://www.gnu.org/licenses/lgpl-3.0.html).
