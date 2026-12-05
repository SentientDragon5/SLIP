// SLIP Dither Filter Shader.
// Mirrors DitherLayer.apply() with the same integer math: unpremultiply to
// 8-bit straight values, pick the level with the pixel's Bayer threshold,
// premultiply back. Bayer rows count from the top, like the CPU image.

uniform int u_levels;
uniform int u_matrix;  // MATRICES: 0 2x2, 1 4x4, 2 8x8
uniform float u_opacity;

int bayer_index(int x, int y, int bits) {
    int index = 0;
    for (int bit = 0; bit < bits; bit++) {
        int x_bit = (x >> bit) & 1;
        int y_bit = (y >> bit) & 1;
        index = index * 4 + (((x_bit ^ y_bit) << 1) | y_bit);
    }
    return index;
}

vec4 process(vec4 color, vec2 uv) {
    ivec2 size = textureSize(u_source, 0);
    int bits = u_matrix + 1;
    int cells = 1 << (2 * bits);
    int bayer = bayer_index(int(gl_FragCoord.x), size.y - 1 - int(gl_FragCoord.y), bits);
    int steps = u_levels - 1;
    int alpha = int(color.a * 255.0 + 0.5);
    ivec3 premultiplied = ivec3(color.rgb * 255.0 + 0.5);
    ivec3 dithered = ivec3(0);
    if (alpha > 0) {
        ivec3 straight = min((premultiplied * 255 + alpha / 2) / alpha, ivec3(255));
        ivec3 level = (straight * steps * 2 * cells + (2 * bayer + 1) * 255) / (510 * cells);
        straight = (level * 510 + steps) / (2 * steps);
        dithered = (straight * alpha + 127) / 255;
    }
    vec3 rgb = mix(vec3(premultiplied), vec3(dithered), u_opacity) / 255.0;
    return vec4(quant8(rgb.r), quant8(rgb.g), quant8(rgb.b), color.a);
}
