// Shape distance for ShapeLayer (slip/layers/shape_layer.py); filled_shape.glsl turns it into color.
uniform int u_shape;          // index in SHAPES: 0 Ellipse, 1 Polygon, 2 Star
uniform int u_sides;
uniform float u_inner_radius;

const float PI = 3.14159265358979;

float shape_distance(vec2 local, vec2 frame_size) {
    vec2 half_size = frame_size * 0.5;
    vec2 p = local - half_size;
    if (u_shape == 0) {
        // Inigo Quilez's ellipse approximation: exact for circles, close near the edge otherwise.
        float k0 = length(p / half_size);
        float k1 = length(p / (half_size * half_size));
        return k1 > 1e-9 ? k0 * (k0 - 1.0) / k1 : -min(half_size.x, half_size.y);
    }
    float outer = min(half_size.x, half_size.y);
    float half_sector = PI / float(u_sides);
    // A polygon is a star whose inner corners sit on its edge midpoints.
    float inner = outer * (u_shape == 1 ? cos(half_sector) : u_inner_radius);
    // Fold into half of one sector: the outer corner on the x axis, the inner one at half_sector.
    float angle = atan(p.x, -p.y);  // 0 points up
    float folded = mod(angle + half_sector, 2.0 * half_sector) - half_sector;
    vec2 q = length(p) * vec2(cos(folded), abs(sin(folded)));
    vec2 edge = vec2(inner * cos(half_sector) - outer, inner * sin(half_sector));
    vec2 to_point = q - vec2(outer, 0.0);
    float along = clamp(dot(to_point, edge) / dot(edge, edge), 0.0, 1.0);
    float distance = length(to_point - edge * along);
    return edge.x * to_point.y - edge.y * to_point.x > 0.0 ? -distance : distance;
}
