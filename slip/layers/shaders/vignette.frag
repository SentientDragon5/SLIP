// SLIP Vignette Adjustment Shader.
// Mirrors VignetteLayer.apply(): radial falloff mask from the document center
// with softness/feather shaping, blending toward the vignette color (amount >
// 0) or toward white (amount < 0). uv is in GL texture space (y up), so the
// coordinate mapping reproduces the CPU's top-down [-1, 1] frame.

uniform float u_amount;
uniform float u_radius;
uniform float u_softness;
uniform float u_roundness;
uniform float u_feather;
uniform vec3 u_color;    // normalized vignette color
uniform float u_opacity;

vec4 process(vec4 color, vec2 uv) {
    vec2 size = vec2(textureSize(u_source, 0));
    float aspect = size.x / size.y;

    // CPU builds the distance field with np.linspace over pixel indices
    // (endpoints inclusive), so convert texel-center uv back to index space:
    // u in [0,1] left-to-right, v_row the top-down row index.
    float u = (uv.x * size.x - 0.5) / max(size.x - 1.0, 1.0);
    float v_row = size.y - 0.5 - uv.y * size.y;
    float v = v_row / max(size.y - 1.0, 1.0);
    float y = -1.0 + 2.0 * v;

    // x in [-x_aspect, x_aspect] with roundness interpolating to a circle
    float x_aspect = (1.0 - u_roundness) * aspect + u_roundness;
    float x = -x_aspect + 2.0 * x_aspect * u;
    float dist = sqrt(x * x + y * y);

    // Smooth falloff mask with feather shaping
    float inner = u_radius * (1.0 - u_softness * 0.5);
    float outer = u_radius + u_softness * (0.2 + u_feather * 0.8);
    outer = max(outer, inner + 0.01);
    float mask = clamp((dist - inner) / (outer - inner), 0.0, 1.0);
    mask = mask * mask * (3.0 - 2.0 * mask);
    if (abs(u_feather - 0.5) > 0.01) {
        mask = pow(mask, exp((0.5 - u_feather) * 2.0));
    }

    float falloff = mask * abs(u_amount) * u_opacity;
    float dr, dg, db;
    if (u_amount > 0.0) {
        // Darkening / tinting towards vignette color
        dr = color.r * (1.0 - falloff) + u_color.r * falloff;
        dg = color.g * (1.0 - falloff) + u_color.g * falloff;
        db = color.b * (1.0 - falloff) + u_color.b * falloff;
    } else {
        // Lightening / tinting outwards
        dr = color.r + (1.0 - color.r) * falloff;
        dg = color.g + (1.0 - color.g) * falloff;
        db = color.b + (1.0 - color.b) * falloff;
    }
    return vec4(quant8(dr), quant8(dg), quant8(db), color.a);
}
