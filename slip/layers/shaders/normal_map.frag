// SLIP Normal Map Adjustment Shader.
// Mirrors NormalMapLayer.apply(): Sobel gradients of the buffer luminance,
// scaled by strength, normalized, and encoded as tangent-space RGB. Neighbor
// taps use texel-center offsets clamped into the valid center range, which
// reproduces the CPU's 1-pixel edge padding exactly.

uniform float u_strength;
uniform bool u_invert_x;
uniform bool u_invert_y;
uniform float u_opacity;

float height_at(vec2 p) {
    vec2 size = vec2(textureSize(u_source, 0));
    // Clamp into texel-center range: edge-replicate, like np.pad(mode="edge")
    p = clamp(p, vec2(0.5) / size, vec2(1.0) - vec2(0.5) / size);
    vec4 texel = texture(u_source, p);
    return 0.114 * texel.b + 0.587 * texel.g + 0.299 * texel.r;
}

vec4 process(vec4 color, vec2 uv) {
    vec2 texel = 1.0 / vec2(textureSize(u_source, 0));

    float up_left    = height_at(uv + vec2(-texel.x,  texel.y));
    float up_mid     = height_at(uv + vec2( 0.0,      texel.y));
    float up_right   = height_at(uv + vec2( texel.x,  texel.y));
    float mid_left   = height_at(uv + vec2(-texel.x,  0.0));
    float mid_right  = height_at(uv + vec2( texel.x,  0.0));
    float down_left  = height_at(uv + vec2(-texel.x, -texel.y));
    float down_mid   = height_at(uv + vec2( 0.0,     -texel.y));
    float down_right = height_at(uv + vec2( texel.x, -texel.y));

    // 3x3 Sobel, /8 normalized (matches the CPU kernels)
    float gx = ((up_right + 2.0 * mid_right + down_right)
              - (up_left + 2.0 * mid_left + down_left)) / 8.0;
    float gy = ((down_left + 2.0 * down_mid + down_right)
              - (up_left + 2.0 * up_mid + up_right)) / 8.0;

    float factor = u_strength;
    float nx = -gx * factor;
    // OpenGL convention: Y+ up, so the downward image gradient flips
    float ny = gy * factor;
    if (u_invert_y) {
        ny = -ny;
    }
    if (u_invert_x) {
        nx = -nx;
    }
    float nz = 1.0;

    float inv_len = 1.0 / sqrt(nx * nx + ny * ny + nz * nz);
    nx *= inv_len;
    ny *= inv_len;
    nz *= inv_len;

    // Encode [-1, 1] to 8-bit channels: nx -> R, ny -> G, nz -> B (rounded)
    vec3 norm8 = floor(clamp(vec3(nx, ny, nz) * 0.5 + 0.5, 0.0, 1.0) * 255.0 + 0.5);

    float op = u_opacity;
    float r, g, b;
    if (op >= 0.999) {
        r = norm8.r / 255.0;
        g = norm8.g / 255.0;
        b = norm8.b / 255.0;
    } else {
        // CPU blends the already-rounded normal channels with the originals
        r = quant8(color.r * (1.0 - op) + norm8.r / 255.0 * op);
        g = quant8(color.g * (1.0 - op) + norm8.g / 255.0 * op);
        b = quant8(color.b * (1.0 - op) + norm8.b / 255.0 * op);
    }
    return vec4(r, g, b, color.a);
}
