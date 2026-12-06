// SLIP Brightness & Contrast Adjustment Shader: contrast scales tones about mid-gray
// by (1 + c) / (1 - c), brightness adds an offset; mixed with the input by the layer opacity.

uniform float u_brightness;
uniform float u_contrast;
uniform float u_opacity;

const float MID_GRAY = 128.0 / 255.0;

vec4 process(vec4 color, vec2 uv) {
    float contrast = clamp(u_contrast, -0.99, 0.99);
    float factor = (1.0 + contrast) / (1.0 - contrast);
    vec3 adjusted = clamp((color.rgb - MID_GRAY) * factor + MID_GRAY + u_brightness, 0.0, 1.0);
    return vec4(mix(color.rgb, adjusted, u_opacity), color.a);
}
