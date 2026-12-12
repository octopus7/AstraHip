// Cylindrical azimuth and elevation, with the horizon locked to world level.
float3 v=normalize(-Eye);
float yaw=atan2(v.y,v.x);
float altitude=asin(clamp(v.z,-.9999,.9999));
float u=.24+(yaw-1.5707963)*.318309886;
float2 uv=float2(.012+.976*abs(frac(u)*2.-1.),.765-altitude*1.85);
float sea=smoothstep(.77,.83,uv.y);
uv.y+=sea*(.0018*sin(145.*uv.x+Seconds*.75)+.0014*sin(168.*uv.y-Seconds*1.05));
// Extend the water with overlapping bands. Both samples keep the original
// vertical scale and agree at the wrap so the near waves never stretch.
float band=max(0.,floor((uv.y-.93)/.09));
uv.x+=.009*smoothstep(.90,1.1,uv.y)*sin(17.*uv.y+3.*uv.x+Seconds*.18);
uv.y=max(.008,uv.y-.09*band);
float blend=smoothstep(.93,.99,uv.y);
float drift=.18*uv.x*(1.-uv.x);
float2 nextWave=float2(uv.x+drift*sin((band+1.)*3.7),uv.y-.09);
uv.x+=drift*sin(band*3.7);
uv.y=min(uv.y,.99);
float3 colour=Texture2DSampleLevel(Picture,PictureSampler,uv,1.15+sea*.45).rgb;
if(blend>0.)
    colour=lerp(colour,Texture2DSampleLevel(Picture,PictureSampler,nextWave,1.6).rgb,blend);
float3 top=lerp(colour,float3(.052,.24,.54),smoothstep(.32,.75,altitude));
float3 haze=lerp(float3(.26,.46,.60),float3(.44,.62,.78),saturate(altitude*5.));
float horizon=exp(-abs(altitude)*12.);
return lerp(top,haze,.055+.16*horizon+.06*sea)*1.16;
