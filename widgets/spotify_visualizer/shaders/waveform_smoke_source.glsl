
struct Knot {vec4 p;vec4 q;vec4 tangent;vec4 side;vec4 tint;};
struct Path {vec4 meta;vec4 extra;vec4 colourA;vec4 colourB;Knot knots[256];};
layout(std430,binding=0) readonly buffer Paths {Path paths[];} blk_Paths;
layout(std140, binding = 16) uniform RibbonSmokeSource {
    vec4 uFieldOrigin;
    float uFieldSide;
    vec4 uGradeStops[6];
    vec4 uGrade;
    uvec4 u_srpss_compute;
    vec4 uSmokeWhirls[4];
    vec4 uSmokeAmounts[1];
    vec4 uSmokeWicks[4];
    vec4 uSmokeCloth;
} blk_RibbonSmokeSource;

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
    if(blk_RibbonSmokeSource.uGrade.z<=0.0) return colour;
    float t=clamp((worldX-blk_RibbonSmokeSource.uGrade.x)/max(blk_RibbonSmokeSource.uGrade.y-blk_RibbonSmokeSource.uGrade.x,1e-3),0.0,1.0);
    int count=clamp(int(blk_RibbonSmokeSource.uGrade.w),1,GRADE_STOPS);
    vec3 grade=blk_RibbonSmokeSource.uGradeStops[0].rgb;
    for(int i=1;i<count;++i)
        grade=mix(grade,blk_RibbonSmokeSource.uGradeStops[i].rgb,smoothstep(blk_RibbonSmokeSource.uGradeStops[i-1].w,blk_RibbonSmokeSource.uGradeStops[i].w,t));
    return mix(colour,grade,clamp(blk_RibbonSmokeSource.uGrade.z,0.0,1.0));
}

void packetField(float x,int owner,out vec4 shape,out vec4 light) {
    float local=(blk_RibbonSmokeSource.uFieldSide<0.0?-x:x)-blk_RibbonSmokeSource.uFieldOrigin.x;
        shape=vec4(0);light=vec4(0);
        if(owner<int(blk_RibbonSmokeSource.uFieldOrigin.w) && blk_Paths.paths[owner].colourA.a>0.0) {
            int last=int(blk_Paths.paths[owner].meta.x)-1;
            if(last>0) {
                float tail=continuationAnchor(owner,true),head=continuationAnchor(owner,false);
                shape=local<tail || local>head?continuationField(owner,local):clothField(owner,local);
                shape.xy+=blk_RibbonSmokeSource.uFieldOrigin.yz;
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

const int SMOKE_ROWS = 384, SMOKE_COLUMNS = 64, SMOKE_WICKS = 4, SMOKE_EVERY = 2, SMOKE_WHIRLS = 4;
const int SMOKE_ROUND = 1048576, SMOKE_MOST_DUE = 120;
const float SMOKE_STEP = 0.016666666666666666, SMOKE_WHIRL_LIFE = 7.5, SMOKE_WHIRL_RISE = 0.7;
const float SMOKE_EDDY_SHARE = 0.8, SMOKE_SETTLE = 0.4;
const float SMOKE_LIGHT_UP = 0.3, SMOKE_DIE_DOWN = 0.35;
// A point: its place and how much smoke; how it moves and the step it was born; its colour. It takes
// nothing of its wick's own speed: that jumps with the music, and lines let go at different speeds pile up in bars.
struct SmokePoint { vec4 place; vec4 drift; vec4 colour; };
struct SmokeWick { vec4 now; vec4 before; vec4 colour; vec4 ride; };   // ride: what the mode keeps of it, its serial
int smokeAt(int wick, int row, int column) { return (wick * SMOKE_ROWS + row) * SMOKE_COLUMNS + column; }
layout(std430, binding = 2)  buffer SmokeSources { vec4 let_go[SMOKE_WHIRLS]; SmokeWick wicks[]; } blk_SmokeSources;

bool smokeWick(int wick, float u, inout vec4 ride, out vec3 place, out vec3 light) {
    vec4 wick_ = blk_RibbonSmokeSource.uSmokeWicks[wick], shape, lit;
    place = light = vec3(0.0);
    int owner = int(wick_.z);
    if (owner >= int(blk_RibbonSmokeSource.uFieldOrigin.w)) return false;
    if (ride.w != wick_.w) {     // a new ride: from the highest place near its spot
        float best = -1e9;
        for (int i = -16; i <= 16; ++i) {
            float off = blk_RibbonSmokeSource.uSmokeCloth.w * float(i) / 16.0;
            packetField(wick_.x + off, owner, shape, lit);
            float worth = lit.a > 0.0 ? shape.x - 0.04 * off * off : -1e8;
            if (worth > best) { best = worth; ride = vec4(off, 0.0, 0.0, wick_.w); }
        }
    }
    float x = place.x = wick_.x + ride.x + wick_.y * (u - 0.5);
    packetField(x, owner, shape, lit);
    if (lit.a <= 0.0 || shape.z <= 0.0) return false;
    vec2 side = vec2(cos(shape.w), sin(shape.w)), bow = vec2(-side.y, side.x);
    float across = (2.0 * u - 1.0) * 0.96;
    vec2 at = shape.xy + shape.z * (across * side + (1.0 - across * across) * blk_RibbonSmokeSource.uSmokeCloth.z * bow);
    float over = (at.x - blk_RibbonSmokeSource.uSmokeCloth.x) / blk_RibbonSmokeSource.uSmokeCloth.y;
    at.x = blk_RibbonSmokeSource.uSmokeCloth.x + blk_RibbonSmokeSource.uSmokeCloth.y * (max(over, 0.0) + log(1.0 + exp(-abs(over))));
    place = vec3(x, at.x, at.y);
    light = lit.rgb;
    return true;
}

layout(local_size_x = 64) in;
void main() {
    int column = int(gl_GlobalInvocationID.x), wick = int(gl_GlobalInvocationID.y), at = wick * SMOKE_COLUMNS + column;
    int now = int(blk_RibbonSmokeSource.u_srpss_compute.x), due = now - int(blk_RibbonSmokeSource.u_srpss_compute.y);
    bool afresh = blk_RibbonSmokeSource.u_srpss_compute.z != 0u || due < 0 || due > SMOKE_MOST_DUE;
    float u = (float(column) + 0.5) / float(SMOKE_COLUMNS);
    vec3 place, light;
    float amount = blk_RibbonSmokeSource.uSmokeAmounts[wick / 4][wick % 4];
    vec4 ride = afresh ? vec4(0.0) : blk_SmokeSources.wicks[at].ride, was = blk_SmokeSources.wicks[at].now;
    float rode = ride.w;
    // Where there is nothing under it now, it dies down at the height and in the colour it had.
    if (!smokeWick(wick, u, ride, place, light)) { place.yz = was.yz; light = blk_SmokeSources.wicks[at].colour.rgb; amount = 0.0; }
    // A wick on a new ride was nowhere before: no smoke between the two.
    bool jumped = afresh || ride.w != rode;
    // Nor was one the picture moved from under (a resize, a turned direction): it lets no line go until one is due that
    // is wholly of its new place, so no sheet is drawn from the old one to it.
    jumped = jumped || abs(place.x - was.x) > 0.5 + 12.0 * float(due) * SMOKE_STEP;
    ride.z = jumped ? float(SMOKE_EVERY) + 1.0 : max(ride.z - float(due), 0.0);
    float had = jumped || ride.z > 0.0 ? 0.0 : was.w;
    if (ride.z <= 0.0) amount = mix(had, amount, 1.0 - exp(-float(max(due, 0)) * SMOKE_STEP / (amount > had ? SMOKE_LIGHT_UP : SMOKE_DIE_DOWN)));
    if (ride.z > 0.0 || amount < 1e-3) amount = 0.0;
    if (!jumped) place.yz = mix(was.yz, place.yz, 1.0 - exp(-float(due) * SMOKE_STEP / SMOKE_SETTLE));
    blk_SmokeSources.wicks[at].ride = ride;
    blk_SmokeSources.wicks[at].before = jumped ? vec4(place, 0.0) : was;
    blk_SmokeSources.wicks[at].now = vec4(place, amount);
    blk_SmokeSources.wicks[at].colour = vec4(light, 0.0);
    // Each whirl once, by the wick's middle point: in the smoke itself, a little to the side it will wind it toward, so
    // what runs through its heart is wound up and what passes it is drawn round.
    if (column != SMOKE_COLUMNS / 2) return;
    for (int i = 0; i < SMOKE_WHIRLS; ++i) {
        vec4 whirl = blk_RibbonSmokeSource.uSmokeWhirls[i];
        int age = (now - int(whirl.x) + SMOKE_ROUND) % SMOKE_ROUND;
        if (whirl.w > 0.0 && int(whirl.y) == wick && (age < max(due, 1) || afresh))
            blk_SmokeSources.let_go[i] = vec4(place + whirl.w * vec3(0.25, whirl.z < 0.0 ? -0.3 : 0.4, 0.0), amount);
    }
}
