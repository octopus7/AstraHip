"""Author the non-simulated parts of the 170 cm study in armature space.
The three reference passes share the same front, oblique, side and back views.
All profile measurements below are in cm. X faces forward, Y is anatomical left.
"""
from math import pi, sin, cos, sqrt, exp, acos, atan2
import bpy
import numpy as np

TAU = 2*pi
SKIN, SWIM, TRIM, HAIR, LIPS, WHITE, IRIS, DARK = range(8)


def sat(x):
    return np.clip(x, 0., 1.)


def ramp(a, b, t):
    w = sat((t-a)/(b-a))
    return w*w*(3.-2.*w)


def gauss(x, w):
    return np.exp(-(x/w)**2)


def curve(profile, t):
    """Nonuniform cubic Hermite interpolation, slope-limited at extrema."""
    k, *columns = np.asarray(profile, float).T
    v = np.array(columns)
    h = np.diff(k)
    slopes = np.diff(v)/h
    m = np.zeros_like(v)
    a, b = slopes[:,:-1], slopes[:,1:]
    m[:,1:-1] = np.where(a*b>0, 2*a*b/np.where(a*b>0,a+b,1.), 0.)
    m[:,0], m[:,-1] = slopes[:,0], slopes[:,-1]
    t = np.clip(t,k[0],k[-1])
    i = np.clip(np.searchsorted(k,t)-1,0,len(h)-1)
    w = (t-k[i])/h[i]
    return (v[:,i]*(1-w)**2*(1+2*w)+v[:,i+1]*w*w*(3-2*w)
            + h[i]*w*(1-w)*((1-w)*m[:,i]-w*m[:,i+1]))


def unit(v):
    return v/np.maximum(1.e-10,np.linalg.norm(v,axis=-1,keepdims=True))


def xyz(x,y,z):
    return np.stack(np.broadcast_arrays(x,y,z),axis=-1)


def grid(rows, cols):
    return np.linspace(0.,1.,rows)[:,None],np.arange(cols)[None,:]*(TAU/cols)


class Parts:
    def __init__(self):
        self.points = []
        self.sections = [[] for _ in range(8)]
        self.count = 0

    def insert(self, p, quads, slot=SKIN):
        p = np.asarray(p,dtype='f').reshape(-1,3)
        assert np.isfinite(p).all()
        self.points.append(p)
        self.sections[slot].append(np.asarray(quads,np.int32)+self.count)
        self.count += len(p)

    def strip(self, p, slot=SKIN, closed=True, caps=False, reverse=False):
        n, m = p.shape[:2]
        indices = np.arange(n*m).reshape(n,m)
        j = np.roll(indices,-1,axis=1)
        q = np.stack((indices[:-1],j[:-1],j[1:],indices[1:]),axis=-1)
        if not closed:
            q = q[:,:-1]
        q = q.reshape(-1,4)
        old = self.count
        self.insert(p,q[:,::-1] if reverse else q,slot)
        if caps:
            for i, ring in enumerate([indices[0,::-1],indices[-1]]):
                if reverse:
                    ring = ring[::-1]
                center = np.full(len(ring), self.count)
                self.points.append(p[-i].mean(axis=0,keepdims=True))
                self.sections[slot].append(np.stack((ring+old,np.roll(ring,-1)+old,center),axis=-1))
                self.count += 1

    def ball(self, pos, radius, slot=SKIN, steps=16, sides=32, tilt=0.):
        u, a = grid(steps+1,sides)
        h = (u-.5)*(pi-.05)
        x,y,z = radius[0]*np.cos(h)*np.cos(a),radius[1]*np.cos(h)*np.sin(a),radius[2]*np.sin(h)
        self.strip(xyz(x,np.cos(tilt)*y-np.sin(tilt)*z,np.sin(tilt)*y+np.cos(tilt)*z)+pos,slot,caps=True)

    def tube(self,path,radius,slot=SKIN,sides=10):
        p = np.array(path)
        up = unit(np.gradient(p,axis=0))
        ref = np.eye(3)[np.argmin(abs(up[0]))]
        normal = [unit(np.cross(up[0],ref))]
        for v in up[1:]:
            prev = normal[-1]
            normal.append(unit(prev-np.dot(v,prev)*v))
        n = np.stack(normal)[:,None,:]
        a = np.arange(sides)[None,:,None]*(TAU/sides)
        self.strip(p[:,None,:] + np.asarray(radius).reshape(-1,1,1)*(
            np.cos(a)*n+np.sin(a)*np.cross(up[:,None,:],n)),slot,caps=True)

    def triangles(self):
        groups = []
        for polys in self.sections:
            pieces = []
            for q in polys:
                pieces.append(q[:,:3])
                if q.shape[1]==4:
                    pieces.append(q[:,[0,2,3]])
            if pieces:
                groups.append(np.concatenate(pieces))
        return groups

    def union(self, other, size, relax, adjust):
        """Join the fingers, palm, shoulders and limbs before rigging.
        Work in scene centimeters. Restore the analytic join profiles after smoothing.
        """
        m = bpy.data.meshes.new('Volume')
        m.from_pydata(np.vstack(other.points).tolist(),[],np.vstack(other.triangles()).tolist())
        m.update()
        obj = bpy.data.objects.new('Volume',m)
        bpy.context.scene.collection.objects.link(obj)
        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        m.remesh_voxel_size = size
        m.remesh_voxel_adaptivity = 0.
        bpy.ops.object.voxel_remesh()
        mod = obj.modifiers.new("Relax","SMOOTH")
        mod.factor,mod.iterations = .69,relax
        bpy.ops.object.modifier_apply(modifier=mod.name)
        mod = obj.modifiers.new("Curvature reduction","DECIMATE")
        mod.ratio = .22
        mod.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=mod.name)
        m = obj.data
        v = np.empty(len(m.vertices)*3,dtype='f')
        m.vertices.foreach_get('co',v)
        v = adjust(v.reshape(-1,3))
        m.calc_loop_triangles()
        faces = np.empty(len(m.loop_triangles)*3,dtype=np.int32)
        m.loop_triangles.foreach_get('vertices',faces)
        self.insert(v,faces.reshape(-1,3))
        bpy.data.objects.remove(obj,do_unlink=True)
        bpy.data.meshes.remove(m)


def boundary(body,z0,cx,cy):
    ring = body[(np.abs(body[:,2]-z0)<.001) & ((body[:,1]>0.) if cy else True)]
    assert len(ring) >= 120, (z0,len(ring))
    theta = np.arctan2(ring[:,1]-cy,ring[:,0]-cx)
    def sample(angle):
        return [np.interp(angle,theta,row,period=TAU) for row in ring[:,:2].T]
    return sample


# height, half-width, anterior envelope, posterior envelope
CHEST = [
 (112.65,11.16,10.18,-8.12),(113.38,11.28,10.32,-8.25),(115.7,11.93,10.5,-8.5),
 (118.,12.3,10.6,-8.6),(119.6,12.6,10.92,-8.9),(121,12.84,11.68,-9.3),
 (123.6,13.04,12.17,-9.85),(125,13.18,12.14,-10.25),(126,13.1,11.86,-10.5),
 (127,13.,11.25,-10.9),(128.5,13.12,10.18,-11.15),(129.7,13.3,9.2,-11.25),
 (131,13.7,8.,-11.25),(132,14.,7.,-11.25),(133.3,14.7,6.2,-11.2),
 (135,15.,5.,-11.1),(136,15.35,4.24,-10.97),(137.5,15.15,3.65,-10.67),
 (139,14.3,2.79,-10.1),(140,12.82,2.14,-9.6),(141.2,10.1,1.85,-9.),
 (142.27,7.52,1.85,-8.4),(143.5,5.85,2.,-7.7),(144.8,5.,2.35,-7.15),
 (146.4,4.63,3.1,-6.5),(147.75,4.66,3.65,-6.3),(150,4.7,4.8,-6.6),
 (153,5.2,5.,-7.2),(155.,4.92,4.35,-6.22)]


def trunk(a,z):
    w,front,back = curve(CHEST,z)
    c,s = np.cos(a), np.sin(a)
    y = w*s
    d = np.abs(y)
    x = (front+back)*.5 + (front-back)*.5*c
    # Rib cage and the stretched, lightly gathered bandeau profile.
    f = ramp(0,.64,c)
    stretch = gauss(z-124.25,5.2)
    x += f*stretch*(2.04*gauss(d-7.45,3.85) - .63*gauss(y,3.6))
    x += f*(.31*gauss(d-5.55,2.35)*gauss(z-116,4.1)-.18*gauss(y,1.6)*gauss(z-115,4.2))
    # Clavicles, sternal notch and neck muscles.
    x += (.34*gauss(z-138.4-.08*d,.53)*gauss(d-6.,5.7)
          -.28*gauss(z-138.42,1.)*gauss(d,1.1)
          +.27*gauss(d-1.6-.29*(z-139.),.78)*gauss(z-143.,4.2))*f
    x += ramp(0,-.55,c)*(.36*gauss(y,1.05)*gauss(z-131,12.5)
          -.55*gauss(d-6.6,3.75)*gauss(z-132,5.35))
    return xyz(x,y,z)


def upper(parts,body):
    solid = Parts()
    u,a = grid(158,144)
    solid.strip(trunk(a,112.65+42.35*u),caps=True)
    # Height, lateral center, half width, center in depth, half depth.
    arm = [
     (79.,25.42,.68, .72,2.81),(80.8,25.54,1.44,.77,3.85),(83.5,25.25,1.71,.9,3.7),
     (86,24.85,1.85,1.15,3.26),(88.7,24.45,1.92,.65,2.92),(91.36,23.9,2.07,-.2,2.72),
     (94,23.25,2.3,-1.,2.95),(96,22.7,2.6,-1.7,3.15),(99.4,21.85,3.,-2.5,3.35),
     (102,21.15,3.36,-2.95,3.4),(104.7,20.5,3.62,-3.4,3.6),(107,19.85,3.82,-4.15,3.75),
     (110,19.35,3.65,-4.75,3.6),(112,18.75,3.36,-4.85,3.7),(118,17.5,3.28,-4.7,3.9),
     (123,16.85,3.42,-4.6,4.3),(128,16.42,3.66,-4.47,4.52),(131,16.11,3.78,-4.38,4.68),
     (134,15.44,3.97,-4.,4.99),(136,15.,3.98,-3.75,4.92),(137.5,14.45,3.92,-3.72,4.58),
     (139.,13.84,3.36,-3.64,3.72),(140.,13.24,2.52,-3.66,2.64),
     (140.64,12.65,1.54,-3.62,1.64),(140.9,12.,.5,-3.57,.63)]
    u,a = grid(206,52)
    z = 79.+61.9*u
    cy,ry,cx,rx = curve(arm,z)
    x = cx+rx*np.cos(a) + .27*gauss(z-119.,4.55)*ramp(.1,.89,np.cos(a)) - .39*gauss(z-112.2,1.3)*ramp(.1,.87,-np.cos(a))
    y = cy+ry*np.sin(a) + .36*gauss(z-90.8,1.)*gauss(np.cos(a)+.68,.29)
    for side in (-1,1):
        solid.strip(xyz(x,side*y,z),caps=True,reverse=side<0)
        # Relaxed fingers, slightly different flexion for each joint.
        for i,x0 in enumerate((3.44,1.49,-.41,-2.08)):
            h = (7.35,8.26,7.58,6.35)[i]
            r = (.94,.995,.91,.777)[i]
            t = np.linspace(0.,1.,19)
            k = 1.+.13*i
            px = x0+(.18-.19*i)*t+(.41+.135*i)*t**3
            py = 25.2+.18*i+.48*np.sin(pi*t)-k*(.36*t+2.1*t**2.65)
            pz = 81.04-h*(t+.045*np.sin(pi*t))
            finger = xyz(px,side*py,pz)
            rad = r*(1.-.265*t+.08*gauss(t-.5,.093)+.051*gauss(t-.79,.059))
            solid.tube(finger,rad,sides=14)
            solid.ball(finger[-1],(rad[-1],)*3)
        thumb = np.array([[3.15,24.6,86.45],[3.85,24.12,84.8],[4.59,23.4,83.3],
                          [5.,22.37,81.8],[5.,21.71,80.21],[4.68,21.55,78.66]])
        thumb[:,1] *= side
        solid.tube(thumb,[1.5,1.56,1.36,1.1,1.04,.89],sides=20)
        solid.ball(thumb[-1],(.89,.9,.91))
    waist = boundary(body,113.38,1.04,0)
    def adjust(p):
        x,y,z = p.T
        near = (z<116.7)&(abs(y)<14.1)
        a = np.arctan2(y[near],x[near]-1.04)
        zx = z[near]
        sx, sy = waist(a)
        factor = 1.0008+np.minimum(zx-113.36,0.)*.042
        w = ramp(116.6,113.55,zx)
        p[near,0] += w*(1.04+(sx-1.04)*factor+(zx-113.38)*.101*np.cos(a)-x[near])
        p[near,1] += w*(sy*factor+(zx-113.38)*.245*np.sin(a)-y[near])
        return p
    parts.union(solid,.181,9,adjust)

    # The opaque top and both rolled edges share the spine influences.
    u,a = grid(89,184)
    f = np.cos(a)
    hem = 117.12+.89*f*f+.18*f
    top = 125.55 + 3.42*f + 1.14*gauss(abs(np.sin(a))-.48,.33)*ramp(.0,.9,f) + .21*f*f
    top += .55*gauss(f+1,.48)
    z = hem + u*(top-hem)
    fold = .092*np.sin(z*4.87+.84*np.sin(4*a))*gauss(z-123,1.92)*gauss(a%(2*pi)-pi,5.6)*gauss(np.sin(a),.32)
    fold += .148*np.sin(3.6*z-6.*f)*gauss(f-.24,.33)*gauss(u-.52,.41)
    rolled = .115*gauss(u-.031,.017)+.081*gauss(u-.975,.019)
    pad = .211+.68*fold+rolled+.078*gauss(u-.062,.044)
    pad *= .67+.33*ramp(-.011,.021,u)*ramp(1.011,.982,u)
    layer = trunk(a,z)+xyz(np.cos(a)*pad,np.sin(a)*pad,0)
    for lo,hi,slot in [(0,3,TRIM),(3,86,SWIM),(86,88,TRIM)]:
        parts.strip(layer[lo:hi+1],slot)

def feet(parts,body):
    # Build one ankle, arch, heel and five toe pads, then mirror exactly.
    boot = Parts()
    lower = [
     (3.4,6.82,2.84,-5.6,3.55),(5.3,6.79,2.97,-5.61,4.13),(7.7,6.7,2.96,-5.78,3.97),
     (10,6.68,2.7,-5.85,3.84),(13,6.85,2.5,-5.65,3.48),(16,6.96,2.68,-5.7,3.52),
     (19.35,7.2,3.1,-5.75,3.9),(22,7.4,3.45,-5.8,4.),(24,7.5,3.76,-5.9,4.28),
     (26.6,7.6,4.06,-5.93,4.57),(29,7.6,4.46,-6,4.88),(31.5,7.7,4.9,-6,5.32),
     (33.4,7.75,5.02,-6,5.46),(36,7.98,5.16,-5.8,5.45),(38.4,8.1,4.96,-5.52,5.45),
     (39.3,8.1,4.93,-5.43,5.42)]
    u,a = grid(102,72)
    z = 3.4+35.9*u
    cy,ry,cx,rx = curve(lower,z)
    c,s = np.cos(a),np.sin(a)
    x = cx+rx*c+.22*gauss(z-26.,9)*gauss(s+.23,.3)*ramp(0,.8,c)
    y = cy+ry*s+s*(.42*gauss(z-9.7+.74*s,1.09)*gauss(c+.07,.38))
    boot.strip(xyz(x,y,z),caps=True)
    sole = [
     (-10.12,6.51,.24,2.37,2.64),(-9.8,6.55,1.33,1.05,4.29),(-9.,6.58,2.24,.31,6.24),
     (-7.6,6.56,2.86,.11,7.2),(-5.52,6.69,3.06,.093,8.82),(-3.5,6.9,3.,.22,9.96),
     (-2.,7.09,2.95,.52,8.7),(-.36,7.36,3.07,.79,6.86),(1.55,7.72,3.49,.67,5.31),
     (3.7,8.05,4.13,.13,4.43),(5.47,8.44,4.54,.074,3.83),
     (6.98,8.61,4.51,.15,3.36),(8.36,8.43,3.68,.36,2.91),(9.5,7.74,2.27,.82,2.19)]
    u,a = grid(80,56)
    x = -10.12+19.62*u
    cy,ry,lo,hi = curve(sole,x)
    c,s = np.cos(a),np.sin(a)
    z = .5*(lo+hi)+.5*(hi-lo)*s - .56*c*gauss(x-.75,4.93)
    boot.strip(xyz(x,cy+ry*c,np.maximum(.068,z)),caps=True)
    for i in range(5):
        t = np.linspace(0.,1.,12)
        size = [1.32,1.01,.95,.85,.81][i]
        end = [11.94,12.10,11.31,10.37,9.22][i]
        radius = size*(1.-.147*t-.16*gauss(t-.52,.17))
        p = xyz(6.19+(end-6.19)*t,5.33+1.67*i+(.78+.16*i)*t,1.39-.086*i+.175*np.cos(4.7*t))
        boot.tube(p,radius,sides=16)
        boot.ball(p[-1],(radius[-1],)*3)
    rim = boundary(body,38.4,-5.52,8.1)
    def adjust(p):
        x,y,z = p.T
        near = z>35.5
        a = np.arctan2(y[near]-8.1,x[near]+5.52)
        zv = z[near]
        sx, sy = rim(a)
        w = ramp(35.5,38.17,zv)
        k = 1.001-.055*np.maximum(zv-38.45,0.)
        p[near,0] += w*(-5.52+(sx+5.52)*k+.12*(zv-38.4)-x[near])
        p[near,1] += w*(8.1+(sy-8.1)*k+(.05-.093*np.sin(a))*(zv-38.4)-y[near])
        p[:,2] = np.maximum(p[:,2],.055)
        return p
    left = Parts()
    left.union(boot,.156,7,adjust)
    v = np.vstack(left.points)
    t = left.triangles()[0]
    parts.insert(v,t)
    parts.insert(v*[1,-1,1],t[:,::-1])


# Cross sections through the chin, jaw, brow and cranial vault.
HEAD = [
 (146.51,.53,6.87,5.14),(146.66,1.72,7.39,3.97),(147.12,2.85,7.95,1.79),
 (148.24,3.98,8.14,-.95),(149.55,5.11,8.07,-3.85),(151.,5.95,8.39,-5.91),
 (153.,6.64,8.25,-7.43),(155.22,7.19,8.3,-8.54),(156.31,7.28,8.28,-8.91),
 (157.68,7.16,8.27,-9.33),(159.1,7.12,8.72,-9.51),(160.75,7.18,8.74,-9.43),
 (162.5,7.03,8.53,-9.05),(164.46,6.56,7.9,-8.23),(166.15,5.63,6.68,-6.82),
 (167.55,4.25,5.03,-5.18),(168.6,2.31,2.65,-2.96),(168.91,.47,.41,-.68)]


def face(y,z):
    w,front,back = curve(HEAD,z)
    d = abs(y)
    c = np.sqrt(np.maximum(0.,1.-(d/w)**2))
    # A flatter facial plane rolls gently onto the sides of the skull.
    x = .5*(front+back)+.5*(front-back)*c
    x += ramp(0,.66,c)*(.23*gauss(z-155,5.6)+.10)*d*d/w
    # Malar eminences, recessed orbits, lateral brow and chin.
    x += (.38*gauss(d-4.61,2.03)*gauss(z-155.39,1.84)
        -.35*gauss(d-3.14,1.85)*gauss(z-157.67,1.09)
        +.37*gauss(d-3.65,2.6)*gauss(z-159.4,.69)
        +.29*gauss(d-3.38,2.54)*gauss(z-152.1,1.94)
        +.31*gauss(y,1.96)*gauss(z-147.95,1.04)
        +.59*gauss(y,2.46)*gauss(z-151.,1.73)
        -.12*gauss(y,.285)*gauss(z-152.17,.57)
        -.083*gauss(d-1.72+.45*(z-153),.42)*gauss(z-152.5,.87))
    # Nose bridge, tip, wings and the columella.
    x += (1.17*gauss(y,.86)*gauss(z-155.48,2.95)
        +1.22*gauss(y,.922)*gauss(z-153.94,.948)
        +.83*gauss(d-1.03,.592)*gauss(z-153.55,.60)
        +.52*gauss(y,.33)*gauss(z-153.16,.38))
    return x


def head(p):
    u,a = grid(138,160)
    z = 146.51+22.4*u
    w,front,back = curve(HEAD,z)
    y = w*np.sin(a)
    c = np.cos(a)
    base = .5*(front+back)+.5*(front-back)*c
    x = base + ramp(0,.44,c)*(face(y,z)-base)
    p.strip(xyz(x,y,z),caps=True)

    for s in (-1,1):
        p.ball((-.86,7.03*s,155.12),(.97,.82,1.99),tilt=-.13*s)
        t = np.linspace(-1.18,4.33,46)
        p.tube(xyz(-.71+1.02*np.cos(t)-.28*np.sin(t),s*(7.53+.17*np.cos(t)),155.31+1.91*np.sin(t)),
               .185+.065*np.sin(t),sides=10)
        t = np.linspace(-1.04,2.7,32)
        p.tube(xyz(-.86+.51*np.cos(t)-.24*np.sin(t),s*(7.78+.03*np.cos(t)),155.36+1.24*np.sin(t)),.113)
        t = np.linspace(0.,1.,20)
        ny = s*(.47+.72*t)
        nz = 153.24+.09*np.sin(pi*t)+.072*t
        p.tube(xyz(face(ny,nz)+.017,ny,nz),.02+.089*np.sin(pi*t),DARK,8)
        # Eyeball surface clipped analytically at the upper and lower eyelids.
        def eye(t,f):
            y = s*(3.13+1.51*t)
            q = np.maximum(.0005,1.-t*t)**.82
            z = 157.49+.123*t+f*q*np.where(f>0.,.557,.365)
            x = face(y,z)+.055+.41*q*(1.-.54*f*f)
            return xyz(x,y,z)
        t = np.linspace(-.998,.998,61)[None,:]
        e = np.linspace(-1.,1.,27)[:,None]
        pt = eye(t,e)
        # Use concentric, clipped iris rings to avoid jagged polygon boundaries.
        p.strip(pt,WHITE,closed=False,reverse=s<0)
        u,a = grid(13,60)
        r = .011+.632*u
        dy = np.cos(a)*r-.053
        q = np.maximum(.001,1.-(dy/1.51)**2)**.82
        dz = .065+np.sin(a)*r-.123*dy/1.51
        f = dz/q/np.where(dz>0.,.557,.365)
        iris = eye(dy/1.51,f)
        iris[:,:,0] += .033-.73*np.maximum(0.,abs(f)-.933)
        for i,j,slot in [(0,5,DARK),(5,11,IRIS),(11,12,DARK)]:
            p.strip(iris[i:j+1],slot,reverse=s>0)
        center = eye(np.array([-.13]),np.array([.42]))[0]
        p.ball(center+(.037,0,0),(.065,.065,.065),WHITE,8,10)
        for sign in [-1,1]:
            path = eye(t[0],np.array(sign))
            thick = np.sqrt(1.-t[0]**2)
            rim = path.copy()
            rim[:,2] += sign*(.083 if sign==1 else .049)*thick
            p.tube(rim,.039+(.131 if sign==1 else .084)*thick,SKIN,12)
            lash = path.copy()
            lash[:,0] += .079*thick
            lash[:,2] += .025*sign
            if sign==1:
                p.tube(lash,.014+(.077+.025*t[0])*thick,DARK,8)
                fold = path.copy()
                fold[:,2] += .348*thick
                fold[:,0] = face(fold[:,1],fold[:,2])+.054*thick
                p.tube(fold,.019+.054*thick,SKIN,8)
        t = np.linspace(0.,1.,42)
        by = s*(1.44+4.08*t)
        bz = 159.18+.52*np.sin(3.37*t-.19)-.11*t
        arch = np.linspace(-1.,1.,6)[:,None]
        bz = bz+(.025+.24*(1-t)**.65*ramp(-.1,.09,t))*arch
        p.strip(xyz(face(by,bz)+.055-.044*arch**2,by,bz),HAIR,closed=False,reverse=s<0)

    y = np.linspace(-2.37,2.37,81)
    m = np.maximum(.001,1.-(y/2.39)**2)
    seam = 150.79+.048*gauss(y,.36)+.254*(y/2.39)**4
    for sign in [-1,1]:
        t = np.linspace(0.,1.,14)[:,None]
        z = seam+sign*(.022+t*(.494+.228*gauss(abs(y)-.69,.47) if sign>0 else .745)*m**.86)
        x = face(y,z)+m**1.24*(.021+.321*(1-t)+(.205 if sign<0 else .158)*np.sin(pi*t))
        p.strip(xyz(x,y,z),LIPS,closed=False,reverse=sign<0)
    p.tube(xyz(face(y,seam)+.023+.305*m**1.24,y,seam),.012+.038*m,DARK,8)

def coiffure(p):
    # Swept center part. Curves bend down behind the pinna towards the low bun.
    def layer(a,u):
        c,s = np.cos(a),np.sin(a)
        low = 155.9+6.04*c + 2.81*ramp(.33,.94,c) - .48*gauss(s,.112)*ramp(.6,1,c)
        theta = np.arccos(np.clip((low-159.76)/10.09,-.997,.996))*(1.-u)
        v = np.sin(theta)
        z = 159.76+10.09*np.cos(theta)
        x = -.46+9.83*v*c
        y = 7.99*v*s
        phase = z - .605*x + .018*x*x + .35*np.sin(.63*x+.15*y) + .33*np.sin(1.24*y+.347*z)
        # Groove relief follows the sweep, with fine ridges and a soft part.
        wave = .065*np.sin(4.54*phase)+.052*np.sin(9.07*phase)+.027*np.cos(17.49*phase)
        k = (.35*gauss(x-6.6,3.55)*gauss(z-165.5,3.1)
             -.42*gauss(y,.392)*ramp(-5.,3.,x)+wave)
        k = k*ramp(.999,.94,u) - .37*gauss(u,.029)
        return xyz(x+k*c*v,y+k*s*v,z+k*np.cos(theta))
    u,a = grid(123,176)
    surf = layer(a,u*.997)
    rim = surf[0]*[.917,.9,1.]+[0,0,.47]
    p.strip(np.concatenate((rim[None],surf)),HAIR,caps=True)
    # Coiled chignon with a shallow central dimple.
    u,a = grid(72,128)
    b = (u-.5)*(pi-.032)
    r = np.cos(b)
    twist = 8.*a-7.4*b+.48*np.sin(2*a)
    groove = (.263*np.sin(twist)+.104*np.sin(2.*twist)+.051*np.cos(6*twist))*r
    x = -9.64-(4.19+groove)*np.sin(b)+1.08*gauss(b-1.59,.295)
    y = (5.17+groove)*r*np.cos(a)
    z = 154.19+(4.98+groove)*r*np.sin(a)+.58*np.sin(b)
    p.strip(xyz(x,y,z),HAIR,caps=True,reverse=True)
    for s in (-1,1):
        # Loose, tapered locks at the temple and nape.
        for j in range(3):
            t = np.linspace(0.,1.,35)
            path = xyz(5.37-3.71*t-.16*j+.36*np.sin(7*t),
                       s*(4.86+2.09*np.sin(1.91*t)+.11*j),
                       163.86-8.87*t+.29*j-.39*np.sin(5.4*t))
            p.tube(path,.015+(.19-.035*j)*(1-t)**.63,HAIR,9)
        for j in range(2):
            t = np.linspace(0.,1.,28)
            p.tube(xyz(-7.45+.95*t+.45*np.sin(5.8*t),s*(3.98+.7*j-.96*t),
                        154.55-(6.35-1.73*j)*t),.014+.126*(1-t),HAIR,9)


def influence(points):
    x,y,z = points.T
    d = np.abs(y)
    # Regions at the axilla and the lateral chest have different weights.
    # The front and back of the top remain on the rib cage.
    arm = ramp(11.8,17.35,d)*ramp(142.3,132.6,z)
    arm = np.where((d>13.48)&(z<127.5),1.,arm)
    arm = np.where((d<13.48)&(z<127.5),0.,arm)
    elbow = ramp(116.,107.,z)
    wrist = ramp(92.8,86.25,z)
    head = ramp(145.55,150.8,z)
    head = np.maximum(head,ramp(2.9,4.96,x)*ramp(146.31,146.52,z))
    neck = ramp(140.1,145.1,z)
    spine = ramp(100,114,z)
    foot = ramp(13.1,5.9,z)
    for i in range(len(z)):
        suffix = '_l' if y[i]>0 else '_r'
        if z[i]<43.:
            group = {'calf'+suffix:1.-foot[i],'foot'+suffix:foot[i]}
        elif arm[i]>0:
            group = {'spine':1.-arm[i],'upperarm'+suffix:arm[i]*(1.-elbow[i]),
                     'lowerarm'+suffix:arm[i]*(elbow[i]-wrist[i]),'hand'+suffix:arm[i]*wrist[i]}
        elif z[i]>140.:
            group = {'spine':1-neck[i],'neck':neck[i]-head[i],'head':head[i]}
        else:
            group = {'pelvis':1.-spine[i],'spine':spine[i]}
        vals = {k:v for k,v in group.items() if v>1.e-5}
        total = sum(vals.values())
        yield {k:float(v/total) for k,v in vals.items()}


def charts(mesh,points,tri):
    """Match the waist/calf UV phase of Figure. Switch to local charts for the
    arms and head, and planar UVs at the poles. One texture tile is 32 cm high.
    """
    pos = points[tri]
    x,y,z = np.moveaxis(pos,-1,0)
    avg = pos.mean(1)
    side = np.where(avg[:,1:2]>0.,1.,-1.)
    near = .5*pi-np.arctan2(x-.25,side*y-8.8)
    far = np.arctan2(side*y+8.8,x-.25)
    u = 2.+side*(near+far)/pi
    arm = (abs(avg[:,1:2])>13.39) & (avg[:,2:3]<139.9)
    head = avg[:,2:3]>142.4
    cy = np.interp(z,[80,91,112,123,136],[25.6,24.,18.75,16.85,15.])
    cx = np.interp(z,[80,91,112,123,136],[.84,-.18,-4.86,-4.6,-3.85])
    u = np.where(arm,np.arctan2(y-side*cy,x-cx)/pi+side*.83,u)
    u = np.where(head,np.arctan2(y,x+.53)/pi,u)
    # Unwrap each triangle locally by multiples of the water-field period.
    u -= 2*np.rint((u-u[:,:1])/2.)
    uv = np.stack((u,z/32.),axis=-1)
    n = np.cross(pos[:,1]-pos[:,0],pos[:,2]-pos[:,0])
    # Ends of fingers, horizontal feet, lids and closed tubes.
    e = uv[:,1:]-uv[:,:1]
    area = abs(e[:,0,0]*e[:,1,1]-e[:,0,1]*e[:,1,0])
    poles = (area<1.e-8) | (abs(unit(n)[:,2])>.955) | (np.ptp(u,axis=1)>.65)
    axis = np.argmax(abs(n),axis=1)
    for i in range(3):
        sel = poles & (axis==i)
        uv[sel] = pos[sel][:,:,[j for j in range(3) if i!=j]] / 32.
    mesh.uv_layers.active.data.foreach_set('uv',uv.astype('f').ravel())


def create(body, bind, material, skin, swim, trim):
    p = Parts()
    upper(p,body)
    feet(p,body)
    head(p)
    coiffure(p)
    mats = [skin,swim,trim,
            material("Hair",(.067,.028,.014),.42),material("Lips",(.48,.129,.096),.41),
            material("White",(.68,.69,.628),.26),material("Iris",(.071,.157,.133),.29),
            material("Dark",(.016,.007,.004),.26)]
    points = np.vstack(p.points).astype('f')
    groups = p.triangles()
    assert len(groups)==len(mats)
    tri = np.vstack(groups)
    parts = bind("Guide",points.tolist(),tri.tolist(),mats,list(map(len,groups)),influence(points))
    charts(parts.data,points,tri)
    print("Follower",len(points),"vertices",len(tri),"triangles",flush=True)
    return parts
