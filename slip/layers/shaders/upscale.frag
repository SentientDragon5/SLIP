// SLIP Upscale Adjustment Shader.
// Mirrors UpscaleLayer.render(): resample the accumulated composite about the
// canvas centre. The destination was cleared by the CPU path before drawing, so
// transparent is written outside the resampled source rect. The fullscreen pass
// reads u_source at the inverse-scaled coordinate; Nearest uses a direct fetch
// (the accumulation texture is NEAREST), Smooth does manual bilinear on the
// premultiplied channels so no extra LINEAR texture copy is needed.

uniform vec2 u_scale;
uniform bool u_nearest;
uniform float u_opacity;

vec4 sample_nearest(vec2 uv, vec2 size) {
    // Qt's FastTransformation indexes the source with floor(dx / scale).
    // texelFetch at floor(uv * size) reproduces that exactly (fragcoord
    // centres land at dx + 0.5, so no extra rounding is needed).
    // A tiny epsilon absorbs float error at exact texel boundaries (the bottom
    // row otherwise sampled one source pixel late).
    ivec2 p = ivec2(clamp(floor(uv * size + 0.0001), vec2(0.0), size - 1.0));
    return texelFetch(u_source, p, 0);
}

vec4 sample_smooth(vec2 uv, vec2 size) {
    vec2 p = uv * size - 0.5;
    vec2 i = floor(p);
    vec2 f = p - i;
    ivec2 lo = ivec2(clamp(i, vec2(0.0), size - 1.0));
    ivec2 hi = ivec2(clamp(i + 1.0, vec2(0.0), size - 1.0));
    vec4 a = texelFetch(u_source, ivec2(lo.x, lo.y), 0);
    vec4 b = texelFetch(u_source, ivec2(hi.x, lo.y), 0);
    vec4 c = texelFetch(u_source, ivec2(lo.x, hi.y), 0);
    vec4 d = texelFetch(u_source, ivec2(hi.x, hi.y), 0);
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

vec4 process(vec4 color, vec2 uv) {
    // uv is fragcoord-based (y-up). Qt's translate(centre)/scale maps the source
    // rect symmetrically about the centre, so the inverse in this space is the
    // same for both axes.
    vec2 src_uv = (uv - 0.5) / u_scale + 0.5;
    if (any(lessThan(src_uv, vec2(0.0))) || any(greaterThanEqual(src_uv, vec2(1.0)))) {
        return vec4(0.0);  // cleared destination outside the scaled source
    }
    vec2 size = vec2(textureSize(u_source, 0));
    vec4 src = u_nearest ? sample_nearest(src_uv, size) : sample_smooth(src_uv, size);
    return src * u_opacity;
}
