// SLIP Colorize Adjustment Shader.
// Mirrors ColorizeLayer.apply(): blend toward the luminance-weighted tint color.

uniform vec3 u_color;       // normalized target RGB
uniform float u_strength;
uniform float u_opacity;

vec4 process(vec4 color, vec2 uv) {
    float lum = rec601(color.rgb);
    float blend = u_strength * u_opacity;
    vec3 tinted = lum * u_color;
    return vec4(
        quant8(color.r * (1.0 - blend) + tinted.r * blend),
        quant8(color.g * (1.0 - blend) + tinted.g * blend),
        quant8(color.b * (1.0 - blend) + tinted.b * blend),
        color.a
    );
}
