// Blend 3 linear micro-height projections in the undeformed centimeter frame.
// Differentiate in screen space, then solve for the two rest-space slopes in
// UV0's tangent frame. The projected grain travels with the deformed skin.
float3 w = RestN*RestN;
w *= w;
w /= max(w.x+w.y+w.z,1.e-5);
// Sample the pore pattern at the same refracted point as the diffuse map.
// The surface metric below remains the one of the undeformed skin.
float3 p = Bed.xyz/10.8;
float3 detail = float3(
    Texture2DSample(HeightMap,HeightMapSampler,p.yz+float2(.115,.365)).r,
    Texture2DSample(HeightMap,HeightMapSampler,p.xz+float2(.231,.093)).r,
    Texture2DSample(HeightMap,HeightMapSampler,p.xy+float2(.532,.713)).r);
float h = dot(detail-.548,w);
float3 sx = ddx(Rest);
float3 sy = ddy(Rest);
float2 u = ddx(UV);
float2 v = ddy(UV);
float det = u.x*v.y-u.y*v.x;
float3 T = sx*v.y-sy*u.y;
float3 B = sy*u.x-sx*v.x;
float2 slope = float2(ddx(h)*v.y-ddy(h)*u.y,ddy(h)*u.x-ddx(h)*v.x);
slope *= sign(det)*float2(rsqrt(max(1.e-18,dot(T,T))),rsqrt(max(1.e-18,dot(B,B))));
float3 normalTS = normalize(float3(clamp(-slope*.051*PoreScale,-.32,.32),1.));
return float4(normalTS,clamp(.515-h*1.29,.39,.63));
