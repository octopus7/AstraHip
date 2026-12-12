"""Build this project's UE assets inside the unattended editor, in dependency order."""
import hashlib
import json
import os
from pathlib import Path

import unreal as u

root = Path(u.Paths.convert_relative_path_to_full(u.Paths.project_dir()))
assets = u.EditorAssetLibrary
tools = u.AssetToolsHelpers.get_asset_tools()
matlib = u.MaterialEditingLibrary
base = '/Game/Coast'
surface_path = base + '/Materials'
texture_path = base + '/Textures'
figure_path = base + '/Figure'
bikini_path = base + '/Bikini'
bikini_work = root / 'Saved' / 'Bikini'
bikini_slots = ('Skin','Swim','Hair','Eyes','Mouth')
report = {}
# Linear diffuse, perceptual roughness, dielectric specular.
features = {
    'Hair': ((.044,.017,.009),.432,.32),
    'Lips': ((.339,.075,.056),.39,.36),
    'White': ((.594,.613,.577),.276,.38),
    'Iris': ((.035,.101,.092),.287,.382),
    'Dark': ((.009,.004,.003),.344,.29),
}
body_slots = ('Skin','Swim','Trim',*features)
mascot = {
    'Plush': ((.845,.751,.641),.79,.28),
    'Blush': ((.916,.334,.356),.76,.28),
    'Cocoa': ((.044,.014,.008),.66,.23),
    'Glass': ((.018,.008,.011),.15,.46),
    'Gleam': ((1.,.949,.85),.24,.25),
    'Berry': ((.604,.071,.094),.48,.29),
    'Ribbon': ((.007,.245,.255),.54,.31),
}


def set_props(obj, **props):
    for key, value in props.items():
        obj.set_editor_property(key, value)
    return obj


def save(obj):
    if not obj or not assets.save_loaded_asset(obj, only_if_is_dirty=False):
        raise RuntimeError('Could not save ' + str(obj))


def upload(path, folder, name, options=None):
    target = folder + '/' + name
    old = assets.load_asset(target) if assets.does_asset_exist(target) else None
    # The mascot FBX is generated locally. A clean checkout already has the
    # finished skeletal mesh, morph targets and skeleton in Content.
    if name=='SK_Rabbit' and not path.is_file() and old:
        return old
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    if old and assets.get_metadata_tag(old, 'CoastSource') == sha:
        if not options or old.get_editor_property("skeleton"):
            return old
    task = set_props(u.AssetImportTask(), automated=True, filename=str(path),
                     destination_path=folder, destination_name=name, replace_existing=True,
                     replace_existing_settings=True, save=False)
    if options:
        set_props(task, options=options, factory=u.FbxFactory())
        # Atomic FBX reimport reads the asset's old settings, even with a
        # configured task. Upgrade the original rigid mask in place.
        if old and name=='SK_Rabbit':
            set_props(old.get_editor_property('asset_import_data'), import_morph_targets=True)
    tools.import_asset_tasks([task])
    obj = assets.load_asset(target)
    if not obj:
        raise RuntimeError('Import failed ' + target + ' ' + str(task.get_editor_property('imported_object_paths')))
    assets.set_metadata_tag(obj, 'CoastSource', sha)
    return obj


def mesh(name, skeleton=None, atlas=False):
    opts = set_props(u.FbxImportUI(), automated_import_should_detect_type=False,
                     mesh_type_to_import=u.FBXImportType.FBXIT_SKELETAL_MESH,
                     import_as_skeletal=True, import_mesh=True, import_materials=False, import_textures=False,
                     import_animations=False, create_physics_asset=False)
    if skeleton:
        set_props(opts, skeleton=skeleton)
    data = opts.get_editor_property('skeletal_mesh_import_data')
    set_props(data, convert_scene=False, convert_scene_unit=False, force_front_x_axis=False,
              import_meshes_in_bone_hierarchy=True, import_morph_targets=(name=='Rabbit'),
              normal_import_method=(u.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS_AND_TANGENTS if atlas
                                    else u.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS),
              update_skeleton_reference_pose=skeleton is None, use_t0_as_ref_pose=False)
    if atlas:
        asset_name = 'SK_Bikini' if name=='Figure' else 'SK_BikiniGuide'
        sk = upload(bikini_work/'Rig'/(name+'.fbx'), bikini_path, asset_name, opts)
        subsystem = u.SkeletalMeshEditorSubsystem
        build = subsystem.get_lod_build_settings(sk,0)
        set_props(build, use_full_precision_u_vs=True, recompute_normals=False, recompute_tangents=False,
                  use_high_precision_tangent_basis=True, threshold_uv=1.e-6)
        subsystem.set_lod_build_settings(sk,0,build)
    else:
        sk = upload(root / 'Art' / 'Figure' / (name+'.fbx'), figure_path, 'SK_'+name, opts)
    shared = sk.get_editor_property('skeleton')
    if not shared or (skeleton and shared != skeleton):
        raise RuntimeError('Unexpected skeleton on ' + name)
    slots = sk.get_editor_property('materials')
    names = []
    assigned = []
    for slot in slots:
        label = str(slot.get_editor_property('material_slot_name'))
        imported = str(slot.get_editor_property('imported_material_slot_name'))
        if imported in materials:
            label = imported
        names.append(label)
        if label not in materials:
            raise RuntimeError(f'Unexpected material {label} on {name}, imported {imported}')
        assigned.append(set_props(slot.copy(),material_interface=materials[label],material_slot_name=label))
    expected = {'Figure':{'Skin','Swim','Trim'},'Guide':set(body_slots),'Rabbit':set(mascot)}
    if atlas:
        expected = {'Figure':{'Skin','Swim'},'Guide':set(bikini_slots)}
    assert set(names)==expected[name], names
    set_props(sk, materials=assigned)
    assert all(slot.get_editor_property('material_interface')==materials[str(slot.get_editor_property('material_slot_name'))]
               for slot in sk.get_editor_property('materials'))
    if name!='Rabbit':
        u.SkeletalMeshEditorSubsystem.set_allow_cpu_access(sk, True)
    else:
        targets = [item.get_name() for item in sk.get_editor_property('morph_targets')]
        u.log('Rabbit bends '+str(targets))
        if len(targets)!=16:
            raise RuntimeError('Expected 16 rabbit ear shapes')
    if not skeleton:
        save(shared)
    save(sk)
    report[sk.get_name() if atlas else name] = dict(mesh=sk.get_path_name(), skeleton=shared.get_path_name(), slots=names)
    return shared


def node(kind, x, y, **settings):
    obj = matlib.create_material_expression(active, getattr(u, 'MaterialExpression' + kind), x, y)
    return set_props(obj, **settings)


def link(left, right, slot='', output=''):
    if not matlib.connect_material_expressions(left, output, right, slot):
        raise RuntimeError('Connection to '+str(right)+' / '+slot+' failed')


def pin(left, dest):
    if not matlib.connect_material_property(left, '', getattr(u.MaterialProperty, 'MP_'+dest)):
        raise RuntimeError('Failed output ' + dest)


def shader(label, width, code, x, y, extra=None, **ports):
    ins = [set_props(u.CustomInput(), input_name=k) for k in ports]
    def dtype(dim):
        return getattr(u.CustomMaterialOutputType,'CMOT_FLOAT'+str(dim))
    outputs = [set_props(u.CustomOutput(),output_name=name,output_type=dtype(dim))
               for name,dim in (extra or {}).items()]
    n = node('Custom', x, y, description=label, inputs=ins, output_type=dtype(width),
             additional_outputs=outputs, code=code)
    for key, source in ports.items():
        if isinstance(source,tuple):
            link(source[0],n,key,source[1])
        else:
            link(source,n,key)
    return n


def value(name, default, x, y):
    return node('ScalarParameter',x,y,parameter_name=name,default_value=default)


def solid(r,g,b,y):
    return node('Constant3Vector',-380,y,constant=u.LinearColor(r,g,b,1))


def scalar(n, y):
    return node('Constant',-360,y,r=n)


def tex(name, x, y):
    return node('TextureObject',x,y,texture=textures[name])


def code(name):
    return (root/'Art'/'Shaders'/(name+'.hlsl')).read_text(encoding='utf8')


def vertex(kind,y):
    expr = node(kind,-2210,y)
    interp = node('VertexInterpolator',-1940,y)
    link(expr,interp)
    return interp


def water(rest,rest_n,uv,film=None):
    # The default texture is only a type-compatible placeholder until BeginPlay.
    data = node('TextureObjectParameter',-2740,1210,parameter_name='ImpactBuffer',
                texture=textures['MicroHeight'],sampler_type=u.MaterialSamplerType.SAMPLERTYPE_MASKS)
    count = value('ImpactCount',0.,-2740,1510)
    layer = shader('Rest-space contact film',4,code('Impact'),-2220,1180,extra={'Splash':4,'Undercoat':4},
                   Rest=rest,RestN=rest_n,Impacts=data,Count=count)
    direction = node('VectorParameter',-2220,1670,parameter_name='WaterSunDirection',
                     default_value=u.LinearColor(.547,-.567,.616,1))
    energy = node('VectorParameter',-2220,1970,parameter_name='WaterSunEnergy',
                  default_value=u.LinearColor(3.35,3.15,2.90,1))
    # On fabric the only water comes from spray deposits.
    if film is None:
        film = bead = node('Constant4Vector',-2210,910,constant=u.LinearColor(0,0,0,0))
    else:
        bead = (film,'Bead')
    bed = shader('Water lens and sunlight footprint',4,code('WaterOptics'),-1530,930,
                 extra={'Radiance':4,'FabricUV':2,'JuicePath':1},Rest=rest,UV=uv,Film=film,Bead=bead,
                 Coat=layer,Splash=(layer,'Splash'),Eye=node('CameraVectorWS',-2210,580),
                 SunDirection=direction,SunEnergy=energy,Sky=tex('Horizon',-2220,2260),
                 Focus=value('WaterFocus',1.,-2220,2620))
    return layer,bed,energy


def coat(rest,uv,optics,base,normal,rough,spec):
    layer,bed,energy = optics
    pin(shader('Surface coverage',3,code('CoatColor'),-358,-672,
               Coat=layer,Undercoat=(layer,'Undercoat'),Color=base,Bed=bed,PathCm=(bed,'JuicePath')),'BASE_COLOR')
    pin(shader('Water reflection and focused sunlight',3,
               'float3 lightFilter=exp(-float3(.13,.63,8.5)*PathCm);\n'
               'return Light.rgb + Light.a * Sun.rgb * (.56 * Color + .032) * lightFilter;',
               -415,1030,Light=(bed,'Radiance'),Sun=energy,Color=base,PathCm=(bed,'JuicePath')),'EMISSIVE_COLOR')
    pin(shader('Surface height gradient',3,code('CoatNormal'),-359,422,
               Coat=layer,Undercoat=(layer,'Undercoat'),BaseN=normal,Rest=rest,UV=uv),'NORMAL')
    pin(shader('Deposit roughness',1,
               'float k=Coat.z; return lerp(R,k<.5?.81:k<1.5?.285:k<2.5?.44:k<3.5?.24:.16,Coat.x);',
               -320,70,Coat=layer,R=rough),'ROUGHNESS')
    pin(shader('Deposit specular',1,
               'return lerp(S,Coat.z<.5?.26:Coat.z<1.5?.31:Coat.z<2.5?.26:Coat.z<3.5?.08:.38,Coat.x);',
               -320,-182,Coat=layer,S=spec),'SPECULAR')
    return layer


def surface(name):
    global active
    path = surface_path+'/M_'+name
    if assets.does_asset_exist(path):
        active = assets.load_asset(path)
        matlib.delete_all_material_expressions(active)
    else:
        active = tools.create_asset('M_'+name, surface_path, u.Material, u.MaterialFactoryNew())
    if not active:
        raise RuntimeError('Material factory failed for '+name)
    if name in body_slots:
        set_props(active, used_with_skeletal_mesh=True)
        if name not in features:
            set_props(active, used_with_mesh_deformer=True)
    if name == 'Skin':
        set_props(active, shading_model=u.MaterialShadingModel.MSM_PREINTEGRATED_SKIN)
        rest = vertex('PreSkinnedPosition',-770)
        rest_n = vertex('PreSkinnedNormal',-566)
        uv = node('TextureCoordinate',-2160,55)
        albedo = tex('Dermis',-1790,-1110)
        micro = node('TextureObject',-1730,402,texture=textures['MicroHeight'],
                     sampler_type=u.MaterialSamplerType.SAMPLERTYPE_MASKS)
        wet = value('Wetness',.52,-2160,-293)
        flow = value('Flow',0.,-2160,-125)
        depth = value('WetDarkening',1.,-1390,-680)
        pore = value('PoreStrength',1.,-1450,690)
        state = shader('Moving water and damp tracks',4,code('Moisture'),-1800,-182,extra={'Bead':4},
                       UV=uv,Amount=wet,Seconds=flow)
        optics = water(rest,rest_n,uv,state)
        dry = shader('Rest space microstructure',4,code('SkinProjection'),-1190,390,
                      Rest=rest,RestN=rest_n,UV=uv,HeightMap=micro,PoreScale=pore,Bed=optics[1])
        base = shader('Projected skin albedo and absorption',3,code('Complexion'),-1050,-843,
                      Rest=rest,RestN=rest_n,AlbedoMap=albedo,Film=state,WetDarkening=depth,Bed=optics[1])
        n = shader('Surface normal under water',3,code('Relief'),-775,363,Film=state,DryNormal=dry)
        r = shader('Skin under the film',1,'return lerp(lerp(Dry.w,.215,Film.z),.29,Film.w);',
                   -798,24,Film=state,Dry=dry)
        spec = shader('Dielectric specular',1,'return lerp(lerp(.34,.30,Film.z),.07,Film.w);',
                      -813,-205,Film=state)
        layer = coat(rest,uv,optics,base,n,r,spec)
        pin(shader('Warm scattering',3,'return float3(.286,.099,.054)*(1.-.14*Film.z)*(1.-(abs(Coat.z-3.)<.5?.06:.84)*Coat.x);',
                   -838,689,Film=state,Coat=layer),'SUBSURFACE_COLOR')
        pin(scalar(.86,866),'OPACITY')
        pin(scalar(0.,-398),'METALLIC')
    elif name in ('Swim','Trim'):
        uv = node('TextureCoordinate',-2160,-210)
        rest = vertex('PreSkinnedPosition',-760)
        optics = water(rest,vertex('PreSkinnedNormal',-550),uv)
        cloth = tex('Weave',-1350,70)
        shade = 'float3(.016,.115,.134)' if name=='Swim' else 'float3(.39,.74,.64)'
        base = shader('Dyed tricot',3,code('Cloth').replace('DYE_COLOR',shade),-930,-225,UV=(optics[1],'FabricUV'),Weave=cloth)
        n = shader('Knit relief',3,code('Knit'),-940,125,UV=uv,Weave=cloth)
        coat(rest,uv,optics,base,n,
             node('Constant',-985,415,r=.47 if name=='Swim' else .39),node('Constant',-1010,565,r=.34))
    elif name=='WaterJet':
        # A thin moving jet only displaces the background by a few pixels.
        set_props(active,blend_mode=u.BlendMode.BLEND_TRANSLUCENT,two_sided=True,
                  translucency_lighting_mode=u.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING,
                  translucency_pass=u.MaterialTranslucencyPass.MTP_AFTER_DOF,
                  refraction_method=u.RefractionMode.RM_INDEX_OF_REFRACTION)
        # UV.x holds the medium per stream and per splash bead, including
        # particles still in flight after changing the selected tool.
        uv = node('TextureCoordinate',-1190,-320)
        pin(shader('Clear liquid tint',3,'return UV.x>4.5?float3(.41,.231,.002):float3(.085,.16,.18);',
                   -411,-420,UV=uv),'BASE_COLOR')
        pin(scalar(.06,-200),'ROUGHNESS')
        pin(scalar(.26,-20),'SPECULAR')
        fresnel = node('Fresnel',-821,165,exponent=3.,base_reflect_fraction=.22)
        pin(shader('Liquid opacity',1,'return UV.x>4.5?lerp(.32,.78,F):F;',-411,153,UV=uv,F=fresnel),'OPACITY')
        pin(shader('Reflected sky on the jet',3,
                   'float3 env = lerp(float3(.16,.21,.26),float3(.74,1.,1.22),smoothstep(-.82,.44,R.z));\n'
                   'float3 glint = float3(.76,.85,.92)*exp(-31.*R.z*R.z);\n'
                   'if (UV.x>4.5) return env*F*.37 + float3(1.15,.64,.003)*(.94-.69*F) + glint*.67;\n'
                   'return env*(.42+F)+glint;',
                   -411,372,R=node('ReflectionVectorWS',-840,480),F=fresnel,UV=uv),'EMISSIVE_COLOR')
        pin(scalar(1.014,650),'REFRACTION')
    elif name=='Spray':
        set_props(active,two_sided=True)
        uv = node('TextureCoordinate',-1340,-260)
        pin(shader('Airborne material',3,
                   'float k=UV.x; return k<.5?float3(.62,.42,.19):k<1.5?float3(.113,.041,.016):k<2.5?float3(.79,.89,.91):k<3.5?float3(.24,.57,.76):float3(.92,.751,.485);',
                   -817,-309,UV=uv),'BASE_COLOR')
        pin(shader('Spray finish',1,'return UV.x<.5?.84:UV.x<1.5?.293:UV.x<2.5?.42:UV.x<3.5?.088:.2;',
                   -742,117,UV=uv),'ROUGHNESS')
        pin(scalar(.36,335),'SPECULAR')
    elif name in mascot:
        color,rough,spec = mascot[name]
        set_props(active,used_with_skeletal_mesh=True)
        if name in ('Plush','Blush'):
            set_props(active,shading_model=u.MaterialShadingModel.MSM_CLOTH,used_with_morph_targets=True)
            uv = node('TextureCoordinate',-1410,-175)
            fiber = shader('Groomed microplush',4,code('Plush'),-1040,-185,
                           UV=uv,Pile=tex('Plush',-1450,70))
            rgb = ','.join(str(c) for c in color)
            pin(shader('Dyed fiber',3,f'return float3({rgb})*Fiber.w;',-622,-371,Fiber=fiber),'BASE_COLOR')
            pin(shader('Pile normal',3,'return Fiber.xyz;',-622,74,Fiber=fiber),'NORMAL')
            pin(shader('Velour roughness',1,f'return {rough}+.095*(.86-Fiber.w);',
                       -622,-129,Fiber=fiber),'ROUGHNESS')
            # UE hides MP_CustomData0 from Python. Cloth's default weight is 1.
            pin(solid(*(c*.155 for c in color),391),'SUBSURFACE_COLOR')
        else:
            pin(solid(*color,-140),'BASE_COLOR')
            pin(scalar(rough,90),'ROUGHNESS')
            if name=='Gleam':
                pin(solid(.51,.48,.42,379),'EMISSIVE_COLOR')
        pin(scalar(spec,215),'SPECULAR')
    elif name in features:
        color,rough,spec = features[name]
        pin(solid(*color,-140),'BASE_COLOR')
        pin(scalar(rough,90),'ROUGHNESS')
        pin(scalar(spec,210),'SPECULAR')
    elif name == 'Shore':
        set_props(active, blend_mode=u.BlendMode.BLEND_MASKED)
        pos = node('WorldPosition',-1450,0)
        sand = tex('Sand',-1450,-270)
        pin(shader('Beach strata',3,code('Shore'),-860,-180,P=pos,Grains=sand),'BASE_COLOR')
        pin(shader('Irregular shoreline',1,code('Shoreline'),-820,240,P=pos),'OPACITY_MASK')
        pin(shader('Grain normals',3,code('SandNormal'),-800,440,P=pos,Grains=sand),'NORMAL')
        pin(scalar(.80,130),'ROUGHNESS')
    elif name == 'Horizon':
        set_props(active, shading_model=u.MaterialShadingModel.MSM_UNLIT,two_sided=True)
        sky = tex('Horizon',-1360,-300)
        ray = node('CameraVectorWS',-1360,10)
        flow = value('Flow',0.,-1360,270)
        pin(shader('Coastal panorama',3,code('Panorama'),-720,-180,Picture=sky,Eye=ray,Seconds=flow),'EMISSIVE_COLOR')
    matlib.recompile_material(active)
    save(active)
    return active


def bikini_surface(slot):
    """UV0 carries all baked channels, UV1 drives motion independently of chart rotation."""
    global active
    label = 'M_Bikini'+slot
    target = bikini_path+'/'+label
    if assets.does_asset_exist(target):
        active = assets.load_asset(target)
        matlib.delete_all_material_expressions(active)
    else:
        active = tools.create_asset(label,bikini_path,u.Material,u.MaterialFactoryNew())
    set_props(active, used_with_skeletal_mesh=True, used_with_mesh_deformer=slot in ('Skin','Swim'),
              two_sided=slot in ('Hair','Swim'))
    uv = node('TextureCoordinate',-2560,-505)
    color_uv = (uv,'')
    if slot in ('Skin','Swim'):
        rest = vertex('PreSkinnedPosition',-800)
        rest_n = vertex('PreSkinnedNormal',-590)
        state = None
        if slot=='Skin':
            set_props(active,shading_model=u.MaterialShadingModel.MSM_PREINTEGRATED_SKIN)
            tracks = node('TextureCoordinate',-2800,-310,coordinate_index=1)
            film = shader('Moving water and damp tracks',4,code('Moisture'),-2440,-100,extra={'Bead':4},
                          UV=tracks,Amount=value('Wetness',.52,-2800,-160),Seconds=value('Flow',0.,-2800,15))
            state = shader('Rotate flow into the atlas tangent frame',4,code('AtlasFlow'),-2050,-170,extra={'Bead':4},
                           Rest=rest,UV=uv,Tracks=tracks,Film=film,Cap=(film,'Bead'))
        optics = water(rest,rest_n,uv,state)
        # Bound the refracted lookup to the bake dilation at an island edge.
        color_uv = (shader('Lens displacement in padded atlas',2,
                    'return UV+clamp(Under-UV,-.00085,.00085);',-1780,-1060,
                    UV=uv,Under=(optics[1],'FabricUV')),'')

    def sample(channel, sampler, coords, height):
        obj = node('TextureSample',-1520,height,texture=textures['Bikini'+channel],
                   sampler_type=getattr(u.MaterialSamplerType,'SAMPLERTYPE_'+sampler))
        link(coords[0],obj,'',coords[1])
        return obj

    diffuse = sample('BaseColor','COLOR',color_uv,-1150)
    normal = sample('Normal','NORMAL',(uv,''),-382)
    orm = sample('ORM','MASKS',(uv,''),-775)
    pin(shader('Ambient occlusion',1,'return ORM.r;',-349,-1170,ORM=orm),'AMBIENT_OCCLUSION')
    pin(shader('Metallic',1,'return ORM.b;',-349,-958,ORM=orm),'METALLIC')
    if slot=='Skin':
        micro = node('TextureObject',-1800,405,texture=textures['MicroHeight'],
                     sampler_type=u.MaterialSamplerType.SAMPLERTYPE_MASKS)
        pores = shader('Projected pores',4,code('SkinProjection'),-1270,352,
                       Rest=rest,RestN=rest_n,UV=uv,HeightMap=micro,
                       PoreScale=value('PoreStrength',1.,-1780,693),Bed=optics[1])
        dry = shader('Combine transferred shape and fine relief',3,
                     'return normalize(float3(.75*Shape.xy/max(.35,Shape.z)+Pores.xy/max(.35,Pores.z),1.));',
                     -956,322,Shape=normal,Pores=pores)
        color = shader('Skin projection over the color bake',3,code('BikiniSkin'),-960,-1125,
                       Base=diffuse,Rest=rest,RestN=rest_n,Bed=optics[1],Film=state,
                       Dermis=tex('BikiniDermis',-1510,-1500),Blend=value('DermisStrength',1.,-1180,-1445),
                       WetDarkening=value('WetDarkening',1.,-1180,-1275))
        n = shader('Surface normal under water',3,code('Relief'),-690,420,Film=state,DryNormal=dry)
        r = shader('Skin under the film',1,
                   'float dry=clamp(Pores.w+.52*(ORM.g-.739),.34,.74); return lerp(lerp(dry,.215,Film.z),.29,Film.w);',
                   -785,35,Film=state,Pores=pores,ORM=orm)
        s = shader('Dielectric specular',1,'return lerp(lerp(.34,.30,Film.z),.07,Film.w);',-780,-214,Film=state)
        layer = coat(rest,uv,optics,color,n,r,s)
        pin(shader('Warm scattering',3,
                   'return float3(.286,.099,.054)*(1.-.14*Film.z)*(1.-(abs(Coat.z-3.)<.5?.06:.84)*Coat.x);',
                   -755,720,Film=state,Coat=layer),'SUBSURFACE_COLOR')
        pin(scalar(.86,860),'OPACITY')
    elif slot=='Swim':
        weave = tex('Weave',-1275,421)
        cloth = shader('Knit scale',2,'return UV*3.6;',-1300,175,UV=uv)
        knit = shader('Micro knit',3,code('Knit'),-1060,317,UV=cloth,Weave=weave)
        n = shader('Fabric folds and knit',3,
                   'return normalize(float3(Shape.xy/max(.4,Shape.z)+.55*Knit.xy,1.));',
                   -800,326,Shape=normal,Knit=knit)
        r = shader('Tricot roughness',1,'return clamp(ORM.g-.245,.32,.73);',-802,34,ORM=orm)
        coat(rest,uv,optics,diffuse,n,r,node('Constant',-797,-260,r=.34))
    else:
        pin(diffuse,'BASE_COLOR')
        pin(normal,'NORMAL')
        target_roughness = {'Hair':.43,'Eyes':.21,'Mouth':.39}[slot]
        pin(shader('Finish',1,'return clamp('+str(target_roughness)+'+.45*(ORM.g-.74),.14,.76);',
                   -598,-61,ORM=orm),'ROUGHNESS')
        pin(scalar(.4 if slot=='Eyes' else .32,140),'SPECULAR')
    matlib.recompile_material(active)
    save(active)
    return active


def bikini_materials(import_maps=False):
    """A clean checkout can regenerate all shaders from the saved UE textures."""
    settings = u.TextureCompressionSettings
    for key in ('MicroHeight','Weave','Horizon'):
        textures[key] = assets.load_asset(texture_path+'/T_'+key)
    for key in ('BaseColor','Normal','ORM','Dermis'):
        name = 'T_Bikini'+key
        path = bikini_work/('Source/T_BikiniDermis.png' if key=='Dermis' else 'Bake/'+key+'.png')
        if import_maps and (key!='Dermis' or path.is_file()):
            obj = upload(path,bikini_path,name)
            compression = {'Normal':settings.TC_NORMALMAP,'ORM':settings.TC_MASKS}.get(key,settings.TC_BC7)
            set_props(obj, compression_settings=compression, flip_green_channel=key=='Normal',
                      srgb=key in ('BaseColor','Dermis'), never_stream=True,
                      power_of_two_mode=u.TexturePowerOfTwoSetting.STRETCH_TO_POWER_OF_TWO)
            save(obj)
        else:
            obj = assets.load_asset(bikini_path+'/'+name)
        if not obj:
            raise RuntimeError('Missing '+name)
        textures['Bikini'+key] = obj
    return {name:bikini_surface(name) for name in bikini_slots}


def bake_bikini():
    global materials
    required = ['Rig/Figure.fbx','Rig/Guide.fbx','Bake/BaseColor.png','Bake/Normal.png','Bake/ORM.png']
    if not assets.does_asset_exist(bikini_path+'/T_BikiniDermis'):
        required.append('Source/T_BikiniDermis.png')
    missing = [filename for filename in required if not (bikini_work/filename).is_file()]
    if missing:
        raise RuntimeError('Missing local inputs in Saved/Bikini: '+', '.join(missing))
    rig = assets.load_asset(figure_path+'/SK_Figure').get_editor_property('skeleton')
    materials = bikini_materials(True)
    mesh('Figure',rig,atlas=True)
    mesh('Guide',rig,atlas=True)
    validate_rig(False)
    level = base+'/Beach'
    world = u.EditorLoadingAndSavingUtils.load_map(level)
    stages = [a for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()
              if isinstance(a,u.CoastStage)]
    if len(stages)!=1 or not stages[0].assemble():
        raise RuntimeError('Cannot assemble Beach')
    for part, expected in [('figure','SK_Bikini'),('guide','SK_BikiniGuide')]:
        if stages[0].get_editor_property(part).get_skeletal_mesh_asset().get_name()!=expected:
            raise RuntimeError('Unexpected '+part+' on Beach')
    if not u.EditorLoadingAndSavingUtils.save_map(world,level):
        raise RuntimeError('Cannot save Beach')
    u.log('COAST_CONTENT_SAVED bikini')


def bake():
    global textures, materials
    meshes_only = 'CoastMeshesOnly' in u.SystemLibrary.get_command_line()
    if meshes_only:
        materials = {name:assets.load_asset(surface_path+'/M_'+name)
                     for name in (*body_slots,*mascot)}
        if not all(materials.values()):
            raise RuntimeError('Missing stage materials')
        rig = mesh('Figure')
        mesh('Guide',rig)
        mesh('Rabbit',rig)
        validate_rig(False)
        return
    follower_only = 'CoastFollowerOnly' in u.SystemLibrary.get_command_line()
    rabbit_only = 'CoastRabbitOnly' in u.SystemLibrary.get_command_line()
    textures = {}
    if 'CoastBikiniOnly' in u.SystemLibrary.get_command_line():
        bake_bikini()
        return
    has_atlas = assets.does_asset_exist(bikini_path+'/SK_Bikini')
    if 'CoastHorizonOnly' in u.SystemLibrary.get_command_line():
        textures['Horizon'] = assets.load_asset(texture_path+'/T_Horizon')
        if not textures['Horizon']:
            raise RuntimeError('Missing panorama texture')
        surface('Horizon')
        u.log('COAST_CONTENT_SAVED horizon')
        return
    water_only = 'CoastWaterOnly' in u.SystemLibrary.get_command_line()
    if water_only or 'CoastSprayOnly' in u.SystemLibrary.get_command_line():
        textures = {key:assets.load_asset(texture_path+'/T_'+key) for key in ('Dermis','MicroHeight','Weave','Horizon')}
        materials = {key:surface(key) for key in ('Skin','Swim','Trim','WaterJet')}
        if has_atlas:
            bikini_materials()
        if water_only:
            u.log('COAST_CONTENT_SAVED water')
            return
        materials['Spray'] = surface('Spray')
        follower = assets.load_asset(figure_path+'/SK_Guide')
        u.SkeletalMeshEditorSubsystem.set_allow_cpu_access(follower,True)
        save(follower)
        if not u.CoastAuthor.save_controls():
            raise RuntimeError('Could not save the material selection controls')
        u.log('COAST_CONTENT_SAVED spray')
        return
    keys = ('Dermis','MicroHeight','Horizon') if follower_only else ('Dermis','MicroHeight','Weave','Sand','Horizon','Plush')
    if rabbit_only:
        keys = ('Plush',)
    for key in keys:
        name = 'T_'+key
        tex_obj = upload(root/'Art'/'Surfaces'/(name+'.png'),texture_path,name)
        masks = key == 'MicroHeight'
        compression = u.TextureCompressionSettings.TC_MASKS if masks else u.TextureCompressionSettings.TC_DEFAULT
        set_props(tex_obj, compression_settings=compression, srgb=not masks, never_stream=True,
                  power_of_two_mode=u.TexturePowerOfTwoSetting.STRETCH_TO_POWER_OF_TWO)
        save(tex_obj)
        textures[key] = tex_obj
    if follower_only or rabbit_only:
        rig = assets.load_asset(figure_path+'/SK_Figure').get_editor_property('skeleton')
        if rabbit_only:
            materials = {key:surface(key) for key in mascot}
            mesh('Rabbit',rig)
        else:
            materials = {key:surface(key) for key in ('Skin',*features)}
            materials.update({key:assets.load_asset(surface_path+'/M_'+key) for key in ('Swim','Trim')})
            mesh('Guide',rig)
        validate_rig(False)
        # Refresh the saved stage's old single override, preserving unrelated level edits.
        level = base+'/Beach'
        world = u.EditorLoadingAndSavingUtils.load_map(level)
        stages = [a for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()
                  if isinstance(a,u.CoastStage)]
        if len(stages)!=1 or not stages[0].assemble() or not u.EditorLoadingAndSavingUtils.save_map(world,level):
            raise RuntimeError('Could not update the follower on Beach')
        return
    materials = {key:surface(key) for key in (*body_slots,*mascot,'Shore','Horizon','Spray','WaterJet')}
    if has_atlas:
        bikini_materials()
    report['materials'] = [m.get_path_name() for m in materials.values()]
    if 'CoastMaterialsOnly' in u.SystemLibrary.get_command_line():
        u.log('COAST_CONTENT_SAVED materials')
        return
    if not u.CoastAuthor.save_controls():
        raise RuntimeError('Widget Blueprint generation failed')
    rig = mesh('Figure')
    mesh('Guide',rig)
    mesh('Rabbit',rig)
    validate_rig(True)


def validate_rig(save_map):
    level = base+'/Beach'
    world = u.EditorLoadingAndSavingUtils.new_blank_map(False)
    if not world:
        raise RuntimeError('Could not create stage world')
    actor = u.get_editor_subsystem(u.EditorActorSubsystem).spawn_actor_from_class(u.CoastStage,u.Vector(0,0,0))
    if not actor or not actor.assemble():
        raise RuntimeError('Stage assembly failed')
    actor.set_actor_label('Tideline  /  Motion study')
    body = actor.get_editor_property('figure')
    bones = ['root','pelvis','spine','thigh_l','calf_l','foot_l','thigh_r','calf_r','foot_r']
    coords = {}
    for b in bones:
        assert body.get_bone_index(b) >= 0, b
        p = body.get_socket_location(b)
        coords[b] = [round(float(k),4) for k in (p.x,p.y,p.z)]
    report['bones'] = coords
    u.log('Coast bones '+str(coords))
    reference = json.loads((root/'Art'/'Figure'/'Validation.json').read_text(encoding='utf8'))
    for name, pos in coords.items():
        x,y,z = reference['bone_heads_cm'][name]
        if max(abs(a-b) for a,b in zip(pos,(x,-y,z))) > .01:
            raise RuntimeError(f'Unexpected FBX pose for {name} at {pos}')
    if save_map and not u.EditorLoadingAndSavingUtils.save_map(world,level):
        raise RuntimeError('Beach map not saved')
    if save_map:
        report['map'] = level
    result = root/'Saved'/'Authored.json'
    previous = json.loads(result.read_text(encoding='utf8')) if not save_map and result.exists() else {}
    result.write_text(json.dumps({**previous,**report},indent=2),encoding='utf8')
    u.log('COAST_CONTENT_SAVED '+(level if save_map else 'meshes'))


bake()
