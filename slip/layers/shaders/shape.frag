// Shape distance for ShapeLayer (slip/layers/shape_layer.py); filled_shape.glsl turns it into color.
uniform int u_shape;          // index in SHAPES: 0 Ellipse, 1 Polygon, 2 Star, 3 Hypocycloid, 4 Ring, 5 Squircle, 6 Cross
uniform int u_sides;
uniform float u_inner_radius;
uniform float u_arc;          // degrees
uniform float u_corner_exponent;
uniform float u_arm_width;

const float PI = 3.14159265358979;

const int HYPOCYCLOID_STEPS = 24;

// The curve from a cusp (t = 0) to the middle of the arc to the next cusp (t = PI / cusps), for
// a unit outer radius: a circle of radius 1/cusps rolling inside the unit circle.
vec2 hypocycloid_point(float t, float cusps) {
    float roller = 1.0 / cusps;
    return vec2((1.0 - roller) * cos(t) + roller * cos((cusps - 1.0) * t),
                (1.0 - roller) * sin(t) - roller * sin((cusps - 1.0) * t));
}

// Distance to a polyline of the half arc; q is already folded into one half sector.
float hypocycloid_distance(vec2 q, float cusps, float outer) {
    vec2 unit_q = q / outer;
    float best_squared = 1e20;
    float best_side = 1.0;
    vec2 previous = hypocycloid_point(0.0, cusps);
    for (int i = 1; i <= HYPOCYCLOID_STEPS; i++) {
        vec2 next = hypocycloid_point(PI / cusps * float(i) / float(HYPOCYCLOID_STEPS), cusps);
        vec2 edge = next - previous;
        vec2 to_point = unit_q - previous;
        float along = clamp(dot(to_point, edge) / max(dot(edge, edge), 1e-12), 0.0, 1.0);
        vec2 off = to_point - edge * along;
        float squared = dot(off, off);
        if (squared < best_squared) {
            best_squared = squared;
            best_side = edge.x * to_point.y - edge.y * to_point.x > 0.0 ? -1.0 : 1.0;
        }
        previous = next;
    }
    return best_side * sqrt(best_squared) * outer;
}

float box_distance(vec2 p, vec2 half_box) {
    vec2 d = abs(p) - half_box;
    return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
}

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
    if (u_shape == 4) {
        float inner = outer * u_inner_radius;
        float radius = length(p);
        float ring = abs(radius - 0.5 * (outer + inner)) - 0.5 * (outer - inner);
        if (u_arc >= 360.0) return ring;
        // Cut the ring with a wedge centered on the top; sin(a - h) is the signed distance to the wedge's
        // end line, clamped to the origin once the point lies past a right angle from it.
        float swept = abs(atan(p.x, -p.y)) - radians(u_arc) * 0.5;
        return max(ring, radius * sin(clamp(swept, -0.5 * PI, 0.5 * PI)));
    }
    if (u_shape == 5) {
        // Gradient-normalized implicit |x/a|^n + |y/b|^n = 1: first-order distance, exact on the axes.
        vec2 q = max(abs(p) / half_size, 1e-6);
        float field = pow(q.x, u_corner_exponent) + pow(q.y, u_corner_exponent) - 1.0;
        vec2 gradient = u_corner_exponent * vec2(pow(q.x, u_corner_exponent - 1.0) / half_size.x,
                                           pow(q.y, u_corner_exponent - 1.0) / half_size.y);
        return length(gradient) > 1e-9 ? field / length(gradient) : -min(half_size.x, half_size.y);
    }
    if (u_shape == 6) {
        float arm = u_arm_width * outer;
        return min(box_distance(p, vec2(outer, arm)), box_distance(p, vec2(arm, outer)));
    }
    float half_sector = PI / float(u_sides);
    // A polygon is a star whose inner corners sit on its edge midpoints.
    float inner = outer * (u_shape == 1 ? cos(half_sector) : u_inner_radius);
    // Fold into half of one sector: the outer corner on the x axis, the inner one at half_sector.
    float angle = atan(p.x, -p.y);  // 0 points up
    float folded = mod(angle + half_sector, 2.0 * half_sector) - half_sector;
    vec2 q = length(p) * vec2(cos(folded), abs(sin(folded)));
    if (u_shape == 3) return hypocycloid_distance(q, float(u_sides), outer);
    vec2 edge = vec2(inner * cos(half_sector) - outer, inner * sin(half_sector));
    vec2 to_point = q - vec2(outer, 0.0);
    float along = clamp(dot(to_point, edge) / dot(edge, edge), 0.0, 1.0);
    float distance = length(to_point - edge * along);
    return edge.x * to_point.y - edge.y * to_point.x > 0.0 ? -distance : distance;
}
