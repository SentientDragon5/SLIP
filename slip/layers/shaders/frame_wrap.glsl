// What a layer shows outside its frame; mirrors WRAP_MODES and wrap_coordinates
// (slip/layers/transform_layer.py, slip/layers/procedural_layer.py).
const int WRAP_CLIP = 0;       // nothing outside the frame
const int WRAP_REPEAT = 1;     // the frame tiles
const int WRAP_MIRROR = 2;     // the frame tiles, every other copy flipped (ping-pong)
const int WRAP_UNBOUNDED = 3;  // generated everywhere (infinite noise, shapes)

vec2 wrap_local(vec2 local, vec2 frame_size, int mode) {
    if (mode == WRAP_REPEAT) return mod(local, frame_size);
    if (mode == WRAP_MIRROR) return frame_size - abs(mod(local, 2.0 * frame_size) - frame_size);
    return local;
}

bool inside_frame(vec2 local, vec2 frame_size) {
    return all(greaterThanEqual(local, vec2(0.0))) && all(lessThan(local, frame_size));
}
