# SLIP Layer Reference

Generated from the layer classes by `python -m slip.layers.reference`; do not edit by hand.

Every layer in a project's YAML has a `type:` and accepts the properties of its class
and of the classes it inherits from. Project YAML omits properties that equal their
defaults. The same pages open inside SLIP with F1.

## Classes

- [Layer](class_layer.md): Base class for all SLIP layer types (raster, adjustment, vector, etc.).
  - [Black Point](class_black_point.md) (`blackpoint`): Adjustment layer controlling Black Point, Lift, and Shadow Roll-off.
  - [Brightness Contrast](class_brightness_contrast.md) (`brightness_contrast`): Adjustment layer for Brightness and Contrast with 256-entry lookup table.
  - [Color Grading](class_color_grading.md) (`color_grading`): 3-Way Color Grading adjustment layer with lift, gamma, gain, temperature, and tonal tints.
  - [Colorize](class_colorize.md) (`colorize`): Adjustment layer tinting luminance with a single target color.
  - [Dither](class_dither.md) (`dither`): Filter layer reducing the image below to a few dithered levels per channel.
  - [Exposure](class_exposure.md) (`exposure`): Adjustment layer controlling Exposure (EV), Offset, and Gamma.
  - [Guides](class_guides.md) (`guides`): Composition Guides layer rendering golden spirals, rule of thirds, diagonals, etc.
  - [Heightmap](class_heightmap.md) (`heightmap`): Adjustment layer converting input imagery to grayscale heightmap.
  - [Invert](class_invert.md) (`invert`): Adjustment layer for inverting color channels (negative effect).
  - [Normal Map](class_normal_map.md) (`normal_map`): Filter layer converting heightmap luminance into a tangent-space normal map.
  - [Outline](class_outline.md) (`outline`): Filter layer stroking the outline of the image below.
  - [Remove Background](class_remove_background.md) (`remove_background`): Filter layer keying out a specified background color with feathering.
  - [Saturation](class_saturation.md) (`saturation`): Adjustment layer controlling color saturation (0% grayscale to 300% boost).
  - [Skin Tone](class_skin_tone.md) (`skin_tone`): Warm skin-tone warmth/saturation adjustment in a targeted hue band.
  - [Tint](class_tint.md) (`tint`): Adjustment layer for tinting image tones with optional luminance preservation.
  - [Transform Layer](class_transform_layer.md): Abstract base layer with inherent dimensions, position, scale, and rotation.
    - [Crop](class_crop.md) (`crop`): Output transform layer defining the final crop window of the composite image.
      - [Horizon](class_horizon.md) (`horizon`): Rotates the layers below it to level the horizon and crops away the empty corners.
    - [Draw](class_draw.md) (`draw`): Pixels painted on the canvas with the brush, eraser, line and fill tools.
    - [Group](class_group.md) (`group`): Container layer acting as a folder for child layers, inheriting spatial transforms.
      - [SDF Group](class_sdf_group.md) (`sdf_group`): A group that merges its shape children into one smooth shape.
    - [Import Layer](class_import_layer.md) (`import`): Layer representing an imported raster image (PNG, JPG, JPEG) with background loading.
    - [Procedural Layer](class_procedural_layer.md): A layer generated from layer-local coordinates; its size defaults to the parent frame (the canvas).
      - [Filled Shape Layer](class_filled_shape_layer.md): A filled shape with an optional border and feathered edge.
        - [Polygon](class_polygon.md) (`polygon`): A filled polygon through `points`, each a fraction of the frame ([0, 0] top left, [1, 1] bottom right), so resizing the frame scales the outline. Edges may cross: the even-odd rule decides what is inside. Edit the vertices on the canvas with the Edit Points tool.
        - [Rect](class_rect.md) (`rect`): A filled rectangle; its size defaults to the parent frame (the canvas).
        - [Shape](class_shape.md) (`shape`): An ellipse or squircle filling the frame, or a regular polygon, star, hypocycloid, ring or cross centered in it (outer radius half the frame's short side, first corner pointing up).
      - [Noise](class_noise.md) (`noise`): Procedural noise or gradient mapped from `color_low` (0) to `color_high` (1).
    - [Render Texture](class_render_texture.md) (`render_texture`): Transformable layer drawing the live composite of a referenced Output Texture.
    - [Text](class_text.md) (`text`): Text in a style; fields set on the layer override the style's.
  - [Upscale](class_upscale.md) (`upscale`): Full-frame resample layer: scales the composite below it by scale_x/scale_y.
  - [Vibrance](class_vibrance.md) (`vibrance`): Adjustment layer: saturation weighted toward muted colors, sparing skin when boosting.
  - [Vignette](class_vignette.md) (`vignette`): Filter layer applying optical vignette shading towards image corners.
