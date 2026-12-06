// SLIP Black Point Adjustment Shader: remaps [black_point, 1] to [0, 1], then lifts the
// darkest tones to the pedestal `lift`; mixed with the input by the layer opacity.

uniform float u_black_point;
uniform float u_lift;
uniform float u_opacity;

vec4 process(vec4 color, vec2 uv) {
    vec3 scaled = clamp((color.rgb - u_black_point) / max(0.001, 1.0 - u_black_point), 0.0, 1.0);
    vec3 lifted = clamp(scaled * (1.0 - u_lift) + u_lift, 0.0, 1.0);
    return vec4(mix(color.rgb, lifted, u_opacity), color.a);
}
