// SLIP Generic 256-Entry LUT Adjustment Shader.
// The LUT is computed on the Python side (shared with the CPU path) and uploaded
// as an R8 texture, so results match the CPU renderer exactly. Used by Exposure,
// Brightness Contrast, and BlackPoint.

uniform sampler2D u_lut;

vec4 process(vec4 color, vec2 uv) {
    // color channels are normalized [0,1]; map byte index i to texel center (i + 0.5)/256
    float b = texture(u_lut, vec2((color.b * 255.0 + 0.5) / 256.0, 0.5)).r;
    float g = texture(u_lut, vec2((color.g * 255.0 + 0.5) / 256.0, 0.5)).r;
    float r = texture(u_lut, vec2((color.r * 255.0 + 0.5) / 256.0, 0.5)).r;
    return vec4(r, g, b, color.a);
}
