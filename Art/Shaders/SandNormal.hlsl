float2 uv=P.xy/76.;
float h=Texture2DSample(Grains,GrainsSampler,uv).g;
float s=Texture2DSample(Grains,GrainsSampler,uv+float2(.0015,0)).g;
float t=Texture2DSample(Grains,GrainsSampler,uv+float2(0,.0015)).g;
return normalize(float3((h-float2(s,t))*.67,1.));
