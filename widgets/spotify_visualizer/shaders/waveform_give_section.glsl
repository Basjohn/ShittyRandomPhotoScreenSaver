
struct Knot {vec4 p;vec4 q;vec4 tangent;vec4 side;vec4 tint;};
struct Path {vec4 meta;vec4 extra;vec4 colourA;vec4 colourB;Knot knots[256];};
layout(std430,binding=0) readonly buffer Paths {Path paths[];} blk_Paths;
layout(std140, binding = 16) uniform FloorGiveSectionDispatch {
    vec4 uFieldOrigin;
    float uFieldSide;
    vec4 uGradeStops[6];
    vec4 uGrade;
    vec4 uGiveSpan;
    vec4 uGiveShape;
} blk_FloorGiveSectionDispatch;

const float CARRIED_LOW=0.5;
const float CARRIED_CRESTS=0.39;
const float CARRIED_LONG=0.28;
const float CARRIED_SPACING=0.29;
const float CARRIED_DEPTH=0.3;
const float CARRIED_SETTLE=7.0;
const float CARRIED_HEIGHT=0.3;
const float CARRIED_FAR=20.0;

Knot continuationControl(int owner,int i) {
    int count=int(blk_Paths.paths[owner].meta.x),cap=int(blk_Paths.paths[owner].extra.z),start=int(blk_Paths.paths[owner].extra.y);
    return blk_Paths.paths[owner].knots[(start+clamp(i,0,count-1))%cap];
}
// Components: transverse centre y/z, half width, axial twist.
vec4 continuationValues(Knot k) { return vec4(k.p.yz,k.p.w,k.q.y); }
vec4 continuationWeights(float u) {
    float u2=u*u,u3=u2*u,v=1.0-u;
    return vec4(v*v*v,3.0*u3-6.0*u2+4.0,-3.0*u3+3.0*u2+3.0*u+1.0,u3)/6.0;
}
vec4 clothField(int owner,float x) {
    int last=int(blk_Paths.paths[owner].meta.x)-1,lo=0,hi=last;
    while(hi-lo>1) { int mid=(lo+hi)/2;if(continuationControl(owner,mid).p.x<=x)lo=mid;else hi=mid; }
    Knot a=continuationControl(owner,lo-1),b=continuationControl(owner,lo),
         c=continuationControl(owner,hi),d=continuationControl(owner,hi+1);
    vec4 av=continuationValues(a),bv=continuationValues(b),cv=continuationValues(c),dv=continuationValues(d);
    if(lo==0) { a.p.xyz=2.0*b.p.xyz-c.p.xyz;av.xy=a.p.yz; }
    if(hi==last) { d.p.xyz=2.0*c.p.xyz-b.p.xyz;dv.xy=d.p.yz; }
    vec4 xs=vec4(a.p.x,b.p.x,c.p.x,d.p.x);
    float u=clamp((x-b.p.x)/(c.p.x-b.p.x),0.0,1.0);
    for(int i=0;i<5;i++) {
        vec4 w=continuationWeights(u);
        vec4 dw=vec4(-3.0*(1.0-u)*(1.0-u),9.0*u*u-12.0*u,-9.0*u*u+6.0*u+3.0,3.0*u*u)/6.0;
        u=clamp(u-(dot(w,xs)-x)/max(dot(dw,xs),1e-8),0.0,1.0);
    }
    vec4 w=continuationWeights(u);
    return av*w.x+bv*w.y+cv*w.z+dv*w.w;
}
const int ANCHOR_INSET=2;
bool continuationAnchored(int owner) { return int(blk_Paths.paths[owner].meta.x)>=2*ANCHOR_INSET+2; }
// The anchor segment's first chronological knot: its controls never include an admitted or evicted knot.
int continuationAnchorKnot(int owner,bool before) {
    return before?ANCHOR_INSET:int(blk_Paths.paths[owner].meta.x)-2-ANCHOR_INSET;
}
float continuationAnchor(int owner,bool before) {
    int last=int(blk_Paths.paths[owner].meta.x)-1;
    if(!continuationAnchored(owner)) return continuationControl(owner,before?0:last).p.x;
    int i=continuationAnchorKnot(owner,before);
    return mix(continuationControl(owner,i).p.x,continuationControl(owner,i+1).p.x,clamp(blk_Paths.paths[owner].extra.w,0.0,1.0));
}
// Exact cloth value and its first/second axial derivatives at x (same spline and guards as clothField).
void clothJet(int owner,float x,out vec4 value,out vec4 first,out vec4 second) {
    int last=int(blk_Paths.paths[owner].meta.x)-1,lo=0,hi=last;
    while(hi-lo>1) { int mid=(lo+hi)/2;if(continuationControl(owner,mid).p.x<=x)lo=mid;else hi=mid; }
    Knot a=continuationControl(owner,lo-1),b=continuationControl(owner,lo),
         c=continuationControl(owner,hi),d=continuationControl(owner,hi+1);
    vec4 av=continuationValues(a),bv=continuationValues(b),cv=continuationValues(c),dv=continuationValues(d);
    if(lo==0) { a.p.xyz=2.0*b.p.xyz-c.p.xyz;av.xy=a.p.yz; }
    if(hi==last) { d.p.xyz=2.0*c.p.xyz-b.p.xyz;dv.xy=d.p.yz; }
    vec4 xs=vec4(a.p.x,b.p.x,c.p.x,d.p.x);
    float u=clamp((x-b.p.x)/(c.p.x-b.p.x),0.0,1.0);
    for(int i=0;i<5;i++) {
        vec4 w=continuationWeights(u);
        vec4 dw=vec4(-3.0*(1.0-u)*(1.0-u),9.0*u*u-12.0*u,-9.0*u*u+6.0*u+3.0,3.0*u*u)/6.0;
        u=clamp(u-(dot(w,xs)-x)/max(dot(dw,xs),1e-8),0.0,1.0);
    }
    vec4 w=continuationWeights(u);
    vec4 dw=vec4(-3.0*(1.0-u)*(1.0-u),9.0*u*u-12.0*u,-9.0*u*u+6.0*u+3.0,3.0*u*u)/6.0;
    vec4 ddw=vec4(6.0*(1.0-u),18.0*u-12.0,-18.0*u+6.0,6.0*u)/6.0;
    float dx=dot(dw,xs),ddx=dot(ddw,xs);
    vec4 du=av*dw.x+bv*dw.y+cv*dw.z+dv*dw.w,ddu=av*ddw.x+bv*ddw.y+cv*ddw.z+dv*ddw.w;
    value=av*w.x+bv*w.y+cv*w.z+dv*w.w;
    first=du/dx;second=(ddu*dx-du*ddx)/(dx*dx*dx);
}
// How far the centre has moved `delta` past the join: the wave of the ribbon's number with the join's slope and bend,
// about its own middle, its crests uneven and its swing in depth settling (core.ribbon_continuation._carried_on).
float continuationSettled(float phase,float share,float within) {
    float s=min(abs(phase)/within,100.0);s*=s;
    return share+(1.0-share)/(1.0+s*s);
}
vec2 continuationCentre(int owner,float delta,vec2 first,vec2 second) {
    float wave=blk_Paths.paths[owner].colourB.a,phase=wave*delta;
    float turn=phase+0.5*CARRIED_LONG*(sin(CARRIED_SPACING*phase)/CARRIED_SPACING-phase);
    float low=0.5-0.5*cos(CARRIED_CRESTS*phase);
    vec2 share=vec2((1.0-CARRIED_LOW*low*low)*continuationSettled(phase,CARRIED_HEIGHT,CARRIED_FAR),
                    continuationSettled(phase,CARRIED_DEPTH,CARRIED_SETTLE));
    vec2 slope=first/wave,bend=second/(wave*wave);
    return bend+share*(slope*sin(turn)-bend*cos(turn));
}
vec4 continuationField(int owner,float x) {
    int last=int(blk_Paths.paths[owner].meta.x)-1;
    if(continuationAnchored(owner)) {
        float tail=continuationAnchor(owner,true),head=continuationAnchor(owner,false);
        bool before=x<=0.5*(tail+head);
        float origin=before?tail:head,delta=x-origin,sign_=before?-1.0:1.0;
        vec4 f,first,second;
        clothJet(owner,origin,f,first,second);
        int i=continuationAnchorKnot(owner,before);
        float reach=max(abs(continuationControl(owner,i+1).p.x-continuationControl(owner,i).p.x),1e-5);
        vec4 result=f;
        result.xy+=continuationCentre(owner,delta,first.xy,second.xy);
        float s=abs(delta),scaled=min(s/reach,80.0),decay=exp(-scaled);
        vec2 g1=first.zw*sign_,g2=second.zw;
        g2.x=g2.x/f.z-pow(g1.x/f.z,2.0);g1.x/=f.z;
        vec2 correction=(g1*reach*scaled+(0.5*g2*reach*reach+g1*reach)*scaled*scaled)*decay;
        result.z=f.z*exp(correction.x);result.w=f.w+correction.y;
        return result;
    }
    bool before=x<=0.5*(continuationControl(owner,0).p.x+continuationControl(owner,last).p.x);
    Knot b=continuationControl(owner,before?0:last-1),c=continuationControl(owner,before?1:last);
    Knot a=continuationControl(owner,before?0:last-2),d=continuationControl(owner,before?2:last);
    vec4 av=continuationValues(a),bv=continuationValues(b),cv=continuationValues(c),dv=continuationValues(d);
    // Geometric guard positions extrapolate; scalar width/twist guards repeat, exactly as station().
    if(before) { a.p.xyz=2.0*b.p.xyz-c.p.xyz;av.xy=a.p.yz; }
    else { d.p.xyz=2.0*c.p.xyz-b.p.xyz;dv.xy=d.p.yz; }
    vec4 f=before?(av+4.0*bv+cv)/6.0:(bv+4.0*cv+dv)/6.0;
    vec4 du=before?(cv-av)*0.5:(dv-bv)*0.5;
    vec4 ddu=before?av-2.0*bv+cv:bv-2.0*cv+dv;
    float dx=before?(c.p.x-a.p.x)*0.5:(d.p.x-b.p.x)*0.5;
    float ddx=before?a.p.x-2.0*b.p.x+c.p.x:b.p.x-2.0*c.p.x+d.p.x;
    vec4 first=du/dx,second=(ddu*dx-du*ddx)/(dx*dx*dx);
    float origin=before?b.p.x:c.p.x,delta=x-origin,sign_=before?-1.0:1.0;
    vec4 result=f;
    result.xy+=continuationCentre(owner,delta,first.xy,second.xy);
    // Positive widths: continue log(width). Twist and width settle smoothly over one control spacing.
    float reach=max(abs(c.p.x-b.p.x),1e-5),s=abs(delta),scaled=min(s/reach,80.0),decay=exp(-scaled);
    vec2 g1=first.zw*sign_,g2=second.zw;
    g2.x=g2.x/f.z-pow(g1.x/f.z,2.0);g1.x/=f.z;
    vec2 correction=(g1*reach*scaled+(0.5*g2*reach*reach+g1*reach)*scaled*scaled)*decay;
    result.z=f.z*exp(correction.x);result.w=f.w+correction.y;
    return result;
}

// World colour grade (a preset look): up to GRADE_STOPS colour nodes at ascending positions across a world-x range,
// and the share they take of the ribbon's own colour. Share 0 leaves every ribbon its own colours. Between two nodes
// the colour eases (smoothstep), so a node is a soft waypoint, never a visible seam.
const int GRADE_STOPS=6;
vec3 graded(vec3 colour, float worldX) {
    if(blk_FloorGiveSectionDispatch.uGrade.z<=0.0) return colour;
    float t=clamp((worldX-blk_FloorGiveSectionDispatch.uGrade.x)/max(blk_FloorGiveSectionDispatch.uGrade.y-blk_FloorGiveSectionDispatch.uGrade.x,1e-3),0.0,1.0);
    int count=clamp(int(blk_FloorGiveSectionDispatch.uGrade.w),1,GRADE_STOPS);
    vec3 grade=blk_FloorGiveSectionDispatch.uGradeStops[0].rgb;
    for(int i=1;i<count;++i)
        grade=mix(grade,blk_FloorGiveSectionDispatch.uGradeStops[i].rgb,smoothstep(blk_FloorGiveSectionDispatch.uGradeStops[i-1].w,blk_FloorGiveSectionDispatch.uGradeStops[i].w,t));
    return mix(colour,grade,clamp(blk_FloorGiveSectionDispatch.uGrade.z,0.0,1.0));
}

void packetField(float x,int owner,out vec4 shape,out vec4 light) {
    float local=(blk_FloorGiveSectionDispatch.uFieldSide<0.0?-x:x)-blk_FloorGiveSectionDispatch.uFieldOrigin.x;
        shape=vec4(0);light=vec4(0);
        if(owner<int(blk_FloorGiveSectionDispatch.uFieldOrigin.w) && blk_Paths.paths[owner].colourA.a>0.0) {
            int last=int(blk_Paths.paths[owner].meta.x)-1;
            if(last>0) {
                float tail=continuationAnchor(owner,true),head=continuationAnchor(owner,false);
                shape=local<tail || local>head?continuationField(owner,local):clothField(owner,local);
                shape.xy+=blk_FloorGiveSectionDispatch.uFieldOrigin.yz;
                shape.w+=blk_Paths.paths[owner].extra.x;
                int lo=0,hi=last;
                while(hi-lo>1) {int mid=(lo+hi)/2;if(continuationControl(owner,mid).p.x<=local)lo=mid;else hi=mid;}
                Knot a=continuationControl(owner,lo),b=continuationControl(owner,hi);
                float t=clamp((local-a.p.x)/max(b.p.x-a.p.x,1e-6),0.0,1.0);
                vec3 header=0.5*(blk_Paths.paths[owner].colourA.rgb+blk_Paths.paths[owner].colourB.rgb);
                vec3 ca=mix(header,a.tint.rgb,clamp(a.tint.a,0.0,1.0));
                vec3 cb=mix(header,b.tint.rgb,clamp(b.tint.a,0.0,1.0));
                vec3 colour=mix(ca,cb,t);
                light=vec4(graded(colour,x)*mix(a.side.w,b.side.w,t),1.0);
            }
        }
}

layout(local_size_x=64) in;
layout(rgba32f,binding=1) writeonly uniform image2D uSections;  // binding 0 is the packet
const int ACROSS=9;
void main() {
    int column=int(gl_GlobalInvocationID.x),owner=int(gl_GlobalInvocationID.y),samples=int(blk_FloorGiveSectionDispatch.uGiveSpan.z);
    if(column>=samples)return;
    float x=mix(blk_FloorGiveSectionDispatch.uGiveSpan.x,blk_FloorGiveSectionDispatch.uGiveSpan.y,float(column)/float(samples-1));
    // Deepest reach, reach-weighted mass and z moments: the blur sums these.
    vec4 section=vec4(0);
    float visible=owner<int(blk_FloorGiveSectionDispatch.uFieldOrigin.w)?clamp(blk_Paths.paths[owner].colourA.a,0.0,1.0):0.0;
    if(visible>0.0) {
        vec4 shape,light;packetField(x,owner,shape,light);
        if(light.a>0.0) {
            vec2 side=vec2(cos(shape.w),sin(shape.w)),bow=vec2(-side.y,side.x);
            for(int i=0;i<ACROSS;i++) {
                float across=-1.0+2.0*float(i)/float(ACROSS-1);
                vec2 point=shape.xy+shape.z*(across*side+(1.0-across*across)*blk_FloorGiveSectionDispatch.uGiveShape.z*bow);
                float below=(blk_FloorGiveSectionDispatch.uGiveShape.x-point.x)/blk_FloorGiveSectionDispatch.uGiveShape.y;
                float reach=blk_FloorGiveSectionDispatch.uGiveShape.y*(max(below,0.0)+log(1.0+exp(-abs(below))));
                section.x=max(section.x,reach);
                float w=reach*reach;
                section.yzw+=vec3(w,w*point.y,w*point.y*point.y);
            }
            float edge=smoothstep(blk_FloorGiveSectionDispatch.uGiveSpan.x,blk_FloorGiveSectionDispatch.uGiveSpan.x+blk_FloorGiveSectionDispatch.uGiveSpan.w,x)*(1.0-smoothstep(blk_FloorGiveSectionDispatch.uGiveSpan.y-blk_FloorGiveSectionDispatch.uGiveSpan.w,blk_FloorGiveSectionDispatch.uGiveSpan.y,x));
            section.x*=visible*edge;
        }
    }
    imageStore(uSections,ivec2(column,owner),section);
}
