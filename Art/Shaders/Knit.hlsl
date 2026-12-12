float2 p=UV*4.;
float h=Texture2DSample(Weave,WeaveSampler,p).g;
float x=Texture2DSample(Weave,WeaveSampler,p+float2(.0017,0)).g;
float y=Texture2DSample(Weave,WeaveSampler,p+float2(0,.0017)).g;
return normalize(float3((h-float2(x,y))*1.55,1.));
