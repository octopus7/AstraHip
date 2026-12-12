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


def set_props(obj, **props):
    for key, value in props.items():
        obj.set_editor_property(key, value)
    return obj


def save(obj):
    if not obj or not assets.save_loaded_asset(obj, only_if_is_dirty=False):
        raise RuntimeError('Could not save ' + str(obj))


def upload(path, folder, name, options=None):
    target = folder + '/' + name
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    old = assets.load_asset(target) if assets.does_asset_exist(target) else None
    if old and assets.get_metadata_tag(old, 'CoastSource') == sha:
        if not options or old.get_editor_property("skeleton"):
            return old
    task = set_props(u.AssetImportTask(), automated=True, filename=str(path),
                     destination_path=folder, destination_name=name, replace_existing=True,
                     replace_existing_settings=True, save=False)
    if options:
        set_props(task, options=options, factory=u.FbxFactory())
    tools.import_asset_tasks([task])
    obj = assets.load_asset(target)
    if not obj:
        raise RuntimeError('Import failed ' + target + ' ' + str(task.get_editor_property('imported_object_paths')))
    assets.set_metadata_tag(obj, 'CoastSource', sha)
    return obj


def mesh(name, skeleton=None):
    opts = set_props(u.FbxImportUI(), automated_import_should_detect_type=False,
                     mesh_type_to_import=u.FBXImportType.FBXIT_SKELETAL_MESH,
                     import_as_skeletal=True, import_mesh=True, import_materials=False, import_textures=False,
                     import_animations=False, create_physics_asset=False)
    if skeleton:
        set_props(opts, skeleton=skeleton)
    data = opts.get_editor_property('skeletal_mesh_import_data')
    set_props(data, convert_scene=False, convert_scene_unit=False, force_front_x_axis=False,
              import_meshes_in_bone_hierarchy=True, import_morph_targets=False,
              normal_import_method=u.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS,
              update_skeleton_reference_pose=skeleton is None, use_t0_as_ref_pose=False)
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
        u.log(f'{name} slot {label}/{imported} was {slot.get_editor_property("material_interface")}')
        if imported in materials:
            label = imported
        names.append(label)
        if label not in materials:
            raise RuntimeError(f'Unexpected material {label} on {name}, imported {imported}')
        assigned.append(set_props(slot.copy(),material_interface=materials[label],material_slot_name=label))
    assert set(names) == (set(body_slots) if skeleton else {'Skin', 'Swim', 'Trim'}), names
    set_props(sk, materials=assigned)
    assert all(slot.get_editor_property('material_interface')==materials[str(slot.get_editor_property('material_slot_name'))]
               for slot in sk.get_editor_property('materials'))
    if not skeleton:
        u.SkeletalMeshEditorSubsystem.set_allow_cpu_access(sk, True)
        save(shared)
    save(sk)
    report[name] = dict(mesh=sk.get_path_name(), skeleton=shared.get_path_name(), slots=names)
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


def shader(label, width, code, x, y, **ports):
    ins = [set_props(u.CustomInput(), input_name=k) for k in ports]
    out = getattr(u.CustomMaterialOutputType,'CMOT_FLOAT'+str(width))
    n = node('Custom', x, y, description=label, inputs=ins, output_type=out, code=code)
    for key, source in ports.items():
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
        def vertex(kind, y):
            expr = node(kind,-2210,y)
            interp = node('VertexInterpolator',-1940,y)
            link(expr,interp)
            return interp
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
        state = shader('Moving water and damp tracks',4,code('Moisture'),-1630,-182,
                       UV=uv,Amount=wet,Seconds=flow)
        dry = shader('Rest space microstructure',4,code('SkinProjection'),-1190,390,
                     Rest=rest,RestN=rest_n,UV=uv,HeightMap=micro,PoreScale=pore)
        pin(shader('Projected skin albedo and absorption',3,code('Complexion'),-829,-843,
                   Rest=rest,RestN=rest_n,AlbedoMap=albedo,Film=state,WetDarkening=depth),'BASE_COLOR')
        pin(shader('Surface normal under water',3,code('Relief'),-625,363,Film=state,DryNormal=dry),'NORMAL')
        pin(shader('Skin to film to drop',1,'return lerp(lerp(Dry.w,.215,Film.z),.098,Film.w);',
                   -557,24,Film=state,Dry=dry),'ROUGHNESS')
        pin(shader('Dielectric specular',1,'return lerp(lerp(.34,.30,Film.z),.26,Film.w);',
                   -813,-205,Film=state),'SPECULAR')
        pin(shader('Warm scattering',3,'return float3(.286,.099,.054)*(1.-.26*Film.z);',
                   -838,689,Film=state),'SUBSURFACE_COLOR')
        pin(scalar(.86,866),'OPACITY')
        pin(scalar(0.,-398),'METALLIC')
    elif name in ('Swim','Trim'):
        uv = node('TextureCoordinate',-1350,-210)
        cloth = tex('Weave',-1350,70)
        shade = 'float3(.016,.115,.134)' if name=='Swim' else 'float3(.39,.74,.64)'
        pin(shader('Dyed tricot',3,code('Cloth').replace('DYE_COLOR',shade),-600,-225,UV=uv,Weave=cloth),'BASE_COLOR')
        pin(shader('Knit relief',3,code('Knit'),-600,125,UV=uv,Weave=cloth),'NORMAL')
        pin(scalar(.47 if name=='Swim' else .39,0),'ROUGHNESS')
        pin(scalar(.34,330),'SPECULAR')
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


def bake():
    global textures, materials
    meshes_only = 'CoastMeshesOnly' in u.SystemLibrary.get_command_line()
    if meshes_only:
        materials = {name:assets.load_asset(surface_path+'/M_'+name)
                     for name in body_slots}
        if not all(materials.values()):
            raise RuntimeError('Missing stage materials')
        rig = mesh('Figure')
        mesh('Guide',rig)
        validate_rig(False)
        return
    follower_only = 'CoastFollowerOnly' in u.SystemLibrary.get_command_line()
    textures = {}
    keys = ('Dermis','MicroHeight') if follower_only else ('Dermis','MicroHeight','Weave','Sand','Horizon')
    for key in keys:
        name = 'T_'+key
        tex_obj = upload(root/'Art'/'Surfaces'/(name+'.png'),texture_path,name)
        masks = key == 'MicroHeight'
        compression = u.TextureCompressionSettings.TC_MASKS if masks else u.TextureCompressionSettings.TC_DEFAULT
        set_props(tex_obj, compression_settings=compression, srgb=not masks, never_stream=True,
                  power_of_two_mode=u.TexturePowerOfTwoSetting.STRETCH_TO_POWER_OF_TWO)
        save(tex_obj)
        textures[key] = tex_obj
    if follower_only:
        materials = {key:surface(key) for key in ('Skin',*features)}
        materials.update({key:assets.load_asset(surface_path+'/M_'+key) for key in ('Swim','Trim')})
        rig = assets.load_asset(figure_path+'/SK_Figure').get_editor_property('skeleton')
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
    materials = {key:surface(key) for key in (*body_slots,'Shore','Horizon')}
    report['materials'] = [m.get_path_name() for m in materials.values()]
    if 'CoastMaterialsOnly' in u.SystemLibrary.get_command_line():
        u.log('COAST_CONTENT_SAVED materials')
        return
    if not u.CoastAuthor.save_controls():
        raise RuntimeError('Widget Blueprint generation failed')
    rig = mesh('Figure')
    mesh('Guide',rig)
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
