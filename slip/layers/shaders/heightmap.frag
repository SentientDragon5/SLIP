// SLIP Heightmap Adjustment Shader.
// Mirrors HeightmapLayer.apply(): luminance conversion with invert and
// strength, opacity-blended against the original channels. The CPU op >= 1
// path truncates (astype) instead of rounding, so that branch mirrors it.

uniform float u_strength;
uniform bool u_invert;
uniform float u_opacity;

vec4 process(vec4 color, vec2 uv) {
    float lum = 0.114 * color.b + 0.587 * color.g + 0.299 * color.r;
    if (u_invert) {
        lum = 1.0 - lum;
    }
    lum = clamp(lum * u_strength, 0.0, 1.0);

    float op = u_opacity;
    float r, g, b;
    if (op < 1.0) {
        r = quant8(mix(color.r, lum, op));
        g = quant8(mix(color.g, lum, op));
        b = quant8(mix(color.b, lum, op));
    } else {
        // CPU writes lum.astype(uint8): truncation, not rounding
        r = floor(lum * 255.0) / 255.0;
        g = r;
        b = r;
    }
    return vec4(r, g, b, color.a);
}
