// Warms the image: pushes red up and blue down.
//
// A SLIP custom layer in GLSL. It runs on the GPU and needs no trust, since a shader
// cannot read files or run programs. After editing, press Reload in the layer's inspector;
// a compile error shows there with its line number, and the layer changes nothing until
// it is fixed.
//
// @layer names the layer (its YAML type is lower case with underscores: my_layer).
// Each @prop is a field in the inspector and a YAML key, bound to uniform u_<name>:
//   // @prop <name> <float|int|bool|color> <default> [min=..] [max=..] [step=..] "description"
// A color is a vec3 (RGB) or vec4 (RGBA) uniform. u_opacity is the layer's opacity.
//
// process() gets the color below, premultiplied RGBA in [0, 1] (color at most alpha), and
// uv, the pixel's position in [0, 1] from the bottom left. Sample other pixels with
// texture(u_source, uv). SLIP clips the result to valid premultiplied color.
// Helpers: rec601(rgb) is luma, hue_and_saturation(rgb) gives HSV hue and saturation.

// @layer My Layer
// @prop warmth float 0.2 min=0 max=1 "How far red goes up and blue goes down."

uniform float u_warmth;
uniform float u_opacity;

vec4 process(vec4 color, vec2 uv) {
    vec3 warmed = color.rgb + vec3(1.0, 0.0, -1.0) * u_warmth * 0.2 * color.a;
    return vec4(mix(color.rgb, warmed, u_opacity), color.a);
}
