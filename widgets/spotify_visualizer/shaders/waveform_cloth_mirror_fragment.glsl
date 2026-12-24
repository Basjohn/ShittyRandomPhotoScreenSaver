layout(std140, binding = 18) uniform WaveformClothMirror {
    vec2 uViewport;
    vec2 u_target_px;
} blk_WaveformClothMirror;


layout(binding = 0) uniform sampler2D uPaint;   // the layers' paint, weighted by how near they stand
layout(binding = 1) uniform sampler2D uLeft;    // the light left behind them (a)
layout(location=0) out vec4 Picture;
void main() {
    ivec2 at=ivec2(min(gl_FragCoord.xy,blk_WaveformClothMirror.uViewport-1.0));
    vec4 paint=texelFetch(uPaint,at,0);
    float cover=clamp(1.0-texelFetch(uLeft,at,0).a,0.0,1.0);
    vec3 colour=paint.a>0.0?max(paint.rgb/paint.a,vec3(0.0)):vec3(0.0);
    colour/=1.0+dot(colour,vec3(0.2126,0.7152,0.0722));
    Picture=vec4(colour*cover,cover);
}
