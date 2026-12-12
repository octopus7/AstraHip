float k = Coat.z;
float grain = Coat.w;
float3 dye;
if (k<.5) dye = lerp(float3(.24,.118,.046),float3(.78,.577,.312),grain);
else if (k<1.5) dye = lerp(float3(.041,.012,.004),float3(.163,.067,.023),grain);
else if (k<2.5) dye = float3(.715,.825,.86)*(.91+.26*grain);
else if (k<3.5) return Color*Bed.w;
else dye = lerp(float3(.563,.354,.147),float3(.964,.796,.527),.29+.71*grain);
return lerp(Color*Bed.w,dye,Coat.x);
