// Water's normal is used only for lensing and reflected light.
float k = Coat.z;
bool water = abs(k-3.)<.5;
float h = water ? 0. : Coat.y;
float2 u=ddx(UV), v=ddy(UV);
float3 dx=ddx(Rest), dy=ddy(Rest);
float3 a=dx*v.y-dy*u.y,b=dy*u.x-dx*v.x;
float2 d=float2(ddx(h)*v.y-ddy(h)*u.y,ddy(h)*u.x-ddx(h)*v.x);
d *= sign(u.x*v.y-u.y*v.x)*rsqrt(max(float2(dot(a,a),dot(b,b)),1.e-13));
float amplitude=k<.5 ? .072 : k<1.5 ? .16 : k<2.5 ? .188 : .36;
float2 slope = clamp(-d*amplitude,-.96,.96);
float3 covered=normalize(float3(slope,1.));
return water ? BaseN : normalize(lerp(BaseN,covered,Coat.x));
