// SLIP Heightmap Adjustment Shader.
// Luminance with invert and strength, mixed with the input by the layer opacity.

uniform float u_strength;
uniform bool u_invert;
uniform float u_opacity;

vec4 process(vec4 color, vec2 uv) {
    float lum = rec601(color.rgb);
    if (u_invert) {
        lum = 1.0 - lum;
    }
    lum = clamp(lum * u_strength, 0.0, 1.0);

    return vec4(mix(color.rgb, vec3(lum), u_opacity), color.a);
}
