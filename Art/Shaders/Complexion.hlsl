// Cross-polarized diffuse color. Keep light, sheen and droplets out of albedo.
float3 weights = RestN*RestN;
weights *= weights;
weights /= max(1.e-6,weights.x+weights.y+weights.z);
float3 p = Rest/23.;
float3 a = Texture2DSample(AlbedoMap,AlbedoMapSampler,p.yz+float2(.14,.33)).rgb;
float3 b = Texture2DSample(AlbedoMap,AlbedoMapSampler,p.xz+float2(.58,.83)).rgb;
float3 c = Texture2DSample(AlbedoMap,AlbedoMapSampler,p.xy+float2(.62,.04)).rgb;
float3 fine = a*weights.x+b*weights.y+c*weights.z;
float2 broadUV = float2(Rest.x*.71+Rest.y*.704, Rest.z-.22*Rest.y)/53.4;
float3 broad = Texture2DSample(AlbedoMap,AlbedoMapSampler,broadUV).rgb;
float3 mean = float3(.655,.278,.132);
float3 albedo = max(.009,(mean+1.28*(fine-mean)+.59*(broad-mean))*float3(.581,.665,.826));
float2 cheek = (float2(abs(Rest.y),Rest.z)-float2(4.25,155.26))/float2(2.13,1.54);
float warmth = exp(-dot(cheek,cheek))*smoothstep(2.,6.,Rest.x)
             + .64*exp(-pow(abs((Rest.z-50.9)/3.46),2.))*smoothstep(-3.,2.,Rest.x)
             + .51*exp(-pow(abs((Rest.z-111.7)/2.97),2.))*smoothstep(13.,17.,abs(Rest.y));
albedo *= 1.+warmth*float3(.041,-.106,-.082);
// Separate water absorption from specular response. All factors are linear.
float3 transmission = lerp(float3(1,1,1), float3(.70,.65,.62),saturate(Film.z*WetDarkening));
return saturate(albedo*transmission*(1.-.075*Film.w));
