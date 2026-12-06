// SLIP Saturation Adjustment Shader.
// Rec.601 luminance interpolation with the
// layer opacity folded into the saturation factor.

uniform float u_saturation;
uniform float u_opacity;

vec4 process(vec4 color, vec2 uv) {
    float lum = rec601(color.rgb);
    float s = 1.0 + (u_saturation - 1.0) * u_opacity;
    return vec4(
        lum + s * (color.r - lum),
        lum + s * (color.g - lum),
        lum + s * (color.b - lum),
        color.a
    );
}
