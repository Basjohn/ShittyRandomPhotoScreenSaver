#version 460 core
// Bubble's tile pass (Current_Plan.md 8.2): which bubbles can reach each 16 x 16 tile of the card's surface, so the
// card's pass (bubble.frag) runs its wake, ghost and hero loops over those bubbles only instead of every bubble at
// every pixel. One texel per tile and 32 bubbles (six a tile: BUBBLE_TILE_WORDS), its four bytes the word's bits from
// the lowest; a bit is set when the bubble's union box (its hero square, its ghost square and its wake box, each with
// the card's pass's own margins and more) meets the tile's box in the card's content. A cleared bit is therefore a
// bubble every loop of the card's pass rejects at every pixel of the tile, so skipping it there changes no pixel; a set
// bit is only a bubble the card's pass tests as before.
// The tile's box: its surface pixels through the card's window_from_target and item_from_window rows, the map the core's
// triangle interpolates v_uv from (mode_content.cpp fullTriangle), into the content's uv as bubble.frag computes it.
#define SRPSS_CONVENTIONS_FRAGMENT
//@srpss_conventions

layout(location = 0) out vec4 fragColor;

// The members of bubble.frag's BubbleDraw this pass reads (the core fills each by its name: the card's conventions, the
// settings, the record), plus the card's surface maps (core members).
layout(std140, binding = 18) uniform BubbleTiles {
    vec2 u_target_px;             // this target's pixels: (6 x the grid's width, the grid's height)
    int u_quick_item_coords;
    vec4 u_content_rect;          // item-local x, y, width, height
    float u_visual_scale;
    float u_response_radius_scale;
    int u_bubble_count;
    vec4 u_bubbles_pos[192];
    vec4 u_bubbles_trail[576];
    float u_trail_strength;
    float u_tail_opacity;
    float u_trail_radial_scale;
    float u_ghost_alpha;
    float u_ghost_decay;
    vec3 u_item_from_frag_x;      // the window's pixel -> the oriented item coordinate (rows x, y)
    vec3 u_item_from_frag_y;
    vec3 u_window_from_target_x;  // the card's surface pixel -> the window's
    vec3 u_window_from_target_y;
    float u_border_reach_px;      // bubble.frag's: how far past its radius a hero's shell can reach, in px
    float u_border_scale_max;     // the thicker of the two classes' shells (this pass does not read the classes)
};

const int BUBBLE_TILE_PX = 16;
const int BUBBLE_TILE_WORDS = 6;

vec2 contentPoint(vec2 surfacePixel)
{
    vec2 window = vec2(dot(u_window_from_target_x, vec3(surfacePixel, 1.0)),
                       dot(u_window_from_target_y, vec3(surfacePixel, 1.0)));
    return vec2(dot(u_item_from_frag_x, vec3(window, 1.0)), dot(u_item_from_frag_y, vec3(window, 1.0)));
}

void main() {
    ivec2 texel = fragTexel(ivec2(u_target_px));
    int word = texel.x % BUBBLE_TILE_WORDS;
    ivec2 tile = ivec2(texel.x / BUBBLE_TILE_WORDS, texel.y);
    int count = min(u_bubble_count, 192);
    int first = word * 32;
    if (u_quick_item_coords != 1 || first >= count) {
        // Outside the card's pass's item coordinates nothing is culled (every bit of the live bubbles set); past the
        // live bubbles no bit is.
        uint all_bits = u_quick_item_coords != 1 && first < count
            ? (count - first >= 32 ? 0xffffffffu : (1u << uint(count - first)) - 1u) : 0u;
        fragColor = vec4(uvec4(all_bits, all_bits >> 8, all_bits >> 16, all_bits >> 24) & 255u) / 255.0;
        return;
    }
    float inner_x = u_content_rect.x;
    float inner_y = u_content_rect.y;
    float inner_w = max(u_content_rect.z, 1e-6);
    float inner_h = max(u_content_rect.w, 1e-6);
    float aspect = inner_w / max(inner_h, 1.0);

    // The tile's corners in the content's uv, aspect-corrected as the card's loops compare (x * aspect, y).
    vec2 p0 = vec2(tile * BUBBLE_TILE_PX);
    vec2 p1 = p0 + vec2(BUBBLE_TILE_PX);
    vec2 c00 = contentPoint(p0), c10 = contentPoint(vec2(p1.x, p0.y));
    vec2 c01 = contentPoint(vec2(p0.x, p1.y)), c11 = contentPoint(p1);
    vec2 lo_fc = min(min(c00, c10), min(c01, c11));
    vec2 hi_fc = max(max(c00, c10), max(c01, c11));
    vec2 scale = vec2(aspect / inner_w, 1.0 / inner_h);
    vec2 tile_lo = (lo_fc - vec2(inner_x, inner_y)) * scale;
    vec2 tile_hi = (hi_fc - vec2(inner_x, inner_y)) * scale;

    // The card's px (its uv.y derivative per device pixel), from the same maps: d(uv.y)/d(surface pixel). Doubled,
    // with every margin below larger than the card's pass's own, so float rounding on either side never clears a bit
    // the card's pass would use.
    vec2 dy = vec2(u_item_from_frag_y.x * u_window_from_target_x.x + u_item_from_frag_y.y * u_window_from_target_y.x,
                   u_item_from_frag_y.x * u_window_from_target_x.y + u_item_from_frag_y.y * u_window_from_target_y.y);
    float px = 2.0 * length(dy) / inner_h + 1e-6;
    float style_px = max(u_visual_scale, 0.01) / max(inner_h, 1.0);
    float response_scale = u_response_radius_scale;
    float slack = 2.0 * px;
    tile_lo -= slack;
    tile_hi += slack;

    bool wake_on = u_trail_strength > 0.001 && u_tail_opacity > 0.001;
    float trail_strength = clamp(u_trail_strength, 0.0, 1.5);
    float max_ripple_radius = 0.12 * clamp(u_trail_radial_scale, 0.01, 100.0);
    bool ghost_on = u_ghost_alpha > 0.001;
    float ghost_history_weight = mix(0.98, 0.68, clamp(u_ghost_decay, 0.1, 1.0));

    uint bits = 0u;
    int last = min(first + 32, count);
    for (int i = first; i < last; i++) {
        vec4 bpos = u_bubbles_pos[i];
        if (bpos.w < 0.01) continue;          // every loop of the card's pass skips it
        float brad = bpos.z * response_scale;
        vec2 centre = vec2(bpos.x * aspect, bpos.y);
        float hero = brad + u_border_reach_px * px;
        vec2 lo = centre - hero;
        vec2 hi = centre + hero;
        if (ghost_on) {
            vec2 ghost_xy = mix(bpos.xy, u_bubbles_trail[i * 3].xy, ghost_history_weight);
            float ghost = brad * 1.18 + max(0.3 * px, 1.5 * style_px) * u_border_scale_max + 2.0 * px;
            vec2 g = vec2(ghost_xy.x * aspect, ghost_xy.y);
            lo = min(lo, g - ghost);
            hi = max(hi, g + ghost);
        }
        if (wake_on) {
            vec2 t0 = u_bubbles_trail[i * 3].xy, t1 = u_bubbles_trail[i * 3 + 1].xy, t2 = u_bubbles_trail[i * 3 + 2].xy;
            vec2 w_lo = min(min(t0, t1), t2) * vec2(aspect, 1.0);
            vec2 w_hi = max(max(t0, t1), t2) * vec2(aspect, 1.0);
            float reach = min(brad * 8.0 * trail_strength, max_ripple_radius) + 3.0 * px;
            lo = min(lo, w_lo - reach);
            hi = max(hi, w_hi + reach);
        }
        if (all(lessThanEqual(lo, tile_hi)) && all(greaterThanEqual(hi, tile_lo)))
            bits |= 1u << uint(i - first);
    }
    fragColor = vec4(uvec4(bits, bits >> 8, bits >> 16, bits >> 24) & 255u) / 255.0;
}
