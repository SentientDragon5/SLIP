// SLIP Vibrance Adjustment Shader.
// Mirrors VibranceLayer._vibrant(): saturation weighted by how muted a color is,
// a boost held back on skin hues, with the layer opacity folded into the amount.

uniform float u_amount;  // vibrance / 100 * opacity
uniform float u_skin_hue;
uniform float u_skin_half_width;
uniform float u_skin_protection;

vec4 process(vec4 color, vec2 uv) {
    vec3 c = color.rgb;
    vec2 hue_sat = hue_and_saturation(c);
    float weight = 1.0 - hue_sat.y;
    if (u_amount > 0.0) {
        weight *= 1.0 - u_skin_protection * hue_band_weight(hue_sat.x, u_skin_hue, u_skin_half_width);
    }
    float lum = rec601(c);
    float s = 1.0 + u_amount * weight;
    return vec4(
        quant8(lum + s * (c.r - lum)),
        quant8(lum + s * (c.g - lum)),
        quant8(lum + s * (c.b - lum)),
        color.a
    );
}
