// SLIP Vibrance Adjustment Shader.
// Saturation weighted by how muted a color is, a boost held back on skin hues,
// with the layer opacity folded into the amount.

uniform float u_vibrance;  // -100..100
uniform float u_opacity;

const float SKIN_HUE = 25.0;             // degrees: the orange of skin, as in Skin Tone's default band
const float SKIN_HUE_HALF_WIDTH = 40.0;  // degrees
const float SKIN_PROTECTION = 0.5;       // share of a boost held back on skin hues

vec4 process(vec4 color, vec2 uv) {
    float amount = u_vibrance / 100.0 * u_opacity;
    vec3 c = color.rgb;
    vec2 hue_sat = hue_and_saturation(c);
    float weight = 1.0 - hue_sat.y;
    if (amount > 0.0) {
        weight *= 1.0 - SKIN_PROTECTION * hue_band_weight(hue_sat.x, SKIN_HUE, SKIN_HUE_HALF_WIDTH);
    }
    float lum = rec601(c);
    float s = 1.0 + amount * weight;
    return vec4(
        lum + s * (c.r - lum),
        lum + s * (c.g - lum),
        lum + s * (c.b - lum),
        color.a
    );
}
