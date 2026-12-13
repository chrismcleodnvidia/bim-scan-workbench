import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from pxr import Usd, UsdGeom, Sdf
import register_usd
from core import read
from native.scene import compose

class Registration(unittest.TestCase):
    def test_registration_composition_and_source_immutable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'input.usdc'
            stage = Usd.Stage.CreateNew(str(source))
            prim = UsdGeom.Xform.Define(stage, '/Asset').GetPrim()
            stage.SetDefaultPrim(prim)
            UsdGeom.SetStageUpAxis(stage, 'Z')
            UsdGeom.SetStageMetersPerUnit(stage, 1)
            wall = UsdGeom.Xform.Define(stage, '/Asset/Wall').GetPrim()
            wall.CreateAttribute('omni:hoops:metadata:IFCWALL:GlobalId', Sdf.ValueTypeNames.String).Set('test-wall')
            mesh = UsdGeom.Mesh.Define(stage, '/Asset/Wall/Mesh')
            mesh.CreatePointsAttr([(0,0,0), (2,0,0), (0,0,2)])
            mesh.CreateFaceVertexCountsAttr([3])
            mesh.CreateFaceVertexIndicesAttr([0,1,2])
            stage.GetRootLayer().Save()
            before = source.read_bytes()
            with patch.object(register_usd, 'DATA', root / 'data'):
                key = register_usd.register(source, 'Tiny fixture')
            folder = root / 'data' / key
            self.assertEqual(read(folder / 'project.json')['status'], 'ready')
            self.assertEqual(read(folder / 'project.json')['triangles'], 1)
            result = compose(folder, dict(mode='geometry',materials='library',run='',station='all',preload=True),
                root / 'view.usda', [[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,-5,2,1]])
            self.assertEqual(result['identity']['/Asset/Wall/Mesh'], 'test-wall')
            self.assertFalse(result['visual_materials']['enabled'])
            self.assertEqual(source.read_bytes(), before)
