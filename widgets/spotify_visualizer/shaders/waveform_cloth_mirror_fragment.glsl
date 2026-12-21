layout(std140, binding = 18) uniform WaveformClothMirror {
    vec2 uViewport;
    vec2 u_target_px;
};


layout(binding = 0) uniform sampler2D uPaint;   // the layers' paint, weighted by how near they stand
layout(binding = 1) uniform sampler2D uLeft;    // the light left behind them (a), and their height by how much each hides (r, g)
layout(location=0) out vec4 Picture;
layout(location=1) out vec4 Stood;
void main() {
    ivec2 at=ivec2(min(gl_FragCoord.xy,uViewport-1.0));
    vec4 paint=texelFetch(uPaint,at,0), left=texelFetch(uLeft,at,0);
    float cover=clamp(1.0-left.a,0.0,1.0);
    vec3 colour=paint.a>0.0?max(paint.rgb/paint.a,vec3(0.0)):vec3(0.0);
    colour/=1.0+dot(colour,vec3(0.2126,0.7152,0.0722));
    Picture=vec4(colour*cover,cover);
    Stood=vec4(left.g>0.0?left.r/left.g*cover:0.0,cover,0.0,1.0);
}
