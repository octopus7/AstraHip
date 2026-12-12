// The skin receives diffuse light underneath the lens. Only the thin wetting
// film softens its pores. The cap normal belongs to the water interface.
float relief = 1. - .38 * Film.z;
float2 skin = DryNormal.xy / max(DryNormal.z, .001);
return normalize(float3(skin * relief + Film.xy, 1.));
