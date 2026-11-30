#version 460 core
// The conventions include (N1.4; spliced at the marker by the loader here and by the native core's bake): the fragment's
// pixel comes from fragPixel, never raw gl_FragCoord, so both renderers read it in their target's row convention.
#define SRPSS_CONVENTIONS_FRAGMENT
//@srpss_conventions

layout(location = 0) in vec2 v_uv;
layout(location = 0) out vec4 fragColor;

// Bubble's pass block (N1.6): every value the renderer sets, one std140 block at the pass-block binding
// (SCENE3D_PASS_BLOCK_BINDING). The quad's vertex stage declares the same block, taken from this file
// (rendering.quick.visualizer.implementations.bubble), and the renderer packs it from this declaration
// (rendering.gl_programs.portable.block_layout_from_glsl), so the stages and the packing never disagree.
layout(std140, binding = 18) uniform BubbleDraw {
    mat4 uMatrix;                 // the quad: Qt's item matrix
    vec2 uItemSize;
    int uContentRotationQuarters;

    // --- Card / overlay ---
    vec2 u_resolution;
    float u_dpr;
    // Framebuffer-pixel origin of this visualizer's viewport. The fragment's pixel is WINDOW space, so when the
    // compositor draws the visualizer into the whole-display framebuffer at a non-zero viewport origin the raw value is
    // not card-local. Subtracting this origin restores card-local pixels. A card-sized, origin-zero target passes (0, 0).
    vec2 u_viewport_origin_px;
    // Qt Quick uses interpolated item-local coordinates. The old compositor keeps the framebuffer-coordinate/card-clip
    // branch until Phase-I deletion.
    int u_quick_item_coords;
    vec2 u_target_px;             // the render target's size in pixels (fragPixel's row convention)
    vec4 u_content_rect;          // item-local x, y, width, height
    float u_visual_scale;
    float u_response_radius_scale; // canonical-card radius unit (x world scale) / content height
    float u_border_width;
    float u_fade;
    float u_time;
    float u_playing;

    // --- Energy bands ---
    float u_overall_energy;
    float u_bass_energy;
    float u_mid_energy;
    float u_high_energy;

    // --- Bubble data (max 192 bubbles: bubble_viewport_profile.BUBBLE_RENDER_CAPACITY) ---
    // xy = normalised position (0..1), z = radius (normalised), w = alpha
    int u_bubble_count;
    // Eight compact uint32 class words (32 heroes each) from the SAME authored snapshot. Unlike a radius threshold, this respects
    // original small/big identity during musical pulses and temporary small-to-big promotion. No second hero draw is
    // needed.
    // Four u32 record words fill each vector (heroes 0-127, then 128-191); both block packers preserve their
    // unsigned bits and indexing.
    uvec4 u_big_class_bits;
    uvec4 u_big_class_bits_hi;
    vec4 u_bubbles_pos[192];
    // x = specular_size_factor, y = rotation (reserved), z = spec_ox, w = spec_oy
    vec4 u_bubbles_extra[192];
    // Trail: 3 previous (x,y,strength) samples per bubble, oldest first
    // vec4 elements read .xyz (N5.1): std140 gives a vec3 element 16 bytes anyway, and the native record fills a
    // vec4 array by name.
    vec4 u_bubbles_trail[576];    // 192 * 3
    float u_trail_strength;       // 0.0 = off, 1.0 = full
    float u_tail_opacity;         // max opacity ceiling for tail gradient (0.0-0.85)
    float u_trail_radial_scale;   // canonical-card wake ring geometry in current content heights
    float u_viewport_stroke_extra_half_px; // cached physical half-stroke gradient (Quick only)

    // --- Styling ---
    vec2 u_specular_dir;          // normalised direction to light source
    float u_specular_reference_aspect; // canonical content at this scale/inset (Quick)
    vec4 u_gradient;              // direction XY, centre-relative bias, mode (0/1/2)
    vec4 u_outline_color;         // bubble outline colour (RGBA 0-1)
    vec4 u_specular_color;        // specular highlight colour
    vec4 u_gradient_light;        // gradient light end
    vec4 u_gradient_dark;         // gradient dark end
    vec4 u_pop_color;             // pop flash colour
    float u_rainbow_hue_offset;
    // Optional water-decoration underlay (u_ambient_texture below). Particle glow: linear-light radiance from the
    // same content-local target (u_ambient_light below), present only while some particle glows.
    bool u_ambient_enabled;
    bool u_ambient_light_enabled;
    // The ambient target's content size in texels (ambient_target_size). Its texture may be a larger allocation with
    // the content at its first columns and last rows (the native core's buckets, D14 point 2); in this renderer the
    // texture is the content's size and every ratio below is exactly 1.
    vec2 u_ambient_px;

    // Ghost: one history-backed afterimage ring per bubble. The existing smear history owns temporal
    // position/strength; this shader adds no second pass or clock.
    float u_ghost_alpha;
    float u_ghost_decay;

    // Shell (outline and ghost) thickness per class (Big / Small Bubble Border, 1 = the standard shell), how much of
    // the shell's growth on larger viewports and fullscreen is kept (Border Scaling, 1 = the standard growth), and
    // how far past its radius a hero's shell can reach, in px (bubble_border_reach_px: 4 at the standard shell).
    float u_big_border_scale;
    float u_small_border_scale;
    float u_border_scaling;
    float u_border_reach_px;
};
// The native core's tile pass (bubble_tiles.frag, Current_Plan.md 8.2): per 16 x 16 tile of this pass's target, six
// texels of four bytes, the bits of the bubbles that can reach the tile (the rest every loop below rejects there). Read
// only under the native core (the conventions block's z); this OpenGL renderer binds none and loops over every bubble.
layout(binding = 2) uniform sampler2D u_bubble_tiles;
// Optional water-decoration underlay. The transparent texture is rendered in Bubble's logical content coordinates,
// never over the hero bubbles. Retired default-off presets avoid sampling or allocating this texture entirely.
layout(binding = 0) uniform sampler2D u_ambient_texture;
// Particle glow: linear-light radiance from the same content-local target, present only while some particle glows.
layout(binding = 1) uniform sampler2D u_ambient_light;

// =====================================================================
// Helpers
// =====================================================================

vec3 rgb2hsv(vec3 c) {
    vec4 K = vec4(0.0, -1.0/3.0, 2.0/3.0, -1.0);
    vec4 p = mix(vec4(c.bg, K.wz), vec4(c.gb, K.xy), step(c.b, c.g));
    vec4 q = mix(vec4(p.xyw, c.r), vec4(c.r, p.yzx), step(p.x, c.r));
    float d = q.x - min(q.w, q.y);
    float e = 1.0e-10;
    return vec3(abs(q.z + (q.w - q.y) / (6.0 * d + e)), d / (q.x + e), q.x);
}

vec3 hsv2rgb(vec3 c) {
    vec4 K = vec4(1.0, 2.0/3.0, 1.0/3.0, 3.0);
    vec3 p = abs(fract(c.xxx + K.xyz) * 6.0 - K.www);
    return c.z * mix(K.xxx, clamp(p - K.xxx, 0.0, 1.0), c.y);
}

vec3 apply_rainbow(vec3 rgb, float hue_offset) {
    if (hue_offset < 0.001) return rgb;
    vec3 hsv = rgb2hsv(rgb);
    hsv.x = fract(hsv.x + hue_offset);
    return hsv2rgb(hsv);
}

vec3 srgb_to_linear(vec3 c) {
    return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(vec3(0.04045), c));
}

vec3 linear_to_srgb(vec3 c) {
    c = clamp(c, 0.0, 1.0);
    return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(vec3(0.0031308), c));
}

// =====================================================================
// Main
// =====================================================================

void main() {
    float width = u_resolution.x;
    float height = u_resolution.y;
    if (width <= 0.0 || height <= 0.0) discard;

    vec2 fc;
    if (u_quick_item_coords == 1) {
        fc = v_uv * u_resolution;
    } else {
        float dpr = max(u_dpr, 1.0);
        float fb_h = height * dpr;
        vec2 localFrag = fragPixel(u_target_px) - u_viewport_origin_px;
        fc = vec2(localFrag.x / dpr, (fb_h - localFrag.y) / dpr);
    }

    float authored_scale = (u_quick_item_coords == 1)
        ? max(u_visual_scale, 0.01) : 1.0;
    float border_w = max(1.0, u_border_width);
    float inner_x = (u_quick_item_coords == 1) ? u_content_rect.x : border_w;
    float inner_y = (u_quick_item_coords == 1) ? u_content_rect.y : border_w;
    float inner_w = (u_quick_item_coords == 1)
        ? u_content_rect.z : width - border_w * 2.0;
    float inner_h = (u_quick_item_coords == 1)
        ? u_content_rect.w : height - border_w * 2.0;
    float inner_radius = (u_quick_item_coords == 1)
        ? 0.0 : max(0.0, 8.0 - border_w);
    if (inner_w <= 0.0 || inner_h <= 0.0) discard;

    // Every derivative is taken here, before the first discard a pixel can take alone: a derivative after one is
    // undefined in GLSL (non-uniform control flow) and differs by driver: Vulkan's discard (SPIR-V OpKill) ends the
    // lane (R-210), and on OpenGL the content edge's pixels moved by up to 21 levels once the derivative came first.
    // The two discards above read uniforms only, so they end every lane of a quad together. Implicit-LOD texture
    // reads take derivatives too.
    // tests/test_shader_derivatives.py refuses a derivative after such a discard, or in a non-uniform branch.
    // Remap to 0..1 within inner rect
    vec2 uv = vec2((fc.x - inner_x) / inner_w, (fc.y - inner_y) / inner_h);
    // A real framebuffer pixel is independent of the persisted world scale.
    // The latter may be 0.17 on a large visible card. Using it for AA created
    // subpixel coverage and jagged/disappearing outlines at that geometry.
    float uv_pixel = max(length(vec2(dFdx(uv.y), dFdy(uv.y))), 0.000001);
    // The optional water-decoration underlay and its particle light (composited below).
    vec4 decor = vec4(0.0);
    vec3 particle_light = vec3(0.0);
    if (u_ambient_enabled) {
        // Where the content lies in the allocation, clamped to the content's edge texel centres: a linear read's
        // clamp-to-edge result at the content's own edges, never the allocation's cleared texels past them.
        vec2 allocation = vec2(textureSize(u_ambient_texture, 0));
        vec2 ratio = u_ambient_px / allocation;
        // Its rows: this renderer's target keeps OpenGL's bottom-up rows (the content's top row last); the native
        // core's are top-down (its top row first, at row H - h), which the conventions block's z says (D15).
        vec2 ambient_uv = vec2(uv.x * ratio.x, srpssConventions.z > 0.5 ? 1.0 - (1.0 - uv.y) * ratio.y
                                                                         : 1.0 - uv.y * ratio.y);
        ambient_uv = clamp(ambient_uv, vec2(0.5, allocation.y - u_ambient_px.y + 0.5) / allocation,
                           vec2(u_ambient_px.x - 0.5, allocation.y - 0.5) / allocation);
        decor = texture(u_ambient_texture, ambient_uv);
        if (u_ambient_light_enabled) {
            particle_light = texture(u_ambient_light, ambient_uv).rgb;
        }
    }
    // ---------- No derivative below this line. ----------

    // Discard outside inner content rect (rectangular pre-check)
    if (fc.x < inner_x || fc.x > inner_x + inner_w ||
        fc.y < inner_y || fc.y > inner_y + inner_h) {
        discard;
    }

    // Rounded-rect SDF discard: discard pixels in the corner radius zone
    // that fall outside the rounded inner rect
    if (inner_radius > 0.5) {
        // Position relative to inner rect origin
        float ix = fc.x - inner_x;
        float iy = fc.y - inner_y;
        // Check each corner
        float r = inner_radius;
        vec2 d = vec2(0.0);
        bool in_corner = false;
        if (ix < r && iy < r) { d = vec2(r - ix, r - iy); in_corner = true; }
        else if (ix > inner_w - r && iy < r) { d = vec2(ix - (inner_w - r), r - iy); in_corner = true; }
        else if (ix < r && iy > inner_h - r) { d = vec2(r - ix, iy - (inner_h - r)); in_corner = true; }
        else if (ix > inner_w - r && iy > inner_h - r) { d = vec2(ix - (inner_w - r), iy - (inner_h - r)); in_corner = true; }
        if (in_corner && (d.x * d.x + d.y * d.y) > r * r) discard;
    }

    float aspect = inner_w / max(inner_h, 1.0);
    float specular_aspect = (u_quick_item_coords == 1)
        ? u_specular_reference_aspect : aspect;

    float px = (u_quick_item_coords == 1)
        ? uv_pixel
        : 1.0 / (max(inner_h, 1.0) * max(u_dpr, 1.0));
    float style_px = authored_scale / max(inner_h, 1.0);
    float response_scale = (u_quick_item_coords == 1) ? u_response_radius_scale : 1.0;
    
    // --- Background gradient ---
    // Gradient direction now follows "brightest point location" semantics.
    // Radial special cases retain their existing mode semantics.
    vec2 center = vec2(0.5, 0.5);
    vec2 grad_dir = u_gradient.xy;
    float gradient_mode = u_gradient.w;
    float grad_t;
    if (gradient_mode == 1.0 || gradient_mode == 2.0) {
        // Radial center-out modes.
        vec2 radial_delta = vec2((uv.x - center.x) * aspect, uv.y - center.y);
        float radial_dist = length(radial_delta);
        float max_radial = max(length(vec2(0.5 * aspect, 0.5)), 0.0001);
        float norm = clamp(radial_dist / max_radial, 0.0, 1.0);
        // Slightly gentler than the first corrective pass so the center-to-edge
        // transition reads more softly in-card.
        float radial_t = pow(norm, 1.40);
        // "Center Out" keeps the brightest point at the center and darkens
        // toward the outside. Reverse flips that relationship.
        grad_t = (gradient_mode == 2.0) ? radial_t : (1.0 - radial_t);
    } else {
        grad_t = dot(uv - center, grad_dir) + 0.5 + u_gradient.z;
        grad_t = clamp(grad_t, 0.0, 1.0);
    }
    
    vec4 bg_light = u_gradient_light;
    vec4 bg_dark = u_gradient_dark;
    
    // Apply rainbow hue shift to gradient
    bg_light.rgb = apply_rainbow(bg_light.rgb, u_rainbow_hue_offset);
    bg_dark.rgb = apply_rainbow(bg_dark.rgb, u_rainbow_hue_offset);
    
    vec4 bg = mix(bg_dark, bg_light, grad_t);
    
    // --- Accumulate bubble contributions ---
    vec4 result = bg;
    if (u_ambient_enabled) {
        // The separate point pass stores premultiplied RGBA. Convert the
        // composited background back to straight RGB so the EXACT existing
        // Bubble wake/ghost/hero mix operations continue unchanged.
        float a = clamp(decor.a, 0.0, 1.0);
        // Emissive RGB is not coverage. A halo can have essentially zero
        // alpha while still lighting the water; discarding it here forced
        // previous glow revisions to inflate opacity into solid spheres.
        float light = max(max(decor.r, decor.g), decor.b);
        if (a > 0.00001 || light > 0.00001) {
            float coverage_a = a + bg.a * (1.0 - a);
            // For translucent gradients, let visible emitted light contribute
            // output coverage without turning the halo into a solid disk.
            float emission_a = clamp(max(0.0, light - a), 0.0, 1.0) * (1.0 - bg.a);
            float combined_a = clamp(coverage_a + emission_a, 0.0, 1.0);
            result.rgb = (decor.rgb + bg.rgb * bg.a * (1.0 - a))
                / max(combined_a, 0.00001);
            result.a = combined_a;
        }
        if (u_ambient_light_enabled) {
            // Emitted particle light is added in LINEAR light, as light adds,
            // so a halo's faint tail stays visible instead of dying in gamma
            // space. It fills only the headroom left above the water, in its
            // own hue: overlapping halos and hot cores reach full brightness
            // smoothly instead of clipping to a flat or washed-out plateau.
            // At zero light this is exactly the previous result.
            vec3 light = particle_light;
            float emitted = max(max(light.r, light.g), light.b);
            if (emitted > 0.0) {
                vec3 base = srgb_to_linear(clamp(result.rgb, 0.0, 1.0));
                float headroom = max(1.0 - max(max(base.r, base.g), base.b), 0.0);
                float fill = headroom > 0.0
                    ? headroom * (1.0 - exp(-emitted / headroom)) / emitted
                    : 0.0;
                vec3 added = light * fill;
                float lit_a = result.a
                    + (1.0 - result.a) * clamp(max(max(added.r, added.g), added.b), 0.0, 1.0);
                result.rgb = linear_to_srgb((base * result.a + added) / max(lit_a, 0.00001));
                result.a = lit_a;
            }
        }
    }
    
    // Outline and specular colours (with rainbow)
    vec4 outline_col = u_outline_color;
    outline_col.rgb = apply_rainbow(outline_col.rgb, u_rainbow_hue_offset);
    vec4 spec_col = u_specular_color;
    spec_col.rgb = apply_rainbow(spec_col.rgb, u_rainbow_hue_offset);
    vec4 pop_col = u_pop_color;
    pop_col.rgb = apply_rainbow(pop_col.rgb, u_rainbow_hue_offset);
    
    int count = min(u_bubble_count, 192);
    // The bubbles each loop below visits, as six words of bits (bubble i at bit i % 32 of word i / 32), in index order
    // as before: under the native core the tile pass's words for this pixel's tile (bubble_tiles.frag: a cleared bit
    // is a bubble every loop rejects at every pixel of the tile, so skipping it changes no pixel); else, and past the
    // tile grid, every live bubble.
    uint visit[6];
    for (int word = 0; word < 6; word++) {
        int left = count - word * 32;
        visit[word] = left >= 32 ? 0xffffffffu : (left > 0 ? (1u << uint(left)) - 1u : 0u);
    }
    if (srpssConventions.z > 0.5) {
        ivec2 tile = ivec2(fragPixel(u_target_px)) / 16;
        ivec2 grid = textureSize(u_bubble_tiles, 0) / ivec2(6, 1);
        if (all(lessThan(tile, grid))) {
            for (int word = 0; word < 6; word++) {
                uvec4 b = uvec4(texelFetch(u_bubble_tiles, ivec2(tile.x * 6 + word, tile.y), 0) * 255.0 + 0.5);
                visit[word] = b.x | (b.y << 8) | (b.z << 16) | (b.w << 24);
            }
        }
    }
    float viewport_stroke_extra_half_px = (u_quick_item_coords == 1)
        ? clamp(u_viewport_stroke_extra_half_px, 0.0, 1.25)
        : 0.0;
    // --- Water ripple wake trail behind each moving bubble ---
    // Each bubble's 3 trail samples become ripple source points at
    // different ages. At each source we draw concentric expanding rings
    // using sin(dist * freq) modulated by a Gaussian decay envelope.
    // Oldest sample = largest rings, most faded.  Newest = tightest, strongest.
    // The result is a subtle watery wake behind moving bubbles.
    if (u_trail_strength > 0.001 && u_tail_opacity > 0.001) {
        float trail_strength = clamp(u_trail_strength, 0.0, 1.5);
        float opacity_cap = clamp(u_tail_opacity, 0.0, 0.85);
        vec2 uv_aspect = vec2(uv.x * aspect, uv.y);
        // The old compositor never uploads the Quick-only uniform; it draws the
        // canonical card. Bubble history is already in this card's coordinates
        // at the canonical card's scale (the simulation moves in canonical-card
        // units on every shape), so only the ring constants need projecting.
        float trail_radial_scale = (u_quick_item_coords == 1)
            ? clamp(u_trail_radial_scale, 0.01, 100.0)
            : 1.0;

        // Ripple ring parameters are authored in canonical content heights;
        // distance here is in current content heights.
        float ring_freq = 220.0 / trail_radial_scale;
        float ring_thickness = 0.38;      // how sharp the rings are (0=needle, 1=solid)
        float max_ripple_radius = 0.12 * trail_radial_scale;
        // The fragment's square grown by 3 px, for the per-bubble reject below. Written with fma, never from
        // uv_aspect: built from uv_aspect (a second use of it, likely no longer fused into each sample's delta) this
        // reject changed about a quarter of the four takes' Vulkan frames by rounding alone (OpenGL unchanged).
        vec2 wake_frag_lo = vec2(fma(uv.x, aspect, -3.0 * px), uv.y - 3.0 * px);
        vec2 wake_frag_hi = vec2(fma(uv.x, aspect, 3.0 * px), uv.y + 3.0 * px);

        for (int word = 0; word < 6; word++) for (uint bits = visit[word]; bits != 0u; bits &= bits - 1u) {
            int i = word * 32 + findLSB(bits);
            vec4 bpos = u_bubbles_pos[i];
            float brad = bpos.z * response_scale;
            float balpha = bpos.w;
            // Output-preserving per-bubble reject (item 8b: after the hero reject this loop was the pass's largest
            // stage, every fragment paying three samples' square tests for every live bubble). Each sample's own
            // reject below skips it past ripple_r + 2 px along either axis from its source, and every sample's ripple_r
            // is at most the oldest's (age 1: 8 radii x the trail strength, under the same cap), wake_reach. A
            // fragment more than wake_reach + 3 px outside the box of the bubble's three sources is therefore
            // rejected by all three samples' tests, with 1 px to spare for rounding: skipping the bubble here changes
            // no pixel (tests/test_bubble_wake_reject.py). Its terms are per bubble only, the px terms per
            // fragment outside the loop.
            vec2 wake_lo = min(min(u_bubbles_trail[i * 3].xy, u_bubbles_trail[i * 3 + 1].xy),
                               u_bubbles_trail[i * 3 + 2].xy) * vec2(aspect, 1.0);
            vec2 wake_hi = max(max(u_bubbles_trail[i * 3].xy, u_bubbles_trail[i * 3 + 1].xy),
                               u_bubbles_trail[i * 3 + 2].xy) * vec2(aspect, 1.0);
            float wake_reach = min(brad * 8.0 * trail_strength, max_ripple_radius);
            if (any(lessThan(wake_frag_hi, wake_lo - wake_reach))
                || any(greaterThan(wake_frag_lo, wake_hi + wake_reach))) continue;
            if (balpha < 0.01 || brad < 2.0 * px) continue;

            // Process each of the 3 trail samples as a ripple source
            // age_factor: 0=oldest (most expanded/faded), 2=newest (tightest)
            for (int s = 0; s < 3; s++) {
                vec3 sample_data = u_bubbles_trail[i * 3 + s].xyz;
                float strength = sample_data.z;
                if (strength < 0.001) continue;

                vec2 src = vec2(sample_data.x * aspect, sample_data.y);
                vec2 delta = uv_aspect - src;

                // Age determines how far the ripples have expanded:
                // oldest sample (s=0) → age 1.0, newest (s=2) → age 0.15
                float age = mix(1.0, 0.15, float(s) / 2.0);

                // The head radius is already projected at the canonical scale.
                float wake_brad = brad;
                float ripple_r = wake_brad * (2.0 + age * 6.0) * trail_strength;
                ripple_r = min(ripple_r, max_ripple_radius);

                // Output-preserving cheap square reject before length/sin/exp.
                // Bubble's wake is O(fragments * bubbles * samples); CUSTOM
                // viewport area can multiply fragments substantially, so avoid
                // paying the expensive radial path for obviously distant pixels.
                float ripple_bound = ripple_r + 2.0 * px;
                if (abs(delta.x) > ripple_bound || abs(delta.y) > ripple_bound) continue;
                float dist = length(delta);
                if (dist > ripple_bound) continue;

                // Concentric ring pattern: sin wave creates rings
                float wave = sin(dist * ring_freq - age * 12.0);
                // Sharpen the wave into thin rings
                float ring = smoothstep(1.0 - ring_thickness, 1.0, wave);

                // Gaussian decay: rings fade with distance from source
                float sigma = ripple_r * 0.45;
                float decay = exp(-(dist * dist) / (2.0 * sigma * sigma));

                // Fade out at the very centre (avoid bright dot on top of bubble)
                float centre_fade = smoothstep(wake_brad * 0.3, wake_brad * 0.9, dist);

                // Outer edge fade
                float edge_fade = 1.0 - smoothstep(ripple_r * 0.7, ripple_r, dist);

                // Older ripples are fainter
                float age_fade = mix(0.25, 1.0, float(s) / 2.0);

                float ripple_alpha = ring * decay * centre_fade * edge_fade
                                   * age_fade * strength * balpha
                                   * trail_strength * opacity_cap;
                if (ripple_alpha <= 0.001) continue;

                // Subtle watery colour: mostly outline, slightly brightened
                vec3 ripple_rgb = mix(outline_col.rgb, vec3(1.0), 0.3 + dist / ripple_r * 0.15);

                float blend = clamp(ripple_alpha * u_fade * 0.55, 0.0, opacity_cap * 0.5);
                result.rgb = mix(result.rgb, ripple_rgb, blend);
                result.a = max(result.a, blend * 0.4);
            }
        }
    }

    // --- Ghost pass: one slowly fading historical outline behind each bubble ---
    // Reuse the oldest smear sample instead of adding another history buffer,
    // simulation state, timer, or fragment loop. `u_ghost_decay` follows the
    // existing mode convention: larger values decay faster.
    if (u_ghost_alpha > 0.001) {
        float ga = clamp(u_ghost_alpha, 0.0, 1.0);
        float ghost_decay = clamp(u_ghost_decay, 0.1, 1.0);
        // Keep the afterimage gentler than the first retained pass. The
        // simulation history already owns temporal decay; this only shapes it.
        float ghost_decay_exponent = mix(0.40, 1.90, ghost_decay);
        float ghost_history_weight = mix(0.98, 0.68, ghost_decay);
        for (int word = 0; word < 6; word++) for (uint bits = visit[word]; bits != 0u; bits &= bits - 1u) {
            int i = word * 32 + findLSB(bits);
            vec4 bpos = u_bubbles_pos[i];
            vec2 bxy = bpos.xy;
            float brad = bpos.z * response_scale;
            float balpha = bpos.w;
            if (balpha < 0.01 || brad < 2.0 * px) continue;

            vec3 history = u_bubbles_trail[i * 3].xyz;
            // The oldest sample stores 0.45 * the simulation smear strength.
            // Normalize that falloff so Ghost opacity is controlled by the
            // actual temporal strength, then shape fade speed with the setting.
            float history_strength = clamp(history.z / 0.45, 0.0, 1.0);
            if (history_strength <= 0.001) continue;

            // History is already projected into renderer-normalized content
            // coordinates by BubbleSimulation. Reusing the ripple wake
            // baseline-pixel compression here made Ghost motion disappear as
            // CUSTOM width/height grew, so consume the authored history once.
            vec2 history_xy = history.xy;
            vec2 ghost_xy = mix(bxy, history_xy, ghost_history_weight);
            float ghost_r = brad * 1.18;
            vec2 gdelta = uv - ghost_xy;
            gdelta.x *= aspect;
            uint ghost_class_word = (i < 128) ? u_big_class_bits[i >> 5] : u_big_class_bits_hi[(i >> 5) - 4];
            float ghost_scale = ((ghost_class_word & (1u << uint(i & 31))) != 0u)
                ? u_big_border_scale : u_small_border_scale;
            float ghost_stroke = max(0.3 * px, clamp(1.0 * (bpos.z * 1.18 / 0.04), 0.4, 1.5) * style_px - 0.5 / inner_h)
                * ghost_scale;
            float ghost_bound = ghost_r + ghost_stroke + 2.0 * px;
            if (abs(gdelta.x) > ghost_bound || abs(gdelta.y) > ghost_bound) continue;

            // Keep the non-linear decay shaping behind the cheap square reject:
            // it now runs only for fragments near this ghost rather than for
            // every fragment x bubble pair in the existing Ghost loop.
            float ghost_fade = pow(history_strength, ghost_decay_exponent);
            if (ghost_fade <= 0.001) continue;
            float gdist = length(gdelta);

            float ghost_ring = 1.0 - smoothstep(max(0.0, ghost_stroke - px * 0.5), ghost_stroke + px * 0.5, abs(gdist - ghost_r));
            ghost_ring *= balpha * ga * ghost_fade * 0.45;

            if (ghost_ring > 0.001) {
                vec3 ghost_rgb = mix(outline_col.rgb, vec3(1.0), 0.15);
                result.rgb = mix(result.rgb, ghost_rgb, ghost_ring * u_fade);
                result.a = max(result.a, ghost_ring * u_fade * 0.3);
            }
        }
    }

    // One existing hero loop, two logical blend accumulators. A big bubble
    // masks *only the small hero-body contribution* underneath its true
    // rendered circular silhouette; existing gradient, ambient decorations,
    // wakes and ghosts retain their original pass ownership. Big heroes shade
    // exactly once and keep their original relative draw order.
    vec4 hero_underlay = result;
    vec4 small_heroes = hero_underlay;
    vec4 big_heroes = hero_underlay;
    float big_coverage = 0.0;
    for (int word = 0; word < 6; word++) for (uint bits = visit[word]; bits != 0u; bits &= bits - 1u) {
        int i = word * 32 + findLSB(bits);
        vec4 bpos = u_bubbles_pos[i];
        vec2 bxy = bpos.xy;       // bubble center (normalised 0..1)
        float brad = bpos.z * response_scale; // authored response projected once
        float balpha = bpos.w;    // bubble alpha (1.0 normal, <1.0 fading/popping)
        
        if (balpha < 0.01) continue;
        uint class_word = (i < 128) ? u_big_class_bits[i >> 5] : u_big_class_bits_hi[(i >> 5) - 4];
        bool hero_big = (class_word & (1u << uint(i & 31))) != 0u;
        result = hero_big ? big_heroes : small_heroes;

        float spec_size_factor = u_bubbles_extra[i].x;
        float spec_ox = u_bubbles_extra[i].z;
        float spec_oy = u_bubbles_extra[i].w;
        
        // Distance from fragment to bubble center (aspect-corrected)
        vec2 delta = uv - bxy;
        delta.x *= aspect;
        // Output-preserving square reject (item 8b's measured offender: this loop ran its whole body for every
        // fragment x live hero, about 55 % of the pass at 4K). Past r + 4 px along either axis the fragment lies
        // outside the outline's outer edge (r + stroke + 0.5 px, the stroke at most 2.6 px at the standard shell; the
        // reach grows with the Border settings, bubble_border_reach_px), the body's and the dot's edge (r + 0.5 px) and
        // the big heroes' own reject below (r + px): the ring, the dot, the specular and the coverage are each exactly 0
        // there, mix() leaves both layers unchanged, and skipping is byte-identical (tests/test_bubble_hero_reject.py).
        float hero_reach = brad + u_border_reach_px * px;
        if (abs(delta.x) > hero_reach || abs(delta.y) > hero_reach) continue;
        float dist = length(delta);

        // Radius in aspect-corrected space
        float r = brad;
        // Exact rendered radius, not a guessed class/radius threshold. Cheap
        // square reject keeps the extra coverage smoothstep local to big heads.
        if (hero_big && abs(delta.x) <= r + px && abs(delta.y) <= r + px) {
            float body_cover = 1.0 - smoothstep(max(0.0, r - px), r + px, dist);
            big_coverage = max(big_coverage, body_cover * clamp(balpha, 0.0, 1.0));
        }

        // Physical Bubble outline gradient.  Canonical heads now start at
        // 0.80px per side (~1.6px total) instead of the historical ~0.6px
        // complete outline.  Geometry/profile changes add a cached physical
        // half-stroke amount; it is deliberately NOT multiplied by effect scale,
        // avoiding the old late/accelerating ramp that approached ~6px total.
        // Radius proportionality remains useful for genuinely larger heads, but
        // the final physical ceiling is 2.35px per side (~4.7px total).
        // Big heroes draw 0.25px per side firmer, ceiling included (operator, 22 Nov:
        // display-wide outlines read thin); small heroes and the ambience are unchanged.
        float big_extra_half_px = hero_big ? 0.25 : 0.0;
        float stroke = max(0.80 * px, min(r * 0.0375, 1.8 * style_px)) + big_extra_half_px * px;
        stroke = min((2.35 + big_extra_half_px) * px,
            stroke + viewport_stroke_extra_half_px * px);
        // Border Scaling: the shell's growth over the same bubble's on a standard card (style at 1 px, no viewport
        // firming), kept in that proportion. The standard growth (1) skips it, so the standard shell is unchanged.
        if (u_border_scaling != 1.0) {
            float card_stroke = max(0.80 * px, min(r * 0.0375, 1.8 * px)) + big_extra_half_px * px;
            stroke = max(0.30 * px, card_stroke + (stroke - card_stroke) * u_border_scaling);
        }
        stroke *= hero_big ? u_big_border_scale : u_small_border_scale;

        // --- Tiny bubble shortcut (< ~4px radius) ---
        float tiny_threshold = 4.0 * px;
        if (r < tiny_threshold) {
            // Simple filled dot
            float dot_alpha = (1.0 - smoothstep(max(0.0, r - px * 0.5), r + px * 0.5, dist)) * balpha;
            // Pop flash: tint with pop colour when fading
            vec4 dot_col = (balpha < 0.9) ? pop_col : outline_col;
            result = mix(result, dot_col, dot_alpha * u_fade);
            if (hero_big) big_heroes = result;
            else small_heroes = result;
            continue;
        }
        
        // --- Outline ring (SDF) ---
        float ring_dist = abs(dist - r);
        float ring_alpha = 1.0 - smoothstep(max(0.0, stroke - px * 0.5), stroke + px * 0.5, ring_dist);
        ring_alpha *= balpha;
        
        // Pop flash: when alpha < 0.9, bubble is popping — tint outline
        vec4 ring_col = (balpha < 0.9) ? mix(outline_col, pop_col, 1.0 - balpha) : outline_col;
        result = mix(result, ring_col, ring_alpha * u_fade);
        
        // --- Specular highlight (small filled ellipse) ---
        // Offset from bubble center toward light source, with per-bubble mutation
        float spec_offset = r * 0.35;
        vec2 spec_center = bxy + vec2(u_specular_dir.x / aspect, -u_specular_dir.y) * spec_offset
                         + vec2(spec_ox * r * (specular_aspect / aspect), spec_oy * r);
        
        vec2 spec_delta = uv - spec_center;
        spec_delta.x *= aspect;
        float spec_dist = length(spec_delta);
        
        // Specular radius scales with bubble radius and pulse
        float spec_r = r * 0.18 * spec_size_factor;
        
        // Crescent shape: elongate in the light direction for larger bubbles
        // For the crescent effect, use an ellipse stretched perpendicular to light
        // Preserve the canonical local highlight as the viewport changes shape.
        // spec_delta is already isotropic; another current-aspect multiplier
        // would rotate the light ellipse during a width-only edge resize.
        vec2 adj_dir = vec2(u_specular_dir.x * specular_aspect, -u_specular_dir.y);
        vec2 spec_dir_norm = normalize(adj_dir);
        vec2 spec_perp = vec2(-spec_dir_norm.y, spec_dir_norm.x);
        
        // Project delta onto light dir and perpendicular
        float d_along = dot(spec_delta, spec_dir_norm);
        float d_perp = dot(spec_delta, spec_perp);
        
        // Elliptical distance (stretched along perpendicular for crescent look)
        float crescent_stretch = mix(1.0, 1.6, smoothstep(0.02, 0.06, bpos.z));
        float spec_ell_dist = sqrt(d_along * d_along + (d_perp * d_perp) / (crescent_stretch * crescent_stretch));
        
        float spec_alpha = 1.0 - smoothstep(max(0.0, spec_r - px * 0.5), spec_r + px * 0.5, spec_ell_dist);
        // Only draw specular inside the bubble
        spec_alpha *= 1.0 - smoothstep(max(0.0, r - px * 0.5), r + px * 0.5, dist);
        spec_alpha *= balpha;
        
        result = mix(result, spec_col, spec_alpha * u_fade);
        if (hero_big) big_heroes = result;
        else small_heroes = result;
    }

    // Preserve the big layer exactly if no small body contributes; only the
    // separate small hero contribution disappears beneath big silhouettes.
    // Wake, ghost, gradient and ambient are never cleared into a flat disk.
    result = big_heroes + (small_heroes - hero_underlay) * (1.0 - big_coverage);

    // Final alpha
    result.a *= u_fade;
    
    fragColor = result;
}
