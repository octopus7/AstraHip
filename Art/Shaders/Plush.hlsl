// UV0 runs down the pile, following the bent ear. Keep the oblique
// fibers distinct with a second, lower-frequency sample.
float2 p=UV*2.;
float g=Texture2DSample(Pile,PileSampler,p).g;
float2 du=float2(.00245,0);
float2 dv=du.yx;
float2 change=float2(
    Texture2DSample(Pile,PileSampler,p-du).g-Texture2DSample(Pile,PileSampler,p+du).g,
    Texture2DSample(Pile,PileSampler,p-dv).g-Texture2DSample(Pile,PileSampler,p+dv).g);
float sample2=Texture2DSample(Pile,PileSampler,UV+float2(.282,.372)).g;
float sheen=clamp(.86+1.55*(g-.567)+.58*(sample2-.567),.52,1.21);
return float4(normalize(float3(clamp(change*float2(1.39,1.13),-.59,.59),1.)),sheen);
