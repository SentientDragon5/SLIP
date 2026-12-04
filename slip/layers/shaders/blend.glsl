// SLIP layer blending, shared by the image quad pass and the generator pass.
// Mode indices follow slip.layers.blend.BLEND_MODES; the CPU equivalent is
// slip/layers/blend.py (QPainter for modes 0-6, NumPy for Add, Subtract, Clip).

vec3 unpremul(vec4 p) {
    return p.a > 0.0 ? p.rgb / p.a : vec3(0.0);
}

// W3C compositing spec blend functions on straight-alpha colors. Modes 0-6
// match QPainter within 8-bit rounding (partial alphas and opacity included).
vec3 blend_backdrop(int mode, vec3 cs, vec3 cb) {
    if (mode == 1) return cs * cb;                          // Multiply
    if (mode == 2) return cs + cb - cs * cb;                // Screen
    if (mode == 3) {                                        // Overlay = HardLight(backdrop, source)
        vec3 low = 2.0 * cb * cs;
        vec3 high = 1.0 - 2.0 * (1.0 - cb) * (1.0 - cs);
        return mix(low, high, step(vec3(0.5), cb));
    }
    if (mode == 4) return min(cs, cb);                      // Darken
    if (mode == 5) return max(cs, cb);                      // Lighten
    if (mode == 6) return abs(cs - cb);                     // Difference
    if (mode == 7) return min(cs + cb, vec3(1.0));          // Add
    if (mode == 8) return max(cb - cs, vec3(0.0));          // Subtract
    return cs;                                              // Normal
}

// Blend premultiplied `src` (opacity already applied; zero outside the layer)
// over premultiplied `dst`.
vec4 blend_layer(vec4 src, vec4 dst, int mode, float opacity) {
    if (mode == 9) {  // Clip: opacity fades between no clip and the layer's alpha
        return dst * (1.0 - opacity + src.a);
    }
    float sa = src.a;
    float da = dst.a;
    vec3 blended = src.rgb * (1.0 - da) + dst.rgb * (1.0 - sa) + sa * da * blend_backdrop(mode, unpremul(src), unpremul(dst));
    return vec4(blended, sa + da * (1.0 - sa));
}
