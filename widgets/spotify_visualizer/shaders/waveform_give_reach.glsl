layout(local_size_x=2) in;                        // a group for the 64 samples a group of the blur writes
layout(rgba32f,binding=0) readonly uniform image2D uField;
layout(std430,binding=1) writeonly buffer FloorGiveReach { vec4 giveReach[]; } blk_FloorGiveReach;
const int GIVE_TILE=32;
layout(std140, binding = 16) uniform FloorGiveBlurDispatch {
    vec4 uGiveBlur;
} blk_FloorGiveBlurDispatch;

const float FAR=5.3;
void main() {
    int tile=int(gl_GlobalInvocationID.x),samples=int(blk_FloorGiveBlurDispatch.uGiveBlur.x);
    if(tile*GIVE_TILE>=samples || tile>=blk_FloorGiveReach.giveReach.length())return;
    vec4 deepest=vec4(0),low=vec4(1e9),high=vec4(-1e9),flattest=vec4(1e9);
    int first=max(tile*GIVE_TILE-GIVE_TILE/2,0),last=min(tile*GIVE_TILE+GIVE_TILE+GIVE_TILE/2,samples);
    for(int column=first;column<last;column++) {
        vec4 centre=imageLoad(uField,ivec2(column,1));
        deepest=max(deepest,imageLoad(uField,ivec2(column,0)));
        low=min(low,centre);high=max(high,centre);
        flattest=min(flattest,imageLoad(uField,ivec2(column,2)));
    }
    vec2 reach=vec2(1e9,-1e9);
    for(int owner=0;owner<4;owner++) if(deepest[owner]>0.0) {
        float far=FAR/sqrt(flattest[owner]);
        reach=vec2(min(reach.x,low[owner]-far),max(reach.y,high[owner]+far));
    }
    blk_FloorGiveReach.giveReach[tile]=vec4(reach,1.0,0.0);
}
