import unittest
import numpy as np
from native.camera import FreeCamera
class Navigation(unittest.TestCase):
 def test_frame_contains_bounds(self):
  camera=FreeCamera();bounds=[[-1,-2,-.5],[1,2,.5]];camera.frame(bounds,smooth=False);m=camera.matrix(0);eye=m[3,:3];forward=-m[2,:3]
  for x in [-1,1]:
   for y in [-2,2]:
    for z in [-.5,.5]:
     delta=np.array([x,y,z])-eye;depth=delta@forward;self.assertGreater(depth,.03);self.assertLess(abs(delta@m[0,:3])/depth,36/56);self.assertLess(abs(delta@m[1,:3])/depth,20.25/56)
 def test_orbit_keeps_focused_pivot(self):
  c=FreeCamera();c.frame([[10,20,30],[11,22,33]],False);pivot=c.pivot.copy();distance=c.distance;c.rotate(120,50,True);np.testing.assert_allclose(c.pivot,pivot);self.assertAlmostEqual(np.linalg.norm(c.eye-pivot),distance)
 def test_zoom_moves_toward_pivot_without_crossing(self):
  c=FreeCamera();d=c.distance;c.zoom(3);self.assertLess(c.distance,d)
  for _ in range(100):c.zoom(10)
  self.assertGreaterEqual(c.distance,.05);self.assertTrue(np.isfinite(c.matrix(0)).all())
 def test_fly_and_release(self):
  c=FreeCamera();c.configure('fly',1.5);before=c.eye.copy();c.keys.add(87);c.matrix(.1);self.assertAlmostEqual(np.linalg.norm(c.eye-before),.15);c.release();before=c.eye.copy();c.matrix(.1);np.testing.assert_allclose(c.eye,before)
 def test_pan_keeps_relative_target(self):
  c=FreeCamera();delta=c.pivot-c.eye;c.pan(20,-10);np.testing.assert_allclose(c.pivot-c.eye,delta)
if __name__=='__main__':unittest.main()
