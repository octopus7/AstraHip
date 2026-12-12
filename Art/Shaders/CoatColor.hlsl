// When a clear film lands, keep the opaque deposit underneath it visible.
bool clearFilm = abs(Coat.z-3.)<.5;
float4 base = clearFilm ? Undercoat : Coat;
float k = base.z;
float grain = base.w;
float3 dye;
if (k<.5) dye = lerp(float3(.24,.118,.046),float3(.78,.577,.312),grain);
else if (k<1.5) dye = lerp(float3(.041,.012,.004),float3(.163,.067,.023),grain);
else if (k<2.5) dye = float3(.715,.825,.86)*(.91+.26*grain);
else dye = lerp(float3(.563,.354,.147),float3(.964,.796,.527),.29+.71*grain);
float3 substrate = lerp(Color*Bed.w,dye*(clearFilm ? Bed.w : 1.),base.x);
if (clearFilm)
{
    // Transmit the refracted cloth/skin detail. A modest amount of light
    // scattered in the juice keeps the thin yellow edge legible on teal.
    float3 transmission = exp(-float3(.13,.63,8.5)*PathCm);
    float3 scatter = float3(.30,.202,.002)*(1.-exp(-3.15*PathCm));
    return substrate*transmission + scatter;
}
return substrate;
