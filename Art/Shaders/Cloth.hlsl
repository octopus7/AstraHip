float3 sampleRGB=Texture2DSample(Weave,WeaveSampler,UV*4.).rgb;
float3 dye=DYE_COLOR;
return dye*clamp(.65+sampleRGB.g*4.55,.68,1.62);
