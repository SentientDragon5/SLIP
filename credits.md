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
- **Usage**: Image analysis for layer actions (auto crop, horizon detection), Python custom layers, and output format conversion.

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

### Lucide & Feather Icons
- **Authors**: Cole Bemis & Lucide Project Contributors
- **Website**: [https://lucide.dev/](https://lucide.dev/) | [https://feathericons.com/](https://feathericons.com/)
- **License**: MIT License
- **Usage**: Clean vector SVG path geometry used in `slip/ui/icons.py` for layer visibility eyes, aspect ratio chain links, reset indicators, chevron arrows, and layer type markers.

### **Affinity Text Styles (Inspiration)**
- **Usage**: Inspiration only (no code copied): text styles as reusable named sets of character attributes (font, size, color, outline, shadow) whose values a text layer inherits and may override per field. The text layer icon follows Lucide's `type` icon.

### **Adobe Lightroom Vibrance (Inspiration)**
- **Usage**: Inspiration only (no code copied): a -100 to +100 saturation control weighted toward muted colors that spares already-vivid colors and skin tones (`slip/layers/vibrance_layer.py`). The weighting and skin-protection math are SLIP's own.


### **Inigo Quilez's Distance Function Articles (Inspiration)**
- **Website**: [https://iquilezles.org/articles/](https://iquilezles.org/articles/)
- **Usage**: The ellipse distance approximation in `slip/layers/shaders/shape.frag` and the polynomial smooth minimum that SDF groups use to blend their shapes (`smooth_union` in `slip/core/gpu_engine.py`).
