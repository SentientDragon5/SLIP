// SLIP Remove Background Adjustment Shader.
// Euclidean RGB distance from the key color (0..1) gates the alpha channel with a feathered ramp, then RGB is re-clamped
// to the reduced alpha to stay premultiplied.

uniform vec3 u_key_color;   // normalized key RGB
uniform float u_tolerance;
uniform float u_feather;
uniform float u_opacity;

vec4 process(vec4 color, vec2 uv) {
    float dist = length(color.rgb - u_key_color) / sqrt(3.0);

    float feather = max(0.001, u_feather);
    float mask = clamp((dist - u_tolerance) / feather, 0.0, 1.0);

    float a = color.a;
    float target = a * mask;
    float blended = a * (1.0 - u_opacity) + target * u_opacity;
    float a_out = blended;

    return vec4(
        min(color.r, a_out),
        min(color.g, a_out),
        min(color.b, a_out),
        a_out
    );
}
