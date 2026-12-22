"""Water lying on rough ground (N4.d), for any mode that has one: Waveform's puddles, later a street in the rain.

It owns no ground and no plane. A mode says how high its ground stands at a point and how high the water does; from the
depth between them alone come how dark the ground gets, how much of a mirror it is and how flat. Depth runs on from dry
through damp to a pool, so nothing is a cut-out: the ground's own height draws the shore. Ripples are a slope the mode
gives. ``pooledHeight`` is there for a ground without hollows of its own: broad ones from a fixed seed, which more water
fills and never moves."""
from __future__ import annotations

#: Damp ground this far above the water is as dark as wet ground gets (units of the height given), and how much of its
#: colour is left there; how deep water has to be to lie flat over the grain, and how deep to hide half of the ground.
DAMP_REACH, DAMP_COLOUR, FILM_DEPTH, CLEAR_DEPTH = .16, .28, .014, .3

WET_GROUND_GLSL = f"""
const float DAMP_REACH={DAMP_REACH!r}, DAMP_COLOUR={DAMP_COLOUR!r}, FILM_DEPTH={FILM_DEPTH!r}, CLEAR_DEPTH={CLEAR_DEPTH!r};
""" + """
struct WetGround {
    float damp;     // 0 dry .. 1 as dark as wet ground gets
    float water;    // 0 the ground's own grain .. 1 flat water over it
    float shore;    // 1 on the line where the water meets the ground, where it curls up and catches light
    float ground;   // what is left of the ground's colour there: it darkens under water and never vanishes
};
// `depth`: the water's height less the ground's. `blur`: how far the depth runs over one pixel, so a far shore is a tone
// and no row of teeth.
WetGround wetGround(float depth, float blur) {
    WetGround wet;
    float soft=0.5*blur;
    float near=clamp(1.0+(depth-soft)/(DAMP_REACH+blur),0.0,1.0);
    wet.damp=near*near;
    wet.water=smoothstep(-soft,FILM_DEPTH+soft,depth);
    float line=(depth-0.5*FILM_DEPTH)/(FILM_DEPTH+soft);
    wet.shore=exp(-2.0*line*line)*FILM_DEPTH/(FILM_DEPTH+soft);
    wet.ground=mix(1.0,DAMP_COLOUR,wet.damp)*exp(-0.7*max(depth,0.0)/CLEAR_DEPTH);
    return wet;
}
float wetHash(ivec2 cell) {
    uvec2 q=uvec2(cell)*uvec2(1597334673u,3812015801u);
    uint n=(q.x^q.y)*1597334673u;
    n^=n>>15; n*=2246822519u; n^=n>>13;
    return float(n>>8)/16777215.0;
}
float wetNoise(vec2 p) {
    ivec2 cell=ivec2(floor(p));
    vec2 f=fract(p);
    f=f*f*f*(f*(f*6.0-15.0)+10.0);
    return mix(mix(wetHash(cell),wetHash(cell+ivec2(1,0)),f.x),
               mix(wetHash(cell+ivec2(0,1)),wetHash(cell+ivec2(1,1)),f.x),f.y);
}
// Ground with broad hollows, about 0 to 1 high (half of it above 0.5), `at` in hollows' widths. `ragged`: how far finer
// ground breaks the shores up. `footprint`: one pixel's width in the same units; ground finer than it is left level.
float pooledHeight(vec2 at, float ragged, float footprint) {
    const mat2 TURN=mat2(0.8,0.6,-0.6,0.8);
    float height=0.0, share=0.5, whole=0.0, width=1.0;
    for(int i=0;i<3;i++) {
        height+=share*(wetNoise(at)-0.5); whole+=share*share;
        at=TURN*at*2.03+vec2(17.3,9.1); share*=0.5; width*=0.49;
    }
    height=0.5+height/sqrt(whole)*0.62;
    share=0.09*ragged;
    for(int i=0;i<3;i++) {
        height+=share*(wetNoise(at)-0.5)*(1.0-smoothstep(0.4,1.6,footprint/width));
        at=TURN*at*2.61+vec2(5.7,31.9); share*=0.6; width*=0.38;
    }
    return height;
}
"""

__all__ = ["WET_GROUND_GLSL"]
