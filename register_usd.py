"""Register existing USD without invoking a converter; preserve source dependencies."""
import argparse, re, time
from pathlib import Path
from pxr import Usd, UsdGeom
from core import DATA, digest, write

def register(source, name):
    source = Path(source).resolve()
    stage = Usd.Stage.Open(str(source))
    if not stage or not stage.GetDefaultPrim():
        raise ValueError('Input requires a valid default prim')
    if UsdGeom.GetStageUpAxis(stage) != 'Z':
        raise ValueError('Workbench expects Z-up; author a correct normalisation layer first')
    sha = digest(source)
    slug = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')[:50] or 'building'
    key = slug + '-' + sha[:8]
    folder = DATA / key
    if folder.exists():
        raise ValueError('Dataset already exists; choose a different name or inspect the existing project')
    (folder / 'model').mkdir(parents=True)
    wrapper = Usd.Stage.CreateNew(str(folder / 'model/building.usdc'))
    wrapper.GetRootLayer().subLayerPaths = [str(source)]
    wrapper.SetDefaultPrim(wrapper.GetPrimAtPath(stage.GetDefaultPrim().GetPath()))
    UsdGeom.SetStageUpAxis(wrapper, 'Z')
    UsdGeom.SetStageMetersPerUnit(wrapper, UsdGeom.GetStageMetersPerUnit(stage))
    wrapper.GetRootLayer().Save()
    write(folder / 'project.json', dict(id=key, name=name, status='preparing',
        metadata_backend='nvidia-cad-native', source_revision=sha, runs=[],
        revision_kind='USD entry layer', created=time.time(),
        description='Existing USD; metadata reader must match the source exporter'))
    # The supplied reader is CAD-metadata-specific. See exporter-adaptation.md.
    from native_ifc import prepare_scan_scene
    from prepare import prepare
    prepare_scan_scene(folder)
    prepare(folder)
    print('DATASET', key)
    return key

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('usd', type=Path)
    p.add_argument('--name', required=True)
    a = p.parse_args()
    register(a.usd, a.name)
