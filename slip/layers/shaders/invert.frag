// SLIP Invert Adjustment Shader.
// Mirrors InvertLayer.apply(): per-channel inversion blended by strength x
// opacity. out = v * (1 - 2b) + b reproduces both the CPU full-invert path
// (b = 1) and its partial LUT path (b < 1) exactly.

uniform float u_strength;
uniform float u_opacity;
uniform bool u_invert_r;
uniform bool u_invert_g;
uniform bool u_invert_b;

vec4 process(vec4 color, vec2 uv) {
    float blend = u_strength * u_opacity;
    float factor = 1.0 - 2.0 * blend;
    float r = color.r;
    float g = color.g;
    float b = color.b;
    if (u_invert_r) { r = r * factor + blend; }
    if (u_invert_g) { g = g * factor + blend; }
    if (u_invert_b) { b = b * factor + blend; }
    return vec4(quant8(r), quant8(g), quant8(b), color.a);
}
