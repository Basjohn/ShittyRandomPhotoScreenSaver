layout(local_size_x=8,local_size_y=8) in;
layout(rgba16f,binding=0) uniform readonly image3D uFogInject;
layout(rgba16f,binding=1) uniform writeonly image3D uFogIntegrated;
layout(std140, binding = 16) uniform FogVolumeDispatch {
    mat4 uFogInvView;
    vec4 uFogLens;
    vec4 uFogRange;
} blk_FogVolumeDispatch;

float fogDepthFraction(float depth) {
    if(blk_FogVolumeDispatch.uFogLens.w>0.0) {
        float focus=max(blk_FogVolumeDispatch.uFogRange.w-1.0,0.0);
        return (asinh((depth-focus)/blk_FogVolumeDispatch.uFogLens.w)-asinh((blk_FogVolumeDispatch.uFogRange.x-focus)/blk_FogVolumeDispatch.uFogLens.w)) /
            (asinh((blk_FogVolumeDispatch.uFogRange.y-focus)/blk_FogVolumeDispatch.uFogLens.w)-asinh((blk_FogVolumeDispatch.uFogRange.x-focus)/blk_FogVolumeDispatch.uFogLens.w));
    }
    return log(max(depth,blk_FogVolumeDispatch.uFogRange.x)/blk_FogVolumeDispatch.uFogRange.x)/log(blk_FogVolumeDispatch.uFogRange.y/blk_FogVolumeDispatch.uFogRange.x);
}
float fogSliceDepth(float f) {
    if(blk_FogVolumeDispatch.uFogLens.w>0.0) {
        float focus=max(blk_FogVolumeDispatch.uFogRange.w-1.0,0.0);
        return focus+blk_FogVolumeDispatch.uFogLens.w*sinh(mix(asinh((blk_FogVolumeDispatch.uFogRange.x-focus)/blk_FogVolumeDispatch.uFogLens.w),
            asinh((blk_FogVolumeDispatch.uFogRange.y-focus)/blk_FogVolumeDispatch.uFogLens.w),f/blk_FogVolumeDispatch.uFogRange.z));
    }
    return blk_FogVolumeDispatch.uFogRange.x*pow(blk_FogVolumeDispatch.uFogRange.y/blk_FogVolumeDispatch.uFogRange.x,f/blk_FogVolumeDispatch.uFogRange.z);
}

void main() {
    ivec3 size=imageSize(uFogInject);
    ivec2 column=ivec2(gl_GlobalInvocationID.xy);
    if(any(greaterThanEqual(column,size.xy))) return;
    vec2 ndc=(vec2(column)+0.5)/vec2(size.xy)*2.0-1.0;
    // World length per unit of view depth along this column's ray.
    float stretch=length(vec3(ndc*blk_FogVolumeDispatch.uFogLens.xy,1.0));
    vec3 scatter=vec3(0.0);
    float transmittance=1.0;
    for(int k=0;k<size.z;k++) {
        vec4 medium=imageLoad(uFogInject,ivec3(column,k));
        float slice=exp(-medium.a*(fogSliceDepth(float(k+1))-fogSliceDepth(float(k)))*stretch);
        scatter+=transmittance*medium.rgb*(1.0-slice);
        transmittance*=slice;
        imageStore(uFogIntegrated,ivec3(column,k),vec4(scatter,transmittance));
    }
}
