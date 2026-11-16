// SLIP Tint Adjustment Shader.
// Mirrors TintLayer.apply(): blend toward a tint color with optional
// luminosity preservation (tint scaled by original luminance).

uniform vec3 u_color;       // normalized tint RGB
uniform float u_strength;
uniform float u_opacity;
uniform bool u_preserve_luminosity;

vec4 process(vec4 color, vec2 uv) {
    float blend = u_strength * u_opacity;
    vec3 tinted = u_color;
    if (u_preserve_luminosity) {
        float orig_lum = 0.114 * color.b + 0.587 * color.g + 0.299 * color.r;
        // CPU tint_lum is max(1.0, weights - tint_u8); normalized equivalent
        float tint_lum = max(1.0 / 255.0, 0.114 * u_color.b + 0.587 * u_color.g + 0.299 * u_color.r);
        tinted = clamp((orig_lum / tint_lum) * u_color, 0.0, 1.0);
    }
    return vec4(
        quant8(color.r * (1.0 - blend) + tinted.r * blend),
        quant8(color.g * (1.0 - blend) + tinted.g * blend),
        quant8(color.b * (1.0 - blend) + tinted.b * blend),
        color.a
    );
}
