# SLIP Layer Reference

Generated from the layer classes by `python -m slip.layers.reference`; do not edit by hand.

Project YAML omits properties that equal their defaults.

## Common properties

Every layer accepts these keys.

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `name` | text | `""` | - | Unique layer name within its output; edits match layers by name. |
| `type` | text | `""` | - | Layer type identifier (see the layer list). |
| `visible` | bool | `true` | - | Whether the layer contributes to the composite. |
| `opacity` | float | `1.0` | 0 to 1 | Blend strength of the layer over the layers below. |
| `blend_mode` | choice | `Normal` | Normal, Multiply, Screen, Overlay, Darken, Lighten | How the layer combines with the layers below. |

## Import Layer

YAML type: `import`

Layer representing an imported raster image (PNG, JPG, JPEG) with background loading.

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `x` | float | `0.0` | - | Horizontal offset in pixels. Usually written as position: [x, y]. |
| `y` | float | `0.0` | - | Vertical offset in pixels. Usually written as position: [x, y]. |
| `scale_x` | float | `1.0` | 0.01 to 1000 | Horizontal scale. Usually written as scale: [x, y]. |
| `scale_y` | float | `1.0` | 0.01 to 1000 | Vertical scale. Usually written as scale: [x, y]. |
| `rotation` | float | `0.0` | -360 to 360 deg | Rotation in degrees. |

Additional YAML keys:

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `position` | vector2 | `[0.0, 0.0]` | - | Offset in pixels as [x, y]. |
| `scale` | vector2 | `[1.0, 1.0]` | - | Scale as [x, y], or one number for both. |
| `path` | text | `""` | - | Image file to load, relative to the project or absolute. |
| `file_path` | text | `""` | - | Older spelling of 'path'. |

## Group

YAML type: `group`

Container layer acting as a folder for child layers, inheriting spatial transforms.

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `x` | float | `0.0` | - | Horizontal offset in pixels. Usually written as position: [x, y]. |
| `y` | float | `0.0` | - | Vertical offset in pixels. Usually written as position: [x, y]. |
| `scale_x` | float | `1.0` | 0.01 to 1000 | Horizontal scale. Usually written as scale: [x, y]. |
| `scale_y` | float | `1.0` | 0.01 to 1000 | Vertical scale. Usually written as scale: [x, y]. |
| `rotation` | float | `0.0` | -360 to 360 deg | Rotation in degrees. |

Additional YAML keys:

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `position` | vector2 | `[0.0, 0.0]` | - | Offset in pixels as [x, y]. |
| `scale` | vector2 | `[1.0, 1.0]` | - | Scale as [x, y], or one number for both. |
| `layers` | list | `[]` | - | Child layers, topmost first, in the same format as an output's layers. |
| `expanded` | bool | `true` | - | Whether the group is unfolded in the Layer Hierarchy. |
| `is_expanded` | bool | `true` | - | Older spelling of 'expanded'. |

## Crop

YAML type: `crop`

Output transform layer defining the final crop window of the composite image.

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `x` | float | `0.0` | - | Horizontal offset in pixels. Usually written as position: [x, y]. |
| `y` | float | `0.0` | - | Vertical offset in pixels. Usually written as position: [x, y]. |
| `scale_x` | float | `1.0` | 0.01 to 1000 | Horizontal scale. Usually written as scale: [x, y]. |
| `scale_y` | float | `1.0` | 0.01 to 1000 | Vertical scale. Usually written as scale: [x, y]. |
| `rotation` | float | `0.0` | -360 to 360 deg | Rotation in degrees. |
| `aspect_preset` | choice | `Freeform` | Freeform, 1:1 (Square), 16:9 (Widescreen), 4:3 (Standard), 3:2 (Classic 35mm), 9:16 (Vertical) | Aspect ratio the crop box is locked to. |
| `dim_opacity` | float | `0.4` | 0 to 1 | How strongly the area outside the crop is dimmed in the viewport. |

Additional YAML keys:

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `position` | vector2 | `[0.0, 0.0]` | - | Offset in pixels as [x, y]. |
| `scale` | vector2 | `[1.0, 1.0]` | - | Scale as [x, y], or one number for both. |
| `width` | int | `0` | >= 0 | Crop window width in pixels (0 uses the document width). |
| `height` | int | `0` | >= 0 | Crop window height in pixels (0 uses the document height). |

## Upscale

YAML type: `upscale`

Full-frame resample layer: scales the composite below it by scale_x/scale_y.

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `scale_x` | float | `1.0` | 0.01 to 100 | Horizontal resample factor for the composite below. |
| `scale_y` | float | `1.0` | 0.01 to 100 | Vertical resample factor for the composite below. |
| `filter` | choice | `Smooth` | Smooth, Nearest | Resampling filter: Smooth interpolates, Nearest keeps hard pixels. |

## Render Texture

YAML type: `render_texture`

Transformable layer drawing the live composite of a referenced Output Texture.

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `x` | float | `0.0` | - | Horizontal offset in pixels. Usually written as position: [x, y]. |
| `y` | float | `0.0` | - | Vertical offset in pixels. Usually written as position: [x, y]. |
| `scale_x` | float | `1.0` | 0.01 to 1000 | Horizontal scale. Usually written as scale: [x, y]. |
| `scale_y` | float | `1.0` | 0.01 to 1000 | Vertical scale. Usually written as scale: [x, y]. |
| `rotation` | float | `0.0` | -360 to 360 deg | Rotation in degrees. |
| `output_name` | text | `""` | - | Name of the output texture rendered into this layer (a prefab instance). |
| `overrides` | mapping | `{}` | - | Per-layer property overrides for the instanced output: {layer name: {property: value}}. |

Additional YAML keys:

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `position` | vector2 | `[0.0, 0.0]` | - | Offset in pixels as [x, y]. |
| `scale` | vector2 | `[1.0, 1.0]` | - | Scale as [x, y], or one number for both. |

## Exposure

YAML type: `exposure`

Adjustment layer controlling Exposure (EV), Offset, and Gamma.

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `exposure` | float | `0.0` | -10 to 10 EV | Brightness in photographic stops; +1 doubles the light, -1 halves it. |
| `offset` | float | `0.0` | -1 to 1 | Adds a constant to every channel, moving the black level. |
| `gamma` | float | `1.0` | 0.01 to 10 | Midtone curve; values above 1 brighten midtones, below 1 darken them. |

## Saturation

YAML type: `saturation`

Adjustment layer controlling color saturation (0% grayscale to 300% boost).

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `saturation` | float | `1.0` | 0 to 5x | Color intensity multiplier: 0 is grayscale, 1 unchanged, above 1 boosted. |

## Colorize

YAML type: `colorize`

Adjustment layer tinting luminance with a single target color.

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `color` | color | `#4C8BF5` | - | Target color the image luminance is mapped onto. |
| `strength` | float | `1.0` | 0 to 1 | Mix between the original (0) and fully colorized (1) image. |

## Remove Background

YAML type: `remove_background`

Filter layer keying out a specified background color with feathering.

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `key_color` | color | `#FFFFFF` | - | Background color made transparent. |
| `tolerance` | float | `0.15` | 0 to 1 | How far a color may be from the key color and still be removed. |
| `feather` | float | `0.05` | 0 to 0.5 | Width of the soft edge between removed and kept areas. |

## Color Grading

YAML type: `color_grading`

3-Way Color Grading adjustment layer with lift, gamma, gain, temperature, and tonal tints.

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `lift` | float | `0.0` | -0.5 to 0.5 | Raises or lowers the shadows. |
| `gamma` | float | `1.0` | 0.2 to 3 | Midtone curve; above 1 brightens midtones. |
| `gain` | float | `1.0` | 0 to 3 | Multiplies the highlights. |
| `temperature` | float | `0.0` | -1 to 1 | Cool/blue (negative) to warm/amber (positive) white balance shift. |
| `shadows_tint` | color | `#000000` | - | Color pushed into the shadows (black is neutral). |
| `highlights_tint` | color | `#FFFFFF` | - | Color pushed into the highlights (white is neutral). |

## Skin Tone

YAML type: `skin_tone`

Warm skin-tone warmth/saturation adjustment in a targeted hue band.

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `hue_center` | float | `25.0` | 0 to 360 | Center of the targeted hue band, in degrees on the color wheel. |
| `hue_range` | float | `40.0` | 1 to 180 | Width of the targeted hue band, in degrees. |
| `min_saturation` | float | `0.15` | 0 to 1 | Pixels less saturated than this are left alone. |
| `saturation` | float | `0.3` | -1 to 2 | Saturation change inside the band (negative reduces). |
| `warmth` | float | `0.25` | -1 to 1 | Shift toward warm (positive) or cool (negative) inside the band. |
| `strength` | float | `1.0` | 0 to 2 | Overall amount of the adjustment. |

## Tint

YAML type: `tint`

Adjustment layer for tinting image tones with optional luminance preservation.

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `color` | color | `#4C8BF5` | - | Color blended into the image. |
| `strength` | float | `0.5` | 0 to 1 | How strongly the tint color is mixed in. |
| `preserve_luminosity` | bool | `true` | - | Keep each pixel's original brightness while tinting. |

## Brightness Contrast

YAML type: `brightness_contrast`

Adjustment layer for Brightness and Contrast with 256-entry lookup table.

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `brightness` | float | `0.0` | -1 to 1 | Shifts all tones lighter (positive) or darker (negative). |
| `contrast` | float | `0.0` | -1 to 1 | Spreads tones away from (positive) or toward (negative) mid-gray. 0 leaves the image unchanged. |

## Invert

YAML type: `invert`

Adjustment layer for inverting color channels (negative effect).

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `strength` | float | `1.0` | 0 to 1 | Mix between the original (0) and fully inverted (1) image. |
| `invert_r` | bool | `true` | - | Invert the red channel. |
| `invert_g` | bool | `true` | - | Invert the green channel. |
| `invert_b` | bool | `true` | - | Invert the blue channel. |

## Vignette

YAML type: `vignette`

Filter layer applying optical vignette shading towards image corners.

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `amount` | float | `0.6` | -1 to 1 | Edge shading strength: positive darkens toward the color, negative lightens. |
| `radius` | float | `0.8` | 0.05 to 2.5 | Size of the unshaded center area, relative to the image. |
| `softness` | float | `0.5` | 0.01 to 1 | How gradual the transition from center to edge is. |
| `roundness` | float | `0.0` | -1 to 1 | -1 follows the image rectangle, +1 is a perfect circle. |
| `feather` | float | `0.5` | 0.01 to 1 | Steepness of the falloff curve. |
| `color` | color | `#000000` | - | Color the edges fade toward. |

## guides

YAML type: `guides`

Composition Guides layer rendering golden spirals, rule of thirds, diagonals, etc.

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `show_rule_of_thirds` | bool | `true` | - | Draw the rule-of-thirds grid. |
| `show_third_points` | bool | `true` | - | Mark the four thirds focal points. |
| `show_golden_ratio` | bool | `false` | - | Draw the golden ratio (phi) grid. |
| `show_golden_spiral` | bool | `false` | - | Draw the golden (Fibonacci) spiral. |
| `spiral_orientation` | choice | `Top-Left` | Top-Left, Top-Right, Bottom-Left, Bottom-Right | Corner the golden spiral starts from. |
| `show_center_cross` | bool | `false` | - | Draw a cross through the center. |
| `show_diagonals` | bool | `false` | - | Draw the harmonic diagonals. |
| `show_harmonic_armature` | bool | `false` | - | Draw the harmonic armature. |
| `guide_color` | color | `#4A9EFF` | - | Color of the guide lines. |
| `line_style` | choice | `Solid` | Solid, Dashed, Dotted | Stroke style of the guide lines. |
| `line_width` | int | `1` | 1 to 10 | Guide line thickness in pixels. |

## Horizon

YAML type: `horizon`

Non-rendering guide layer that can level the final output composite.

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `angle` | float | `0.0` | -90 to 90 deg | Horizon tilt in degrees; the output is rotated by this to level it. |
| `manual` | bool | `false` | - | Keep the set angle instead of updating it from detection. |
| `guide_visible` | bool | `true` | - | Show the horizon guide line on the canvas. |
| `apply_to_output` | bool | `true` | - | Level the output (overrides the output rotation). |
| `guide_color` | color | `#4C8BF5` | - | Color of the guide line. |

## BlackPoint

YAML type: `blackpoint`

Adjustment layer controlling Black Point, Lift, and Shadow Roll-off.

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `black_point` | float | `0.0` | -0.5 to 0.5 | Shadow threshold: raises (crushes) or lowers the point that maps to black. |
| `lift` | float | `0.0` | -0.5 to 0.5 | Minimum output level (pedestal) applied to the darkest tones. |

## Normal Map

YAML type: `normal_map`

Filter layer converting heightmap luminance into a tangent-space normal map.

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `strength` | float | `2.0` | 0 to 10 | Bump intensity: how steep the surface slopes from the height values are. |
| `invert_x` | bool | `false` | - | Flip the X (red) direction. |
| `invert_y` | bool | `false` | - | Flip the Y (green) direction; enable for DirectX-style normal maps. |

## Heightmap

YAML type: `heightmap`

Adjustment layer converting input imagery to grayscale heightmap.

| Property | Type | Default | Range | Description |
|---|---|---|---|---|
| `strength` | float | `1.0` | 0 to 5 | Scale applied to the grayscale height values. |
| `invert` | bool | `false` | - | Treat dark areas as high instead of low. |
