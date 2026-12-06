// SLIP Exposure Adjustment Shader: clip(x * 2^exposure + offset) ^ (1 / gamma) per channel,
// mixed with the input by the layer opacity.

uniform float u_exposure;
uniform float u_offset;
uniform float u_gamma;
uniform float u_opacity;

vec4 process(vec4 color, vec2 uv) {
    vec3 curved = pow(clamp(color.rgb * exp2(u_exposure) + u_offset, 0.0, 1.0), vec3(1.0 / max(0.001, u_gamma)));
    return vec4(mix(color.rgb, curved, u_opacity), color.a);
}
