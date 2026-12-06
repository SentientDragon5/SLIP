// SLIP Color Grading Adjustment Shader.
// Lift/gamma/gain tonal curve,
// warm/cool temperature shift, and luminance-weighted shadow/highlight tints.

uniform float u_lift;
uniform float u_gamma;
uniform float u_gain;
uniform float u_temperature;
uniform vec3 u_shadows_tint;      // black: no shadow tint
uniform vec3 u_highlights_tint;   // white: no highlight tint
uniform float u_opacity;

vec4 process(vec4 color, vec2 uv) {
    float r = color.r;
    float g = color.g;
    float b = color.b;

    // 1. Lift, Gamma, Gain tonal curve
    float inv_gamma = 1.0 / u_gamma;
    r = pow(clamp(r * u_gain + u_lift, 0.0, 1.0), inv_gamma);
    g = pow(clamp(g * u_gain + u_lift, 0.0, 1.0), inv_gamma);
    b = pow(clamp(b * u_gain + u_lift, 0.0, 1.0), inv_gamma);

    // 2. Temperature (warm: +R -B, cool: -R +B); zero shift is a no-op
    float temp_shift = u_temperature * 0.15;
    r = clamp(r + temp_shift, 0.0, 1.0);
    b = clamp(b - temp_shift, 0.0, 1.0);

    // 3. Tonal tints, weighted strongest at the matching luminance extreme
    bool has_shadow_tint = u_shadows_tint != vec3(0.0);
    bool has_high_tint = u_highlights_tint != vec3(1.0);
    if (has_shadow_tint || has_high_tint) {
        float lum = rec601(vec3(r, g, b));
        if (has_shadow_tint) {
            float w = pow(clamp(1.0 - lum, 0.0, 1.0), 2.0);
            r = clamp(r + (u_shadows_tint.r - lum) * w * 0.5, 0.0, 1.0);
            g = clamp(g + (u_shadows_tint.g - lum) * w * 0.5, 0.0, 1.0);
            b = clamp(b + (u_shadows_tint.b - lum) * w * 0.5, 0.0, 1.0);
        }
        if (has_high_tint) {
            float w = pow(clamp(lum, 0.0, 1.0), 2.0);
            r = clamp(r + (u_highlights_tint.r - lum) * w * 0.5, 0.0, 1.0);
            g = clamp(g + (u_highlights_tint.g - lum) * w * 0.5, 0.0, 1.0);
            b = clamp(b + (u_highlights_tint.b - lum) * w * 0.5, 0.0, 1.0);
        }
    }

    // 4. Layer opacity blend
    float op = u_opacity;
    return vec4(
        mix(color.r, r, op),
        mix(color.g, g, op),
        mix(color.b, b, op),
        color.a
    );
}
