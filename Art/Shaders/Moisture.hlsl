// The flow chart follows the rest surface. Leg seams differ by 2 U, the waist by 4.
// After FBX import V = 1 - height_cm / 32, so increasing V runs downward.
// Output: thin film slopes XY, damp skin Z, raised water W.
// Bead carries signed cap coordinates, radius in cm and inverse elongation.
struct FWater
{
    float wrap(float x, float period)
    {
        // x is an integer cell index. Bias away from roundoff at a whole turn.
        return x - period * floor((x + .5) / period);
    }

    uint hash(int2 cell)
    {
        uint h = asuint(cell.x) * 0x9e3779b1u + asuint(cell.y) * 0x85ebca77u + 0xc2b2ae3du;
        h = (h ^ (h >> 16)) * 0x7feb352du;
        h = (h ^ (h >> 15)) * 0x846ca68bu;
        return h ^ (h >> 16);
    }

    float4 random4(int2 cell)
    {
        uint h = hash(cell);
        return float4(uint4(h, h >> 8, h >> 16, h >> 24) & 255u) / 255.;
    }

    // Smooth periodic noise and its two partial derivatives.
    float3 noise(float2 p, float period)
    {
        int x = int(wrap(floor(p.x), period));
        int nextX = x + 1 >= period ? 0 : x + 1;
        int y = int(floor(p.y));
        float4 v = float4(hash(int2(x,y)), hash(int2(nextX,y)),
                          hash(int2(x,y+1)), hash(int2(nextX,y+1))) * (1. / 4294967296.);
        float2 f = frac(p);
        float2 s = f * f * (3. - 2. * f);
        float2 rows = lerp(v.xz, v.yw, s.x);
        float2 grad = float2(lerp(v.y-v.x, v.w-v.z, s.y), rows.y-rows.x);
        return float3(lerp(rows.x, rows.y, s.y), grad * 6. * f * (1. - f));
    }

    // Filter the contact line and fade subpixel normals before they can sparkle.
    float cap(float2 q, float pixelRadius)
    {
        float edge = min(.74, .16 + .72 * pixelRadius);
        float d2 = dot(q,q);
        float mask = 1. - smoothstep(1. - edge, 1. + edge, d2);
        mask *= 1. - smoothstep(.95, 2.45, pixelRadius);
        return mask;
    }

    float pinned(float2 uv, float2 count, float size, float wet, float pixel, out float4 lens)
    {
        float2 grid = uv * count;
        float4 seed = random4(int2(wrap(floor(grid.x), 2. * count.x), floor(grid.y)));
        float present = smoothstep(.05, .27, wet - 1.16 * seed.w);
        float radius = size * (.39 + .61 * seed.z * seed.z);
        float elongation = 1.02 + .26 * seed.z;
        float2 extent = radius * float2(1., elongation);
        float2 spacing = float2(24.,32.) / count;
        // Leave enough room for the filtered rim inside each jittered cell.
        float2 margin = 1.33 * extent / spacing;
        float2 center = lerp(margin, 1. - margin, seed.xy);
        float2 q = (frac(grid) - center) * spacing / extent;
        q.x += (.14 * seed.y - .07) * q.y * q.y;
        lens = float4(q, radius, 1. / elongation);
        return cap(q, pixel / radius) * present;
    }
};
FWater water;
Bead = 0.;
float amount = saturate(Amount);
if (amount <= 0.) return float4(0.,0.,0.,0.);

// Broad wet areas follow the skin. Finer disturbances break up their edges.
float2 p = UV * float2(5.5, 4.1);
float2 warp = .36 * sin(UV.x * float2(3.14159265,6.28318531) + UV.y * float2(7.4,3.6));
float3 a = water.noise(p + warp, 11.);
float3 b = water.noise(p * 2. + warp + .65 * a.x, 22.);
float3 c = water.noise(p * 5. + .73 * b.x, 55.);
float3 d = water.noise(p * 13. + .79 * c.x, 143.);
float density = dot(float4(a.x,b.x,c.x,d.x), float4(.5,.26,.15,.09));
float level = density - (.73 - .47 * amount);
float area = smoothstep(-.095, .075, level) * smoothstep(0., .14, amount);
float film = area * (.82 + .18 * smoothstep(-.04, .24, level));
float2 gradient = .5 * a.yz + .52 * b.yz + .75 * c.yz + 1.17 * d.yz;
float2 meniscus = -gradient * area * (.011 + .23 * (1. - area));

// Two scales of pinned beads. Their positions stay fixed as more water collects.
float2 footprint = fwidth(UV * float2(24.,32.));
float pixel = max(footprint.x, footprint.y);
float localWet = .34 * amount + .66 * film;
float4 smallCap, largeCap;
float fine = water.pinned(UV + float2(.137,.71), float2(48.,64.), .079, localWet, pixel, smallCap);
float drops = water.pinned(UV, float2(21.,26.), .196, localWet, pixel, largeCap);
float raised = drops + (1. - drops) * fine;
Bead = drops > fine * (1. - drops) ? largeCap : smallCap;

// Independently phased drops slow down and release along fixed winding paths.
// Only Seconds moves them. Changing the wetness leaves their positions intact.
float laneX = UV.x * 11.;
int column = int(water.wrap(floor(laneX), 22.));
float4 lane = water.random4(int2(column,593));
float pitch = 10. + 7. * lane.x;
float clock = Seconds * (.071 + .159 * lane.y) + lane.z;
float travel = clock - .123 * sin(6.28318531 * clock);
float y = UV.y * 32.;
float row = y / pitch - travel;
float4 seed = water.random4(int2(column, int(floor(row))-127));
float active = smoothstep(.12, .35, amount - 1.11 * seed.w);
float2 phase = y * float2(1.22,3.6) + 6.28318531 * float2(lane.w,seed.y);
float bend = dot(sin(phase), float2(.095,.036));
float bendSlope = dot(cos(phase), float2(.1159,.1296));
float dx = (frac(laneX) - (.26 + .48 * seed.x)) * (24. / 11.) - bend;
float dy = (frac(row) - (.71 + .16 * seed.y)) * pitch;
float radius = .118 + .12 * seed.z;
float stretch = dy < 0. ? 1.85 : 1.08;
float2 q = float2(dx, dy / stretch) / radius;
q.x *= 1. + .5 * saturate(-q.y);
float head = water.cap(q, pixel / radius);

// The narrow raised stream tapers sooner than the damp track it leaves behind.
float age = saturate(-dy / (pitch * (.29 + .34 * seed.z)));
float behind = smoothstep(0., .18, -dy);
float width = radius * (.55 - .26 * age) * (.86 + .14 * sin(y * 5. + phase.x));
float stream = water.cap(float2(dx / width,0.), pixel / width);
stream *= .84 * behind * (1. - smoothstep(.31, .88, age));
float run = active * (head + (1. - head) * stream);
float4 ribbon = float4(dx / width, -dx * bendSlope / width, width, 1.);
if (run > (1. - run) * raised)
    Bead = lerp(ribbon, float4(q, radius, 1. / stretch), head);
raised = run + (1. - run) * raised;
float track = behind * (1. - smoothstep(.32,1.,age))
            * (1. - smoothstep(.46,1.,abs(dx) / (.07 + .88 * radius)));
film = max(film, max(.92 * active * track, .8 * raised));
return float4((1. - raised) * meniscus, film, raised);
