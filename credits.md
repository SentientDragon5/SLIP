# Credits & Acknowledgments

SLIP (Scriptable Layered Image Processor) is built with open-source technologies, libraries, and design paradigms inspired by industry-standard creative tools.

---

## Third-Party Libraries & Frameworks

### **Qt / PySide6**
- **Author/Maintainer**: The Qt Company & Qt Project Contributors
- **Website**: [https://www.qt.io/](https://www.qt.io/)
- **License**: LGPLv3 / Commercial
- **Usage**: Core GUI application framework, dockable window management, graphics scene/view architecture, and SVG rendering.

### NumPy
- **Author/Maintainer**: NumPy Developers
- **Website**: [https://numpy.org/](https://numpy.org/)
- **License**: BSD 3-Clause License
- **Usage**: High-performance vectorized numerical operations, 256-level lookup table (LUT) processing for real-time exposure, offset, and gamma color transformations.

### Google Gemini API (`google-genai`)
- **Author/Maintainer**: Google LLC
- **Website**: [https://ai.google.dev/](https://ai.google.dev/)
- **License**: Apache 2.0 (client library); API use subject to Google's terms
- **Usage**: Optional `slip/chat/` panel sends the project YAML to `gemini-3.8-flash` for editing suggestions. The panel is isolated and can be removed without affecting the rest of SLIP.

### keyring
- **Author/Maintainer**: The keyring developers
- **Website**: [https://github.com/jaraco/keyring](https://github.com/jaraco/keyring)
- **License**: MIT License
- **Usage**: Stores the Gemini API key in the OS-native credential manager (Windows Credential Manager, macOS Keychain, Secret Service).

---

## Iconography & Visual Assets

### **Lucide & Feather Icons**
- **Authors**: Cole Bemis & Lucide Project Contributors
- **Website**: [https://lucide.dev/](https://lucide.dev/) | [https://feathericons.com/](https://feathericons.com/)
- **License**: MIT License
- **Usage**: Clean vector SVG path geometry used in `slip/ui/icons.py` for layer visibility eyes, aspect ratio chain links, reset indicators, chevron arrows, and layer type markers.

---

## Design Inspirations

### Godot Engine
- **Website**: [https://godotengine.org/](https://godotengine.org/)
- **License**: MIT License
- **Usage**: Inspiration only (no code copied): Control-node anchors and their preset grid (point and stretch presets), pivot handling, and the inspector's reset arrows and Vector2 fields.

### Signed distance functions (Inigo Quilez)
- **Website**: [https://iquilezles.org/articles/distfunctions2d/](https://iquilezles.org/articles/distfunctions2d/)
- **Usage**: Distance formulas: the Rect layer's Round bevel (rounded box), the Shape layer's ellipse approximation and the Polygon layer's polygon distance (sdPolygon).

### Simplex noise (Stefan Gustavson)
- **Reference**: "Simplex noise demystified" (2005) and his public-domain GLSL implementations
- **Usage**: The skew/unskew lattice and corner falloff of the Noise layer's Simplex type (reimplemented, no code copied).

### PCG random number generation (Melissa O'Neill)
- **Website**: [https://www.pcg-random.org/](https://www.pcg-random.org/)
- **Usage**: The integer hash (PCG-style permute) that gives the Noise layer identical seeds on the CPU and GPU.

### Noise parameters (Godot FastNoiseLite, Blender texture nodes)
- **Usage**: Inspiration only (no code copied): the Noise layer's parameter set (fractal types, lacunarity, gain, domain warp, Voronoi jitter and distance metrics, seamless).

### Wrap modes (Blender image extension, Godot texture repeat)
- **Usage**: Inspiration only (no code copied): the Clip / Repeat / Mirror wrap choices for what a layer shows outside its frame.

### Draw layer (Aseprite, Substance Painter, MyPaint, Krita)
- **Usage**: Inspiration only (no code copied): Aseprite's tool shortcuts (B brush, E eraser, L line, F fill, Shift+click lines, X swap colors), Substance Painter's tool options bar, and MyPaint / Krita's sparse 64x64 tile storage with changed-tile undo. Lines use Bresenham's algorithm; the move, brush, eraser, paint bucket and swap tool icons follow Lucide.
