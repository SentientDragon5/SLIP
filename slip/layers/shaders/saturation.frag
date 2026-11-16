// SLIP Saturation Adjustment Shader.
// Mirrors SaturationLayer.apply(): Rec.601 luminance interpolation with the
// layer opacity folded into the saturation factor.

uniform float u_saturation;
uniform float u_opacity;

vec4 process(vec4 color, vec2 uv) {
    float lum = 0.114 * color.b + 0.587 * color.g + 0.299 * color.r;
    float s = 1.0 + (u_saturation - 1.0) * u_opacity;
    return vec4(
        quant8(lum + s * (color.r - lum)),
        quant8(lum + s * (color.g - lum)),
        quant8(lum + s * (color.b - lum)),
        color.a
    );
}
