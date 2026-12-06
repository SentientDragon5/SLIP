// Rect distance for RectLayer (slip/layers/rect_layer.py); filled_shape.glsl turns it into color.
const int MAX_BEVEL_SEGMENTS = 64;
uniform float u_bevel_top_left;
uniform float u_bevel_top_right;
uniform float u_bevel_bottom_right;
uniform float u_bevel_bottom_left;
uniform int u_bevel_segments;

vec2 arc_point(float bevel, float angle) {
    return bevel * vec2(cos(angle), sin(angle));
}

float shape_distance(vec2 local, vec2 frame_size) {
    vec2 half_size = frame_size * 0.5;
    bool right = local.x > half_size.x;
    bool below = local.y > half_size.y;
    float corner_bevel = right ? (below ? u_bevel_bottom_right : u_bevel_top_right)
                               : (below ? u_bevel_bottom_left : u_bevel_top_left);
    float bevel = clamp(corner_bevel, 0.0, min(half_size.x, half_size.y));
    // q: offset from the corner arc's center; the corner is a polyline on that arc.
    vec2 q = abs(local - half_size) - (half_size - bevel);
    float step_angle = 1.5707963267948966 / float(u_bevel_segments);
    float face_offset = bevel * cos(step_angle * 0.5);
    float plane_distance = max(q.x, q.y) - bevel;
    float corner_distance = 1e20;
    for (int k = 0; k < MAX_BEVEL_SEGMENTS; k++) {
        if (k >= u_bevel_segments) break;
        float middle = (float(k) + 0.5) * step_angle;
        plane_distance = max(plane_distance, dot(q, vec2(cos(middle), sin(middle))) - face_offset);
        vec2 start = arc_point(bevel, float(k) * step_angle);
        vec2 edge = arc_point(bevel, float(k + 1) * step_angle) - start;
        float along = clamp(dot(q - start, edge) / max(dot(edge, edge), 1e-12), 0.0, 1.0);
        corner_distance = min(corner_distance, length(q - start - edge * along));
    }
    if (plane_distance <= 0.0) return plane_distance;
    if (q.x > 0.0 && q.y > 0.0) return corner_distance;
    return max(q.x, q.y) - bevel;
}
