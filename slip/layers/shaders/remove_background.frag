// SLIP Remove Background Adjustment Shader.
// Mirrors RemoveBackgroundLayer.apply(): Euclidean RGB distance from the key
// color gates the alpha channel with a feathered ramp, then RGB is re-clamped
// to the reduced alpha to stay premultiplied.

uniform vec3 u_key_color;   // normalized key RGB
uniform float u_tolerance;
uniform float u_feather;
uniform float u_opacity;

vec4 process(vec4 color, vec2 uv) {
    // Distance in 8-bit scale, exactly as the CPU metric computes it
    vec3 c8 = color.rgb * 255.0;
    vec3 k8 = u_key_color * 255.0;
    float dist = sqrt(dot(c8 - k8, c8 - k8)) / 441.673;

    float feather = max(0.001, u_feather);
    float mask = clamp((dist - u_tolerance) / feather, 0.0, 1.0);

    float a = color.a;
    float target = a * mask;
    float blended = a * (1.0 - u_opacity) + target * u_opacity;
    float a_out = quant8(blended);

    return vec4(
        quant8(min(color.r, a_out)),
        quant8(min(color.g, a_out)),
        quant8(min(color.b, a_out)),
        a_out
    );
}
