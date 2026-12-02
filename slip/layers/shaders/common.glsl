// SLIP common shader preamble: concatenated before each layer's process() body.
// Contract: every adjustment layer shader defines `vec4 process(vec4 color, vec2 uv)`.
// `color` is premultiplied logical RGBA; `uv` is in GL texture space of the
// accumulated buffer (identity for full-screen passes).

uniform sampler2D u_source;
out vec4 frag_color;

vec2 frag_uv() {
    return gl_FragCoord.xy / vec2(textureSize(u_source, 0));
}

// The accumulation attachment holds logical RGBA (passes write logical), so
// sampling it directly yields logical RGBA. Only raster layer textures uploaded
// from QImage bytes are stored-BGRA and need a .bgra swizzle at their own
// sample site.
vec4 source_rgba() {
    return texture(u_source, frag_uv());
}

// Attachment stores logical RGBA; write through unchanged.
vec4 output_stored(vec4 rgba) {
    return rgba;
}

// Quantize a normalized channel to 8-bit precision with round-half-up,
// mirroring the CPU path's np.clip(v * 255 + 0.5).astype(uint8). The GPU
// framebuffer is RGBA8, so rounding here (instead of at hardware write time)
// keeps CPU/GPU parity deterministic.
float quant8(float v) {
    return floor(clamp(v, 0.0, 1.0) * 255.0 + 0.5) / 255.0;
}

// Rec.601 luma weights. Single source of truth shared with the CPU layers in
// slip/layers/image_math.py; both paths read the same constants.
float rec601(vec3 rgb) {
    return 0.299 * rgb.r + 0.587 * rgb.g + 0.114 * rgb.b;
}
