import json,tempfile,unittest
from pathlib import Path
from pxr import Usd,UsdGeom,Sdf
from native.variants import compose_variants

class Variants(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.folder=Path(self.tmp.name);(self.folder/'model').mkdir();s=Usd.Stage.CreateNew(str(self.folder/'model/geometry.usdc'));r=UsdGeom.Xform.Define(s,'/Building');s.SetDefaultPrim(r.GetPrim());UsdGeom.Cube.Define(s,'/Building/Ceiling');v=r.GetPrim().GetVariantSets().AddVariantSet('layout')
  for name,x in [('before',0),('after',5)]:
   v.AddVariant(name);v.SetVariantSelection(name)
   with v.GetVariantEditContext():UsdGeom.Xform.Define(s,'/Building/Layout').AddTranslateOp().Set((x,0,0))
  v.SetVariantSelection('before');s.GetRootLayer().Save();self.original=(self.folder/'model/geometry.usdc').read_bytes();self.meta={'elements':{'C':{'usd_prim':'/Building/Ceiling','ifc_class':'IfcCovering','attributes':{'PredefinedType':'CEILING'}}}}
 def tearDown(self):self.tmp.cleanup()
 def compose(self,**opts):
  stage=Usd.Stage.CreateInMemory();info=compose_variants(self.folder,self.meta,stage,dict(mode='geometry',**opts));return stage,info
 def test_visibility_and_source_immutable(self):
  s,i=self.compose(hidden_categories=['ceilings']);self.assertEqual(UsdGeom.Imageable(s.GetPrimAtPath('/Building/Ceiling')).ComputeVisibility(),'invisible');self.assertTrue(i['scan_compatible']);self.assertEqual(i['visibility_variant'],'NoCeilings')
  s,i=self.compose(hidden_categories=[]);self.assertEqual(UsdGeom.Imageable(s.GetPrimAtPath('/Building/Ceiling')).ComputeVisibility(),'inherited');self.assertEqual(self.original,(self.folder/'model/geometry.usdc').read_bytes())
 def test_layout_recompose_and_scan_guard(self):
  s,i=self.compose(variants=[dict(prim='/Building',name='layout',selection='after')]);self.assertFalse(i['scan_compatible']);self.assertEqual(s.GetPrimAtPath('/Building/Layout').GetAttribute('xformOp:translate').Get()[0],5)
  with self.assertRaisesRegex(ValueError,'no associated scan'):compose_variants(self.folder,self.meta,Usd.Stage.CreateInMemory(),dict(mode='overlay',variants=[dict(prim='/Building',name='layout',selection='after')]))
 def test_unknown_selection_rejected(self):
  with self.assertRaises(ValueError):self.compose(variants=[dict(prim='/Building',name='layout',selection='unknown')])

if __name__=='__main__':unittest.main()
