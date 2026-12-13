"""Compose immutable source USD with application-owned camera and scan layers."""
from core import bim_metadata,scene_path
from pathlib import Path
import colorsys,hashlib
import numpy as np
from pxr import Usd,UsdGeom,UsdLux,UsdShade,Sdf,Gf,Vt
from core import read,LOCAL
from native.variants import compose_variants,category
from native.materials import assign

def colour(value):
    h=int(hashlib.sha256(value.encode()).hexdigest()[:6],16)/0xffffff
    return colorsys.hsv_to_rgb(h,.65,.9)

def points(stage,path,xyz,rgb,width=.025):
    p=UsdGeom.Points.Define(stage,path)
    p.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(np.ascontiguousarray(xyz,dtype='float32')))
    p.CreateWidthsAttr([width]);p.SetWidthsInterpolation('constant')
    p.CreateDisplayColorAttr([Gf.Vec3f(*rgb)])
    UsdGeom.PrimvarsAPI(p).GetPrimvar('displayColor').SetInterpolation('constant')
    UsdShade.MaterialBindingAPI.Apply(p.GetPrim()).Bind(UsdShade.Material(stage.GetPrimAtPath('/Workbench/Returns')))
    return p.GetPrim()

def compose(folder,options,path,camera_matrix,width=1280,height=720):
    meta=bim_metadata(folder);source=Usd.Stage.Open(str(scene_path(folder)))
    stage=Usd.Stage.CreateNew(str(path));variant_info=compose_variants(folder,meta,stage,options)
    source=stage
    visual_info=assign(stage,meta,options.get('materials','source')=='library')
    UsdGeom.SetStageMetersPerUnit(stage,1);UsdGeom.SetStageUpAxis(stage,'Z')
    bounds={};cache=UsdGeom.BBoxCache(Usd.TimeCode.Default(),['default','render','proxy'])
    for guid,row in meta['elements'].items():
        prim=source.GetPrimAtPath(row.get('usd_prim','')) if row.get('usd_prim') else None
        if prim and prim.IsA(UsdGeom.Imageable):
            box=cache.ComputeWorldBound(prim).ComputeAlignedRange()
            if not box.IsEmpty():bounds[guid]=[list(box.GetMin()),list(box.GetMax())]
    identity={r['usd_prim']:g for g,r in meta['elements'].items() if r.get('usd_prim') and stage.GetPrimAtPath(r['usd_prim'])}
    # Selection groups are per-renderable prim; IFC identities usually sit on
    # ancestor Xforms. Resolve each mesh to its nearest IFC owner for colouring.
    owners=dict(identity)
    for prim in stage.Traverse():
        if not prim.IsA(UsdGeom.Mesh):continue
        path=prim.GetPath();parent=path
        while parent!=Sdf.Path.absoluteRootPath:
            guid=owners.get(str(parent))
            if guid:
                identity[str(path)]=guid;break
            parent=parent.GetParentPath()
    from native_ifc import hide_nonphysical_geometry
    hide_nonphysical_geometry(stage,meta)
    hidden_ids=set(options.get('hidden_guids',[]));categories=set(options.get('hidden_categories',[]))
    for guid,row in meta['elements'].items():
        kind=str(row.get('attributes',{}).get('PredefinedType','')).upper();cls=row['ifc_class']
        category='ceilings' if cls=='IfcCovering' and kind=='CEILING' else 'roofs' if cls=='IfcRoof' or (cls=='IfcSlab' and kind=='ROOF') else 'walls' if cls in ['IfcWall','IfcWallStandardCase','IfcCurtainWall'] else None
        if category in categories:hidden_ids.add(guid)
    hidden=options['mode'] in ['cloud','coverage']
    if hidden:
        for prim in source.GetPseudoRoot().GetChildren():
            if prim.GetName() not in ('Workbench','Render') and prim.IsA(UsdGeom.Imageable):UsdGeom.Imageable(stage.OverridePrim(str(prim.GetPath()))).CreateVisibilityAttr('invisible')
    else:
        for guid in hidden_ids:
            row=meta['elements'].get(guid,{})
            if row.get('usd_prim'):UsdGeom.Imageable(stage.OverridePrim(row['usd_prim'])).CreateVisibilityAttr('invisible')
    cam=UsdGeom.Camera.Define(stage,'/Workbench/Camera');cam.AddTransformOp().Set(Gf.Matrix4d(np.asarray(camera_matrix,dtype=float)))
    cam.CreateFocalLengthAttr(28);cam.CreateHorizontalApertureAttr(36);cam.CreateVerticalApertureAttr(36*height/width);cam.CreateClippingRangeAttr(Gf.Vec2f(.03,2000))
    cam.GetPrim().SetMetadata('apiSchemas',Sdf.TokenListOp.Create(prependedItems=['OmniRtxCameraAutoExposureAPI_1']))
    cam.GetPrim().CreateAttribute('omni:rtx:autoExposure:enabled',Sdf.ValueTypeNames.Bool).Set(True)
    # Inspection light follows the viewing camera; source/sensor scene is unchanged.
    lamp=UsdLux.SphereLight.Define(stage,'/Workbench/Camera/InspectionLight');lamp.CreateRadiusAttr(0);lamp.CreateTreatAsPointAttr(True);lamp.CreateIntensityAttr(20000);lamp.CreateNormalizeAttr(True)
    dome=UsdLux.DomeLight.Define(stage,'/Workbench/Lighting/Sky');dome.CreateIntensityAttr(0 if hidden else 600);dome.CreateColorAttr(Gf.Vec3f(.85,.9,1.))
    sky_asset=Path(LOCAL.get('visual_sky_asset',''))
    if sky_asset.is_file():
        dome.GetPrim().GetReferences().AddReference(str(sky_asset),'/World/DomeLight')
        dome.GetPrim().GetAttribute('xformOp:rotateZYX').Set(Gf.Vec3f(0,0,0)) # Adapt the sample's Y-up sky to this Z-up stage.
        sky_mat=UsdShade.Material.Define(stage,'/Workbench/Lighting/SkyMaterial');sky_mat.GetPrim().GetReferences().AddReference(str(sky_asset),'/World/Looks/SkyMaterial');UsdShade.MaterialBindingAPI.Apply(dome.GetPrim()).Bind(sky_mat)
        dome.CreateIntensityAttr(1);dome.CreateColorAttr(Gf.Vec3f(1))
        sh=stage.OverridePrim('/Workbench/Lighting/SkyMaterial/Shader')
        for key,value in [('SunPositionFromTOD',False),('RotateNorth',False)]:sh.CreateAttribute('inputs:'+key,Sdf.ValueTypeNames.Bool).Set(value)
        for key,value in [('Elevation',40.),('Azimuth',130.),('sun_disk_intensity',0.),('sun_glow_intensity',0.)]:sh.CreateAttribute('inputs:'+key,Sdf.ValueTypeNames.Float).Set(value)
    sun=UsdLux.DistantLight.Define(stage,'/Workbench/Lighting/Sun');sun.CreateIntensityAttr(0 if hidden else 1700);sun.CreateAngleAttr(1.5);sun.AddRotateXYZOp().Set(Gf.Vec3f(25,-30,-25))
    product=stage.DefinePrim('/Render/View','RenderProduct');product.CreateRelationship('camera').SetTargets([cam.GetPath()])
    for key,typ,val in [('resolution',Sdf.ValueTypeNames.Int2,Gf.Vec2i(width,height)),('deviceIds',Sdf.ValueTypeNames.UIntArray,[0]),('omni:rtx:rendermode',Sdf.ValueTypeNames.Token,'RealTimePathTracing'),('omni:rtx:rtpt:maxBounces',Sdf.ValueTypeNames.UInt,4),('productType',Sdf.ValueTypeNames.Token,'raster')]:product.CreateAttribute(key,typ).Set(val)
    product.CreateAttribute('omni:rtx:lights:visibilityOverride',Sdf.ValueTypeNames.Token).Set('forceInvisible')
    product.CreateAttribute('omni:rtx:debugMaterialType',Sdf.ValueTypeNames.Token).Set('WhiteMode' if options.get('white_mode') and options['mode'] not in ['cloud','coverage'] else 'Normal')
    var=stage.DefinePrim('/Render/View/LdrColor','RenderVar')
    for key,val in [('sourceName','LdrColor'),('sourceType','raw'),('dataType','color4f')]:var.CreateAttribute(key,Sdf.ValueTypeNames.String if key=='sourceName' else Sdf.ValueTypeNames.Token).Set(val)
    product.CreateRelationship('orderedVars').SetTargets([var.GetPath()])
    material=UsdShade.Material.Define(stage,'/Workbench/Returns');reader=UsdShade.Shader.Define(stage,'/Workbench/Returns/Color');reader.CreateIdAttr('UsdPrimvarReader_float3');reader.CreateInput('varname',Sdf.ValueTypeNames.Token).Set('displayColor');reader.CreateOutput('result',Sdf.ValueTypeNames.Float3)
    shader=UsdShade.Shader.Define(stage,'/Workbench/Returns/Surface');shader.CreateIdAttr('UsdPreviewSurface');shader.CreateInput('diffuseColor',Sdf.ValueTypeNames.Color3f).Set((0,0,0));shader.CreateInput('emissiveColor',Sdf.ValueTypeNames.Color3f).ConnectToSource(reader.ConnectableAPI(),'result');shader.CreateOutput('surface',Sdf.ValueTypeNames.Token);material.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(),'surface')
    for group in ['Scan','Coverage','Stations']:UsdGeom.Xform.Define(stage,'/Workbench/'+group)
    preview=0;run=None;stationmap={};plan=read(folder/'plan.json') if (folder/'plan.json').exists() else None
    if options.get('run'):run=read(folder/'view'/options['run']/'run.json')
    stations=(run or plan or {}).get('stations',[])
    if (options.get('preload') or options['mode'] in ['cloud','overlay']) and run:
        labels=read(folder/'view'/options['run']/'labels.json');chunks=[]
        selected=[s for s in stations if options['station']=='all' or s['id']==options['station']]
        budget=max(1,400000//max(1,len(selected)))
        for station in selected:
            a=np.fromfile(folder/'view'/options['run']/station['file'],dtype='<f4').reshape(-1,4);a=a[::max(1,int(np.ceil(len(a)/budget)))];chunks.append(a)
        if chunks:
            cloud=np.concatenate(chunks);preview=len(cloud)
            for index in np.unique(cloud[:,3].astype(int)):
                label=labels[index];guid=label.get('ifc_guid')
                if guid in hidden_ids:preview-=int(np.sum(cloud[:,3]==index));continue
                path_='/Workbench/Scan/E_'+str(index)
                prim=points(stage,path_,cloud[cloud[:,3]==index,:3],colour(label.get('ifc_class') or label.get('name') or str(index)),options.get('point_width',.025))
                if guid:
                    identity[path_]=guid;prim.CreateAttribute('userProperties:IFC_GlobalId',Sdf.ValueTypeNames.String).Set(guid)
                    prim.CreateAttribute('userProperties:source_revision',Sdf.ValueTypeNames.String).Set(meta['source_ifc_sha256'])
    cloud_preview=preview;coverage_preview=0
    if options.get('preload') or options['mode']=='coverage':
        file=folder/'view'/options['run']/'coverage.bin' if run else folder/'view/coverage-plan.bin'
        if file.exists():
            a=np.fromfile(file,dtype='<f4').reshape(-1,4);coverage_preview=len(a);preview=len(a)
            for code,rgb in [(0,(.22,.3,.45)),(1,(1.,.18,.03)),(2,(.1,.85,.45))]:points(stage,'/Workbench/Coverage/C'+str(code),a[a[:,3]==code,:3],rgb,.045)
    if options['mode'] in ('geometry','overlay'):
        boxes=[b for g,b in bounds.items() if meta['elements'].get(g,{}).get('ifc_class') in ('IfcWall','IfcWallStandardCase','IfcCurtainWall','IfcRoof')]
        blo=np.min(np.array(boxes)[:,0,:],axis=0) if boxes else None; bhi=np.max(np.array(boxes)[:,1,:],axis=0) if boxes else None
        chosen=[]
        for s in (plan or {}).get('stations',[]):
            if 'floor-supported' not in s.get('group',''):continue
            pos=np.array(s['position_m'],dtype=float)+[0,0,.7]
            if blo is None or np.any(pos[:2]<=blo[:2]+.5) or np.any(pos[:2]>=bhi[:2]-.5):continue
            if any(np.linalg.norm(pos-q)<3 for q in chosen):continue
            chosen.append(pos);light=UsdLux.SphereLight.Define(stage,'/Workbench/Lighting/Interior'+str(len(chosen)));light.CreateRadiusAttr(0);light.CreateTreatAsPointAttr(True);light.CreateNormalizeAttr(True);light.CreateIntensityAttr(15000);light.AddTranslateOp().Set(Gf.Vec3d(*pos))
    if options.get('preload') or options.get('show_stations'):
        for i,s in enumerate(stations):
            if not s.get('position_m'):continue
            path_='/Workbench/Stations/S'+str(i);sphere=UsdGeom.Sphere.Define(stage,path_);sphere.CreateRadiusAttr(.13);sphere.AddTranslateOp().Set(Gf.Vec3d(*s['position_m']));sphere.CreateDisplayColorAttr([(1.,.35,.06)]);stationmap[path_]=s['id']
    roots=[str(p.GetPath()) for p in stage.GetPseudoRoot().GetChildren() if p.GetName() not in ('Workbench','Render') and p.IsA(UsdGeom.Imageable)]
    if options.get('preload'):
        for group in ['Scan','Coverage','Stations']:UsdGeom.Imageable(stage.GetPrimAtPath('/Workbench/'+group)).CreateVisibilityAttr('invisible')
    # Runtime needs identity/class/path only; full IFC properties remain available through the metadata API.
    meta={**meta,'elements':{g:{k:r[k] for k in ('usd_prim','ifc_class','name') if k in r}|{'attributes':{'PredefinedType':r.get('attributes',{}).get('PredefinedType')}} for g,r in meta['elements'].items()}}
    visual_info={k:v for k,v in visual_info.items() if k!='assignments'}
    stage.GetRootLayer().Save()
    return dict(cloud_preview=cloud_preview,coverage_preview=coverage_preview,geometry_roots=roots,bounds=bounds,identity=identity,stations=stationmap,preview_points=preview,source_revision=meta['source_ifc_sha256'],meta=meta,visual_materials=visual_info,**variant_info)

def presentation(request):
    """Small presentation layer; retain heavy metadata in the viewer process."""
    options=request['options'];base=request['base_view']
    stage=Usd.Stage.CreateNew(request['path']);stage.GetRootLayer().subLayerPaths=[base['path']]
    UsdGeom.SetStageMetersPerUnit(stage,1);UsdGeom.SetStageUpAxis(stage,'Z')
    for path in base['hidden_paths']:
        UsdGeom.Imageable(stage.OverridePrim(path)).CreateVisibilityAttr('invisible')
    stage.GetPrimAtPath('/Render/View').GetAttribute('omni:rtx:debugMaterialType').Set('WhiteMode' if options.get('white_mode') else 'Normal')
    from native.variants import preset_name
    stage.GetRootLayer().Save();return dict(visibility_variant=preset_name(options.get('hidden_categories',[])))

if __name__=='__main__':
    import sys
    from core import write
    request=read(sys.argv[1]);result=presentation(request) if request.get('base_view') else compose(Path(request['folder']),request['options'],Path(request['path']),request['camera_matrix']);write(sys.argv[2],result)
