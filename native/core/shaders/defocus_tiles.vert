#version 440
// The defocus gather over the tiles defocus_tiles.comp listed: one instanced quad (a strip of 4) a tile, placed from its
// memory rows into raw clip space as defocus_sprites.vert places its discs. The gather's fragment reads its own pixel
// (fragPixel), so what a pixel is drawn is the full-frame triangle's.
layout(binding = 1) uniform sampler2D uColour;
layout(std430, binding = 4) readonly buffer Tiles { uint tiles[]; };  // column | row << 16

const float TILE = 32.0;    // defocus_tiles.comp

void main() {
    uint tile = tiles[gl_InstanceIndex];
    vec2 corner = vec2(float(gl_VertexIndex & 1), float((gl_VertexIndex >> 1) & 1));
    vec2 pixel = (vec2(float(tile & 0xFFFFu), float(tile >> 16)) + corner) * TILE;
    gl_Position = vec4(pixel / vec2(textureSize(uColour, 0)) * 2.0 - 1.0, 0.0, 1.0);
}
