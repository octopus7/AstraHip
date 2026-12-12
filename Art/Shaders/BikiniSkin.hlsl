// Retain the high-poly bake's pigmentation and features. Color variation
// comes from a cross-polarized swatch in the undeformed centimeter frame.
float3 w = RestN*RestN;
w *= w;
w /= max(dot(w,1.),1.e-6);
float3 p = Bed.xyz/18.;
float3 pattern =
    w.x*Texture2DSample(Dermis,DermisSampler,p.yz+float2(.13,.36)).rgb +
    w.y*Texture2DSample(Dermis,DermisSampler,p.xz+float2(.51,.73)).rgb +
    w.z*Texture2DSample(Dermis,DermisSampler,p.xy+float2(.22,.05)).rgb;
float3 mean = float3(.619,.255,.133);
float3 variation = clamp((pattern-mean)/mean,-.34,.34);
float skin = smoothstep(.01,.11,Base.r-Base.b)*smoothstep(.06,.28,Base.r);
float head = smoothstep(138.,149.,Rest.z);
float3 albedo = Base * (1. + variation * skin * Blend * lerp(.82,.33,head));
float3 transmittance = lerp(1.,float3(.85,.82,.795),saturate(Film.z*WetDarkening));
return saturate(albedo*transmittance);
