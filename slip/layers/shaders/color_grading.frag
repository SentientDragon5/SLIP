// SLIP Color Grading Adjustment Shader.
// Mirrors ColorGradingLayer.apply() full path: lift/gamma/gain tonal curve,
// warm/cool temperature shift, and luminance-weighted shadow/highlight tints.

uniform float u_lift;
uniform float u_gamma;
uniform float u_gain;
uniform float u_temperature;
uniform vec3 u_shadows_tint;      // normalized
uniform vec3 u_highlights_tint;   // normalized
uniform bool u_has_shadow_tint;   // shadows_tint differs from black
uniform bool u_has_high_tint;     // highlights_tint differs from white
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
    if (u_has_shadow_tint || u_has_high_tint) {
        float lum = 0.299 * r + 0.587 * g + 0.114 * b;
        if (u_has_shadow_tint) {
            float w = pow(clamp(1.0 - lum, 0.0, 1.0), 2.0);
            r = clamp(r + (u_shadows_tint.r - lum) * w * 0.5, 0.0, 1.0);
            g = clamp(g + (u_shadows_tint.g - lum) * w * 0.5, 0.0, 1.0);
            b = clamp(b + (u_shadows_tint.b - lum) * w * 0.5, 0.0, 1.0);
        }
        if (u_has_high_tint) {
            float w = pow(clamp(lum, 0.0, 1.0), 2.0);
            r = clamp(r + (u_highlights_tint.r - lum) * w * 0.5, 0.0, 1.0);
            g = clamp(g + (u_highlights_tint.g - lum) * w * 0.5, 0.0, 1.0);
            b = clamp(b + (u_highlights_tint.b - lum) * w * 0.5, 0.0, 1.0);
        }
    }

    // 4. Layer opacity blend
    float op = u_opacity;
    return vec4(
        quant8(mix(color.r, r, op)),
        quant8(mix(color.g, g, op)),
        quant8(mix(color.b, b, op)),
        color.a
    );
}
