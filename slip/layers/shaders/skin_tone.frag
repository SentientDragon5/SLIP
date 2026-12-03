// SLIP Skin Tone Adjustment Shader.
// Mirrors SkinToneLayer._select_and_adjust(): a warm-hue band selects pixels,
// then saturation is boosted and a subtle warm push is applied.

uniform float u_hue_center;
uniform float u_hue_range;
uniform float u_min_saturation;
uniform float u_saturation;
uniform float u_warmth;
uniform float u_strength;
uniform float u_opacity;

vec4 process(vec4 color, vec2 uv) {
    vec3 c = color.rgb;
    float mx = max(c.r, max(c.g, c.b));
    float mn = min(c.r, min(c.g, c.b));
    float delta = mx - mn;
    float safe = max(delta, 1e-6);

    float hue = 0.0;
    if (delta > 1e-6) {
        if (mx == c.r) hue = mod((c.g - c.b) / safe, 6.0);
        else if (mx == c.g) hue = (c.b - c.r) / safe + 2.0;
        else hue = (c.r - c.g) / safe + 4.0;
        hue *= 60.0;
    }
    float sat = delta / max(mx, 1e-6);

    float dist = abs(mod(hue - u_hue_center + 180.0, 360.0) - 180.0);
    float band = clamp(1.0 - dist / max(u_hue_range, 1.0), 0.0, 1.0);
    float smooth_band = band * band * (3.0 - 2.0 * band);
    float gate_width = max(0.05, 0.4 - u_min_saturation);
    float sat_gate = clamp((sat - u_min_saturation) / gate_width, 0.0, 1.0);
    float w = smooth_band * sat_gate * u_strength;

    float lum = rec601(c);
    vec3 adjusted = lum + (c - lum) * (1.0 + u_saturation * w);
    adjusted.r += u_warmth * 0.12 * w;
    adjusted.b -= u_warmth * 0.12 * w;
    adjusted = clamp(adjusted, 0.0, 1.0);

    return vec4(
        quant8(mix(color.r, adjusted.r, u_opacity)),
        quant8(mix(color.g, adjusted.g, u_opacity)),
        quant8(mix(color.b, adjusted.b, u_opacity)),
        color.a
    );
}
