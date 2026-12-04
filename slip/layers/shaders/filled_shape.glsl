// Filled shape generator: mirrors FilledShapeLayer (slip/layers/filled_shape_layer.py).
// The layer's own shader, placed after this one, defines shape_distance.
uniform vec4 u_color;               // straight RGBA
uniform float u_border_width;
uniform vec4 u_border_color;        // straight RGBA
uniform float u_feather;

float shape_distance(vec2 local, vec2 frame_size);

vec4 generate(vec2 local, vec2 frame_size) {
    // One canvas pixel of antialiasing plus the feather, centered on the edge.
    float edge_width = u_feather + 1.0 / u_pixels_per_unit;
    float distance = shape_distance(local, frame_size);
    float coverage = clamp(0.5 - distance / edge_width, 0.0, 1.0);
    float border = u_border_width > 0.0 ? clamp(0.5 + (distance + u_border_width) / edge_width, 0.0, 1.0) : 0.0;
    vec4 fill = mix(vec4(u_color.rgb * u_color.a, u_color.a), vec4(u_border_color.rgb * u_border_color.a, u_border_color.a), border);
    return fill * coverage;
}
