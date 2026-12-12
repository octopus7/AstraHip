// Air -> spherical cap -> locally flat receiver. Work in cm in UV0's
// tangent frame, then move the albedo lookup on the undeformed mesh.
// Radiance.rgb is reflected light, .a is focused irradiance before tint.
Radiance = 0.;
FabricUV = UV;
JuicePath = 0.;
float2 u = ddx(UV), v = ddy(UV);
float3 dx = ddx(Rest), dy = ddy(Rest);
bool sprayed = abs(Coat.z - 3.) < .5;
float coverage = sprayed ? Coat.x : Film.w * (1. - Coat.x);
[branch] if (coverage < .001) return float4(Rest, 1.);

float det = u.x*v.y-u.y*v.x;
float3 a = dx*v.y-dy*u.y, b = dy*u.x-dx*v.x;
float2 inv = rsqrt(max(float2(dot(a,a),dot(b,b)), 1.e-16));
float3 T = a * (sign(det)*inv.x), B = b * (sign(det)*inv.y);
float2 q = sprayed ? float2(dot(Splash.xyz,T),dot(Splash.xyz,B)) : Bead.xy;
float radius = max(.01, sprayed ? Splash.w : Bead.z);
float2 aspect = float2(1., sprayed ? 1. : Bead.w);
float pixel = max(length(dx),length(dy)) / radius;
float r2 = saturate(dot(q,q));
// Shallow pools flatten as they spread. A narrow trail keeps its curved rim.
float rise = sprayed ? lerp(.73,.145,smoothstep(.28,1.03,radius)) : lerp(.64,.81,smoothstep(.036,.18,radius));
float sphere = .5 * (rise + 1./rise);
float z = sqrt(max(.015,sphere*sphere-r2));
float h = max(0., z - (sphere-rise));
float3 N = normalize(float3(q*aspect, z));
float3 V = normalize(mul(Parameters.TangentToWorld, Eye));
float3 L = normalize(mul(Parameters.TangentToWorld, SunDirection.rgb));
float viewCos = dot(N,V);
float NoV = saturate(viewCos);
float NoL = saturate(dot(N,L));

// Difference of the dry and refracted ray intersections with the receiver.
// Clamp at grazing angles to keep the lookup inside the local patch.
const float eta = 1./1.333;
float3 ray = refract(-V,N,eta);
// Effective two-way distance in cm through a clear, lightly pigmented cap.
// Small trails keep their colour at subpixel widths. The sky reflection
// occurs on the outer interface and is not filtered through the liquid.
if (sprayed && Coat.w > 0.)
{
    float depth = max(h * radius, .15 * Coat.y);
    JuicePath = depth * coverage * Coat.w * (1. / max(.48,-ray.z) + 1. / max(.54, L.z));
}
float2 bend = V.xy/max(.38,V.z) + ray.xy/max(.38,-ray.z);
float2 shift = clamp(bend,-.72,.72) * (h * coverage * smoothstep(0.,.35,NoV));
float2 cm = radius * shift;
FabricUV = UV + cm * (abs(det)*inv);
float3 under = Rest + T*cm.x + B*cm.y;

// Finite cap approximation to the caustic. Refract the key ray at the
// crown, project its footprint onto the bed, and curve the bright arc
// around that point. A larger pixel widens the footprint and lowers its peak.
float3 through = refract(-L,float3(0.,0.,1.),eta);
float2 focus = through.xy * (rise/max(.4,-through.z)) * aspect;
float2 p = q + shift*aspect;
float2 axis = focus * rsqrt(max(.0001,dot(focus,focus)));
float along = dot(p,axis);
float across2 = max(0.,dot(p,p)-along*along);
float incidence = smoothstep(.0,.48,L.z);
float arc = along - min(.68,length(focus)) + .77*across2;
float width2 = .006 + .115*pixel*pixel;
float spot = exp(-arc*arc/width2 - 6.6*across2);
float halo = exp(-arc*arc/(.045+width2) - 3.7*across2);
float focusGain = (3.55*spot + .56*halo) * rsqrt(1.+12.*pixel*pixel);
Radiance.a = coverage * incidence * rise * focusGain * max(0.,Focus) * smoothstep(.05,.44,rise);

// Fresnel reflection of the same sea/sky panorama used by the stage.
float3 reflected = mul(reflect(-V,N), Parameters.TangentToWorld);
float yaw = atan2(reflected.y,reflected.x);
float alt = asin(clamp(reflected.z,-.999,.999));
float azimuth = .24+(yaw-1.5707963)*.318309886;
float2 skyUV = float2(.012+.976*abs(frac(azimuth)*2.-1.),clamp(.765-alt*1.85,.01,.99));
float3 env = Texture2DSampleLevel(Sky,SkySampler,skyUV,2.5+min(3.,pixel*4.)).rgb;
env = lerp(env,float3(.16,.43,.78),smoothstep(.34,.93,alt));
env = lerp(float3(.14,.095,.065),env,smoothstep(-.32,-.04,alt));
float fresnel = .0204+.9796*pow(1.-NoV,5.);
// The flat footprint includes normals on the far side of the cap. Suppress
// those back-facing reflections instead of drawing a solid Fresnel outline.
float visible = smoothstep(-.06,.29,viewCos);
float3 sky = env * (1.64*fresnel + .033*smoothstep(.04,.34,alt)) * visible;

// Filter the solar reflection in normal space so a subpixel glint survives
// a camera move without making the diffuse skin appear to bulge.
float3 H = normalize(V+L+1.e-6);
float nh2 = dot(N-H,N-H);
float variance = .004 + .12*pixel*pixel;
float glint = (.019/variance) * exp(-nh2/variance) + .094*exp(-nh2/(variance+.036));
float pool = 1. - smoothstep(.13,.48,rise);
Radiance.rgb = coverage * (sky + SunEnergy.rgb*glint*smoothstep(0.,.24,NoL)*incidence)
             * (1. - .69*pool);
if (JuicePath > 0.)
{
    // A reflection along the curved liquid-air boundary, including the side
    // facing away from direct sun. Keep highlights neutral over the tint.
    float strip = exp(-112.*(reflected.z-.14)*(reflected.z-.14));
    Radiance.rgb += coverage * visible * smoothstep(.035,.45,r2) *
        (sky*.21 + (.065+.88*fresnel)*strip*float3(.86,.94,1.));
}
float rim = smoothstep(.62,1.,r2);
float loss = .085 + .46*rim + .17*NoL + .28*fresnel;
return float4(under, 1. - coverage*lerp(min(.75,loss),.135,pool));
