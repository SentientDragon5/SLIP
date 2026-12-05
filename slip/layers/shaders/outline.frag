// SLIP Outline Filter Shader.
// Mirrors OutlineLayer.apply(): the max (dilation) and min (erosion) of the
// alpha over a footprint of u_width pixels, the same rows as
// footprint_half_width(); pixels past the image edge are transparent. Outside
// draws the stroke behind the image, Inside and Center draw it over.

uniform vec4 u_color;
uniform int u_width;
uniform int u_position;  // POSITIONS: 0 Outside, 1 Inside, 2 Center
uniform int u_shape;     // SHAPES: 0 Circle, 1 Square, 2 Diamond
uniform float u_opacity;

int footprint_half_width(int radius, int row_offset) {
    if (u_shape == 1) { return radius; }
    if (u_shape == 2) { return radius - abs(row_offset); }
    int remaining = radius * radius - row_offset * row_offset;
    int half_width = int(sqrt(float(remaining)));  // integer square root, corrected for float error
    if ((half_width + 1) * (half_width + 1) <= remaining) { half_width += 1; }
    if (half_width * half_width > remaining) { half_width -= 1; }
    return half_width;
}

float alpha_at(ivec2 pixel, ivec2 size) {
    if (any(lessThan(pixel, ivec2(0))) || any(greaterThanEqual(pixel, size))) { return 0.0; }
    return texelFetch(u_source, pixel, 0).a;
}

vec4 process(vec4 color, vec2 uv) {
    ivec2 size = textureSize(u_source, 0);
    ivec2 center = ivec2(gl_FragCoord.xy);
    float dilated = 0.0;
    float eroded = 1.0;
    for (int row_offset = -u_width; row_offset <= u_width; row_offset++) {
        int half_width = footprint_half_width(u_width, row_offset);
        for (int column_offset = -half_width; column_offset <= half_width; column_offset++) {
            float alpha = alpha_at(center + ivec2(column_offset, row_offset), size);
            dilated = max(dilated, alpha);
            eroded = min(eroded, alpha);
        }
    }
    float strength = u_color.a * u_opacity;
    vec3 rgb;
    float alpha;
    if (u_position == 0) {
        float coverage = dilated * strength * (1.0 - color.a);
        rgb = color.rgb + u_color.rgb * coverage;
        alpha = color.a + coverage;
    } else {
        float inner = (u_position == 1) ? color.a : dilated;
        float coverage = (inner - eroded) * strength;
        rgb = u_color.rgb * coverage + color.rgb * (1.0 - coverage);
        alpha = coverage + color.a * (1.0 - coverage);
    }
    return vec4(quant8(rgb.r), quant8(rgb.g), quant8(rgb.b), quant8(alpha));
}
