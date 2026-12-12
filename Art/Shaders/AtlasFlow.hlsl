// Wetness follows UV1 downhill. Lighting uses UV0's Mikk tangent frame.
// Recover the orientation of both charts from the same undeformed surface.
struct FChart
{
    float3x2 axes(float3 dx, float3 dy, float2 u, float2 v)
    {
        float s = sign(u.x*v.y - u.y*v.x);
        float3 t = (dx*v.y - dy*u.y)*s;
        float3 b = (dy*u.x - dx*v.x)*s;
        t *= rsqrt(max(dot(t,t),1.e-22));
        b -= t*dot(t,b);
        b *= rsqrt(max(dot(b,b),1.e-22));
        return transpose(float2x3(t,b));
    }
};
FChart chart;
float3 dx = ddx(Rest), dy = ddy(Rest);
float3x2 atlas = chart.axes(dx,dy,ddx(UV),ddy(UV));
float3x2 flow = chart.axes(dx,dy,ddx(Tracks),ddy(Tracks));
float2x2 rotation = mul(transpose(atlas),flow);
// Keep the water lens circular in normalized cap coordinates. Preserve
// the tilted normal of an elongated descending bead when the chart turns.
float2 q = mul(rotation,Cap.xy*float2(1.,Cap.w));
q *= sqrt(dot(Cap.xy,Cap.xy) / max(dot(q,q),1.e-12));
Bead = float4(q,Cap.z,1.);
return float4(mul(rotation,Film.xy),Film.zw);
