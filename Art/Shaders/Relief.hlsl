// Combine slopes in the same tangent frame. A thin film partially fills the
// pores, while the top surface of a raised bead is almost entirely smooth.
float relief = (1. - .46 * Film.z) * (1. - .93 * Film.w);
float2 skin = DryNormal.xy / max(DryNormal.z, .001);
return normalize(float3(skin * relief + Film.xy, 1.));
