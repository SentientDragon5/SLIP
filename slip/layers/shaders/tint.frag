// SLIP Tint Adjustment Shader.
// Blend toward a tint color with optional
// luminosity preservation (tint scaled by original luminance).

uniform vec3 u_color;       // normalized tint RGB
uniform float u_strength;
uniform float u_opacity;
uniform bool u_preserve_luminosity;

vec4 process(vec4 color, vec2 uv) {
    float blend = u_strength * u_opacity;
    vec3 tinted = u_color;
    if (u_preserve_luminosity) {
        float orig_lum = rec601(color.rgb);
        float tint_lum = max(1.0 / 255.0, rec601(u_color));
        tinted = clamp((orig_lum / tint_lum) * u_color, 0.0, 1.0);
    }
    return vec4(
        color.r * (1.0 - blend) + tinted.r * blend,
        color.g * (1.0 - blend) + tinted.g * blend,
        color.b * (1.0 - blend) + tinted.b * blend,
        color.a
    );
}
