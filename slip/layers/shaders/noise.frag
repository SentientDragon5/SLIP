// Noise generator for NoiseLayer (slip/layers/noise_layer.py).
uniform int u_noise_type;       // index in NOISE_TYPES: 0-3 gradients, 4 Value, 5 Perlin, 6 Simplex, 7 Voronoi, 8 Voronoi Edges
uniform int u_seed;
uniform float u_frequency;
uniform int u_fractal;          // index in FRACTAL_TYPES: 0 None, 1 fBM, 2 Ridged, 3 Ping-Pong
uniform int u_octaves;
uniform float u_lacunarity;
uniform float u_gain;
uniform float u_distortion;
uniform float u_jitter;
uniform int u_distance_metric;  // index in DISTANCE_METRICS: 0 Euclidean, 1 Manhattan, 2 Chebyshev, 3 Minkowski
uniform float u_minkowski_exponent;
uniform bool u_normalize;
uniform bool u_seamless;
uniform bool u_invert;
uniform vec4 u_color_low;       // straight RGBA
uniform vec4 u_color_high;

const float PI = 3.14159265358979;
const int MAX_OCTAVES = 8;

uint pcg(uint value) {
    uint state = value * 747796405u + 2891336453u;
    uint word = ((state >> ((state >> 28u) + 4u)) ^ state) * 277803737u;
    return (word >> 22u) ^ word;
}

uint cell_hash(vec2 cell, int seed) {
    return pcg(uint(int(cell.x)) ^ pcg(uint(int(cell.y)) ^ pcg(uint(seed))));
}

float unit(uint hashed) {
    return float(hashed) / 4294967296.0;
}

float wrap(float cell, float period) {
    return period > 0.0 ? cell - period * floor(cell / period) : cell;
}

vec2 wrap2(vec2 cell, vec2 period) {
    return vec2(wrap(cell.x, period.x), wrap(cell.y, period.y));
}

vec2 fade(vec2 t) {
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0);
}

float value_noise(vec2 p, int seed, vec2 period) {
    vec2 cell = floor(p);
    vec2 f = p - cell;
    float c00 = unit(cell_hash(wrap2(cell, period), seed));
    float c10 = unit(cell_hash(wrap2(cell + vec2(1.0, 0.0), period), seed));
    float c01 = unit(cell_hash(wrap2(cell + vec2(0.0, 1.0), period), seed));
    float c11 = unit(cell_hash(wrap2(cell + vec2(1.0, 1.0), period), seed));
    vec2 u = fade(f);
    float top = c00 + (c10 - c00) * u.x;
    float bottom = c01 + (c11 - c01) * u.x;
    return top + (bottom - top) * u.y;
}

float perlin_corner(vec2 cell, vec2 f, vec2 corner, int seed, vec2 period) {
    float angle = unit(cell_hash(wrap2(cell + corner, period), seed)) * 2.0 * PI;
    return dot(vec2(cos(angle), sin(angle)), f - corner);
}

float perlin_noise(vec2 p, int seed, vec2 period) {
    vec2 cell = floor(p);
    vec2 f = p - cell;
    float c00 = perlin_corner(cell, f, vec2(0.0, 0.0), seed, period);
    float c10 = perlin_corner(cell, f, vec2(1.0, 0.0), seed, period);
    float c01 = perlin_corner(cell, f, vec2(0.0, 1.0), seed, period);
    float c11 = perlin_corner(cell, f, vec2(1.0, 1.0), seed, period);
    vec2 u = fade(f);
    float top = c00 + (c10 - c00) * u.x;
    float bottom = c01 + (c11 - c01) * u.x;
    return clamp((top + (bottom - top) * u.y) * 0.70710678 + 0.5, 0.0, 1.0);
}

const float SKEW = 0.36602540378443865;
const float UNSKEW = 0.21132486540518713;

float simplex_corner(vec2 cell, vec2 offset, int seed) {
    float angle = unit(cell_hash(cell, seed)) * 2.0 * PI;
    float falloff = max(0.5 - dot(offset, offset), 0.0);
    return falloff * falloff * falloff * falloff * dot(vec2(cos(angle), sin(angle)), offset);
}

float simplex_sample(vec2 p, int seed) {
    float skew = (p.x + p.y) * SKEW;
    vec2 cell = floor(p + skew);
    float unskew = (cell.x + cell.y) * UNSKEW;
    vec2 p0 = p - (cell - unskew);
    vec2 step_xy = p0.x > p0.y ? vec2(1.0, 0.0) : vec2(0.0, 1.0);
    float total = simplex_corner(cell, p0, seed)
        + simplex_corner(cell + step_xy, p0 - step_xy + UNSKEW, seed)
        + simplex_corner(cell + 1.0, p0 - 1.0 + 2.0 * UNSKEW, seed);
    return clamp(total * 35.0 + 0.5, 0.0, 1.0);
}

// Tiles by blending the noise with copies shifted one period back along x, y and both: at each
// edge of the tile the weights hand over to the copy that continues across it.
float simplex_noise(vec2 p, int seed, vec2 period) {
    if (period.x <= 0.0) return simplex_sample(p, seed);
    vec2 u = fract(p / period);
    vec2 base = p - period * floor(p / period);
    float along_x = mix(simplex_sample(base, seed), simplex_sample(base - vec2(period.x, 0.0), seed), u.x);
    float along_x_shifted = mix(simplex_sample(base - vec2(0.0, period.y), seed), simplex_sample(base - period, seed), u.x);
    return mix(along_x, along_x_shifted, u.y);
}

vec2 voronoi_distances(vec2 p, int seed, vec2 period) {
    vec2 cell = floor(p);
    vec2 f = p - cell;
    float nearest = 8.0;
    float second = 8.0;
    for (int dy = -1; dy <= 1; dy++) {
        for (int dx = -1; dx <= 1; dx++) {
            vec2 neighbor = vec2(float(dx), float(dy));
            uint hashed = cell_hash(wrap2(cell + neighbor, period), seed);
            vec2 point = neighbor + 0.5 + u_jitter * (vec2(unit(hashed), unit(pcg(hashed))) - 0.5);
            vec2 off = abs(point - f);
            float distance = u_distance_metric == 1 ? off.x + off.y
                           : u_distance_metric == 2 ? max(off.x, off.y)
                           : u_distance_metric == 3 ? pow(pow(off.x, u_minkowski_exponent) + pow(off.y, u_minkowski_exponent),
                                                          1.0 / u_minkowski_exponent)
                           : length(off);
            second = distance < nearest ? nearest : min(second, distance);
            nearest = min(nearest, distance);
        }
    }
    return vec2(nearest, second);
}

float raw_noise(vec2 p, int seed, vec2 period) {
    if (u_noise_type == 4) return value_noise(p, seed, period);
    if (u_noise_type == 5) return perlin_noise(p, seed, period);
    if (u_noise_type == 6) return simplex_noise(p, seed, period);
    vec2 distances = voronoi_distances(p, seed, period);
    if (u_noise_type == 7) return clamp(distances.x, 0.0, 1.0);
    return clamp(distances.y - distances.x, 0.0, 1.0);
}

// Where each type's noise lives (measured: the range holding 99.8% of one octave), by NOISE_TYPES index 4..8.
// Value and Voronoi already fill 0 to 1; Perlin and Simplex cluster around the middle.
const vec2 TYPICAL_RANGE[5] = vec2[5](vec2(0.0, 1.0), vec2(0.09, 0.89), vec2(0.15, 0.85), vec2(0.0, 1.0), vec2(0.0, 1.0));

float base_noise(vec2 p, int seed, vec2 period) {
    float value = raw_noise(p, seed, period);
    if (!u_normalize) return value;
    vec2 range = TYPICAL_RANGE[u_noise_type - 4];
    return clamp((value - range.x) / (range.y - range.x), 0.0, 1.0);
}

float gradient_value(vec2 local, vec2 frame_size) {
    vec2 half_size = frame_size * 0.5;
    vec2 c = (local - half_size) / min(half_size.x, half_size.y);
    if (u_noise_type == 0) return clamp(local.x / frame_size.x, 0.0, 1.0);
    if (u_noise_type == 1) return clamp(length(c), 0.0, 1.0);
    if (u_noise_type == 2) return mod(atan(c.x, -c.y) / (2.0 * PI), 1.0);  // 0 up, clockwise
    return clamp(abs(c.x) + abs(c.y), 0.0, 1.0);
}

float ping_pong(float value) {
    return 1.0 - abs(mod(value, 2.0) - 1.0);
}

float noise_field(vec2 local, vec2 frame_size) {
    if (u_noise_type < 4) {
        float value = gradient_value(local, frame_size);
        return u_invert ? 1.0 - value : value;
    }
    vec2 period = vec2(0.0);
    vec2 p;
    if (u_seamless) {
        float short_side = min(frame_size.x, frame_size.y);
        period = max(vec2(1.0), floor(frame_size / short_side * u_frequency + 0.5));
        p = local / frame_size * period;
    } else {
        p = local * (u_frequency / min(frame_size.x, frame_size.y));
    }
    if (u_distortion > 0.0) {
        float warp_x = value_noise(p + vec2(17.13, 3.71), u_seed + 101, period);
        float warp_y = value_noise(p + vec2(5.29, 41.37), u_seed + 211, period);
        p += u_distortion * (vec2(warp_x, warp_y) - 0.5);
    }

    int octaves = u_fractal == 0 ? 1 : u_octaves;
    float total = 0.0;
    float amplitude = 1.0;
    float weight = 0.0;
    float multiplier = 1.0;
    for (int octave = 0; octave < MAX_OCTAVES; octave++) {
        if (octave >= octaves) break;
        vec2 octave_period = floor(period * multiplier + 0.5);
        vec2 ratio = vec2(period.x > 0.0 ? octave_period.x / period.x : multiplier,
                          period.y > 0.0 ? octave_period.y / period.y : multiplier);
        float value = base_noise(p * ratio, u_seed + octave, octave_period);
        if (u_fractal == 2) value = 1.0 - abs(2.0 * value - 1.0);
        else if (u_fractal == 3) value = ping_pong(value * 2.0);
        total += value * amplitude;
        weight += amplitude;
        amplitude *= u_gain;
        multiplier *= u_lacunarity;
    }
    float value = total / weight;
    return u_invert ? 1.0 - value : value;
}

vec4 generate(vec2 local, vec2 frame_size) {
    float value = noise_field(local, frame_size);
    vec4 low = vec4(u_color_low.rgb * u_color_low.a, u_color_low.a);
    vec4 high = vec4(u_color_high.rgb * u_color_high.a, u_color_high.a);
    return low + (high - low) * value;
}
