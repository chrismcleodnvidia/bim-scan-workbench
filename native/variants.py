"""Non-destructive USD presentation variants, following the Labs presenter pattern.

Source: NVIDIA-Omniverse/omniverse-labs, ovrtx_dev_variant_presenter
(scan/variants.py and render/composer.py). No dependency on its application server.
"""
import hashlib,itertools
from core import bim_metadata,scene_path
from pathlib import Path
from pxr import Usd,UsdGeom,Sdf
from core import read,digest

CATEGORIES=('ceilings','roofs','walls')
PRESETS={'All':(), 'NoCeilings':('ceilings',), 'NoRoofs':('roofs',),
         'NoWalls':('walls',), 'OpenTop':('ceilings','roofs'),
         'NoCeilingsOrWalls':('ceilings','walls'), 'NoRoofsOrWalls':('roofs','walls'),
         'Structure':CATEGORIES}

def category(row):
    kind=str(row.get('attributes',{}).get('PredefinedType','')).upper();cls=row['ifc_class']
    if cls=='IfcCovering' and kind=='CEILING':return 'ceilings'
    if cls=='IfcRoof' or cls=='IfcSlab' and kind=='ROOF':return 'roofs'
    if cls in ('IfcWall','IfcWallStandardCase','IfcCurtainWall'):return 'walls'

def preset_name(categories):
    return next(name for name,items in PRESETS.items() if set(items)==set(categories))

def ensure_presets(folder,meta):
    """Author only visibility variants. The retained geometry is a weaker sublayer."""
    path=folder/'model/view-presets.usda';source=scene_path(folder)
    signature=digest(source)
    if path.exists():
        old=Sdf.Layer.FindOrOpen(str(path))
        if old.customLayerData.get('source_geometry_sha256')==signature:return path
    root=Sdf.Layer.CreateAnonymous('.usda');root.subLayerPaths=[str(source.resolve())]
    stage=Usd.Stage.Open(root);prim=stage.GetDefaultPrim()
    if not prim:
        candidates=[p for p in stage.GetPseudoRoot().GetChildren() if p.IsA(UsdGeom.Xformable)]
        if len(candidates)!=1:raise ValueError('Visibility presets require one building root')
        prim=candidates[0]
    # Namespaced set avoids collision with customer-authored design variants.
    variants=prim.GetVariantSets().AddVariantSet('workbenchVisibility')
    for name,hidden in PRESETS.items():
        variants.AddVariant(name);variants.SetVariantSelection(name)
        with variants.GetVariantEditContext():
            for row in meta['elements'].values():
                if row.get('usd_prim') and category(row) in hidden:
                    UsdGeom.Imageable(stage.OverridePrim(row['usd_prim'])).CreateVisibilityAttr('invisible')
    variants.SetVariantSelection('All');root.defaultPrim=prim.GetName()
    root.customLayerData={'source_geometry_sha256':signature,'purpose':'View-only visibility. Never used for sensor capture.'}
    root.Export(str(path))
    return path

def catalog(stage):
    rows=[]
    for prim in stage.Traverse():
        for name in prim.GetVariantSets().GetNames():
            if name=='workbenchVisibility':continue
            v=prim.GetVariantSet(name)
            rows.append(dict(prim=str(prim.GetPath()),name=name,choices=v.GetVariantNames(),selection=v.GetVariantSelection()))
    return rows

def compose_variants(folder,meta,stage,options):
    preset=ensure_presets(folder,meta)
    sidecar=folder/'model/scenarios.usda'
    stage.GetRootLayer().subLayerPaths=([str(sidecar.resolve())] if sidecar.exists() else [])+[str(preset.resolve())]
    source=Usd.Stage.Open(str(scene_path(folder)))
    defaults={(r['prim'],r['name']):r['selection'] for r in catalog(source)}
    selections=options.get('variants',[])
    if not isinstance(selections,list) or len(selections)>64:raise ValueError('Invalid variant selections')
    seen=set()
    # Parent selections compose children before validating nested sets.
    for row in sorted(selections,key=lambda r:len(r.get('prim',''))):
        key=(row.get('prim'),row.get('name'))
        if key in seen:raise ValueError('Duplicate variant selection')
        seen.add(key);known=next((v for v in catalog(stage) if (v['prim'],v['name'])==key),None)
        if not known or row.get('selection') not in known['choices']:raise ValueError('Unknown USD variant selection')
        stage.GetPrimAtPath(key[0]).GetVariantSet(key[1]).SetVariantSelection(row['selection'])
    current=catalog(stage)
    compatible=not sidecar.exists() and all(defaults.get((r['prim'],r['name']))==r['selection'] for r in current)
    root=stage.GetPrimAtPath('/'+Sdf.Layer.FindOrOpen(str(preset)).defaultPrim)
    root.GetVariantSet('workbenchVisibility').SetVariantSelection(preset_name(options.get('hidden_categories',[])))
    if not compatible and options['mode']!='geometry':raise ValueError('This design variant has no associated scan. Return to the source layout to view recorded scans.')
    fingerprint=hashlib.sha256((digest(scene_path(folder))+ (digest(sidecar) if sidecar.exists() else '')+repr(current)).encode()).hexdigest()
    return dict(variant_sets=current,scan_compatible=compatible,design_fingerprint=fingerprint,
                visibility_variant=preset_name(options.get('hidden_categories',[])),has_scenario_layer=sidecar.exists())
