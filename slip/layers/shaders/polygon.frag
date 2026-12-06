// Polygon distance for PolygonLayer (slip/layers/polygon_layer.py); filled_shape.glsl turns it into color.
const int MAX_POINTS = 64;
uniform vec2 u_points[MAX_POINTS];  // fractions of the frame
uniform int u_points_count;

float shape_distance(vec2 local, vec2 frame_size) {
    vec2 first = u_points[0] * frame_size;
    vec2 to_first = local - first;
    float squared = dot(to_first, to_first);
    float sign_value = 1.0;
    vec2 previous = u_points[u_points_count - 1] * frame_size;
    for (int i = 0; i < MAX_POINTS; i++) {
        if (i >= u_points_count) break;
        vec2 vertex = u_points[i] * frame_size;
        vec2 edge = previous - vertex;
        vec2 to_point = local - vertex;
        float along = clamp(dot(to_point, edge) / max(dot(edge, edge), 1e-12), 0.0, 1.0);
        vec2 nearest = to_point - edge * along;
        squared = min(squared, dot(nearest, nearest));
        bvec3 crossing = bvec3(local.y >= vertex.y, local.y < previous.y, edge.x * to_point.y > edge.y * to_point.x);
        if (all(crossing) || all(not(crossing))) sign_value = -sign_value;
        previous = vertex;
    }
    return sign_value * sqrt(squared);
}
