// Each active texel column is one impact, measured on the posed mesh and
// stored in cm on its bind surface. Points remain on the same fabric and skin
// as the pose changes. Rows contain origin, gravity tangent and age data.
float4 best = float4(0.,0.,0.,0.);
// Vector from the local centreline in rest space and the lens radius in cm.
Splash = 0.;
Undercoat = 0.;
if (Count < .5) return best;
float3 P = Rest;
float3 N = normalize(RestN + 1.e-7);
float3 randCell = frac(floor(P*7.2)*float3(.1031,.1030,.0973));
randCell += dot(randCell,randCell.yxz+33.33);
float fleck = frac((randCell.x+randCell.y)*randCell.z);
float waves = sin(P.z*3.73+P.y*1.54)*cos(P.x*3.5-P.y*2.17);
float crust = sin(P.z*9.81-P.x*5.32)*sin(P.y*7.7+P.x*5.6);
float bubble = length(frac(float2(P.x*.72+P.y*.68,P.z)*3.45)-.5);
float suds = exp(-60.*abs(bubble-.38));
float edgeAA = clamp(length(fwidth(P))*.38,.027,.29);
[loop]
for (int i=0;i<int(Count+.5);i++)
{
    float4 source = Impacts.Load(int3(i,0,0));
    float3 delta = P-source.xyz;
    float4 tangent = Impacts.Load(int3(i,1,0));
    float maxDist = tangent.w+source.w*2.8;
    if (dot(delta,delta)>maxDist*maxDist) continue;
    float4 state = Impacts.Load(int3(i,2,0));
    // Juice (5) shares the water lens (3). In that branch the fourth
    // channel identifies the liquid at this pixel, independent of UI state.
    bool juice = state.x > 4.5;
    float kind = juice ? 3. : state.x;
    float r = source.w;
    float3 axis = tangent.xyz;
    float speed = max(.001,length(axis));
    axis /= speed;
    float flow = tangent.w*min(1.,speed);
    float along = dot(delta,axis);
    float t = saturate(along/max(.001,flow));
    float3 side = cross(axis,N);
    float meander = r*(.115*sin(1.35*along+state.z*6.28)+.083*waves)*smoothstep(0.,2.3,along);
    float3 offset = delta-axis*clamp(along,0.,flow)-side*meander;
    // Allow a trail to turn gently around a convex form.
    offset -= N*clamp(dot(offset,N)*.74,-1.22,1.22)*t;
    float thickness = kind<.5 ? .22 : kind<1.5 ? .53 : kind<2.5 ? .68 : kind<3.5 ? .166 : .375;
    float endWidth = kind<2.5 ? .46+.29*thickness : kind<3.5 ? .216+.088*state.z : .399+.089*state.z;
    float width = r*lerp(thickness,endWidth,smoothstep(.82,1.,t));
    width *= lerp(1.,.65,sin(3.14159265*t));
    float pool = length(delta)/max(.01,r);
    float dribble = length(offset)/max(.01,width);
    bool water = abs(kind-3.)<.5;
    if (water)
    {
        // Drain the point of impact into the trail rather than leaving
        // overlapping, circular lenses along the entire stroke.
        pool *= lerp(1.,1.48,smoothstep(.18,1.6,state.y)) + .11*waves + .042*crust;
    }
    float dist = min(pool,dribble);
    if (kind>3.5)
    {
        // Blend the pool and pendant drop together without a radius step.
        float bridge = saturate(1.-abs(pool-dribble)/.49);
        dist -= .121*bridge*bridge;
    }
    if (dist>1.8) continue;
    float ragged = kind<.5 ? .81 : kind<1.5 ? .39 : kind<2.5 ? .53 : kind<3.5 ? .063 : .016;
    dist += ragged*(.32*waves+.36*crust+.76*(fleck-.5));
    float alpha=(1.-smoothstep(1.-edgeAA,1.+edgeAA,dist))*state.w;
    float hill = sqrt(saturate(1.-dist*dist));
    float h=hill*lerp(.65,1.,t);
    float grain = .5+.5*waves;
    if (kind<.5) { alpha *= smoothstep(.08,.28,fleck); h*=.53*fleck; grain=fleck; }
    else if (kind<1.5) { h+=.074*crust+.058*fleck; grain=.53+.24*waves+.23*fleck; }
    else if (kind<2.5) { h+=.187*suds+.074*crust; grain=suds+.19*waves; }
    else if (kind<3.5)
    {
        // A thin spreading pool feeds a narrower, rounded rivulet. Select
        // the deepest surface at a crossing to avoid doubled bright edges.
        bool sourcePool = pool<dribble;
        h *= sourcePool ? .44 : .74;
        alpha *= sourcePool ? smoothstep(0.,.83,hill) : .87+.13*hill;
        if (juice)
        {
            // As the liquid runs off, leave a thin, irregular wet track
            // behind the meniscus. Other materials do not drain this one.
            float drain = smoothstep(.24,2.85,state.y);
            float residue = sourcePool ? .18 : lerp(.34,1.,smoothstep(.14,.95,t));
            alpha *= lerp(1.,residue,drain);
        }
        if (alpha>.001 && (best.z!=kind || h*alpha>best.y))
        {
            if (best.z!=kind) Undercoat=best;
            float radius = sourcePool ? r : width;
            Splash = float4((sourcePool ? delta : offset)/max(.01,radius),radius);
            // The shallow puddle drains into a slightly thicker leading drop.
            float density = sourcePool ? lerp(.76,.32,smoothstep(.05,1.5,state.y)) :
                lerp(.79,1.,smoothstep(.69,1.,t));
            best = float4(alpha,h*alpha,kind,juice ? density : 0.);
        }
        continue;
    }
    else
    {
        h *= .965+.035*waves;
        grain = hill;
        if (best.z>3.5 && alpha>.0)
        {
            float blend = saturate(1.-abs(h*alpha-best.y)/.24);
            best.x=max(best.x,alpha);
            best.y=max(best.y,h*alpha)+.052*blend*blend;
            best.w=max(best.w,grain);
            continue;
        }
    }
    h = max(0.,h)*alpha;
    if (alpha>.001 && (kind!=best.z || h>best.y || alpha>best.x))
    {
        if (best.z!=kind) best=float4(alpha,h,kind,grain);
        else best=float4(max(best.x,alpha),max(best.y,h),kind,grain);
    }
}
return best;
