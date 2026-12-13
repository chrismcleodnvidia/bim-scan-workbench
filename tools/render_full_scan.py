"""Offline, chunked GPU projection of every retained PLY return; no point sampling."""
import argparse,json,time,math,hashlib,colorsys
from pathlib import Path
import numpy as np
import warp as wp
from PIL import Image,ImageDraw,ImageFont
ROOT=Path(__file__).resolve().parents[1]
@wp.kernel
def raster(points:wp.array(dtype=wp.vec3),labels:wp.array(dtype=wp.uint32),right:wp.array(dtype=wp.vec3),up:wp.array(dtype=wp.vec3),forward:wp.array(dtype=wp.vec3),eyes:wp.array(dtype=wp.vec3),scale:wp.array(dtype=float),clip:wp.array(dtype=float),depth:wp.array3d(dtype=wp.uint64),width:int,height:int):
 v,i=wp.tid();p=points[i]
 if p[2]>clip[v]:return
 d=p-eyes[v];z=wp.dot(d,forward[v])
 if z<=0.0:return
 x=int(wp.floor(float(width)*0.5+wp.dot(d,right[v])*scale[v]));y=int(wp.floor(float(height)*0.5-wp.dot(d,up[v])*scale[v]))
 if x<0 or x>=width or y<0 or y>=height:return
 key=(wp.uint64(wp.uint32(z*100000.0))<<wp.uint64(32))|wp.uint64(labels[i])
 wp.atomic_min(depth,v,y,x,key)
def camera(bounds,direction,width,height,clip=1e9):
 lo,hi=np.asarray(bounds);center=(lo+hi)/2;direction=np.asarray(direction,dtype=float);direction/=np.linalg.norm(direction)
 forward=-direction;right=np.cross(forward,[0,0,1.])
 if np.linalg.norm(right)<.01:right=np.array([1.,0,0])
 right/=np.linalg.norm(right);up=np.cross(right,forward)
 corners=np.array([[x,y,z] for x in [lo[0],hi[0]] for y in [lo[1],hi[1]] for z in [lo[2],hi[2]]])-center
 scale=min(width/max(np.ptp(corners@right),.1),height/max(np.ptp(corners@up),.1))*.88
 eye=center+direction*(np.linalg.norm(hi-lo)+30)
 return dict(eye=eye.tolist(),right=right.tolist(),up=up.tolist(),forward=forward.tolist(),scale=float(scale),clip=clip)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('dataset');ap.add_argument('run');ap.add_argument('--limit',type=int,default=0);ap.add_argument('--output',default='web/evidence/full-scan-gni1');a=ap.parse_args()
 folder=ROOT/'data'/a.dataset;run=folder/'runs'/a.run;capture=json.loads((run/'capture.json').read_text());labels=json.loads((run/'labels.json').read_text());out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
 info=None
 for f in (ROOT/'.cache/native/resident').glob('*/info.json'):
  d=json.loads(f.read_text())
  if d.get('source_revision')==capture['source_revision']:info=d;break
 assert info
 bounds=np.asarray(list(info['bounds'].values()));site=[bounds[:,0,:].min(axis=0),bounds[:,1,:].max(axis=0)]
 building=np.asarray([b for g,b in info['bounds'].items() if info['meta']['elements'][g]['ifc_class'] in ('IfcWall','IfcWallStandardCase','IfcCurtainWall','IfcRoof')]);building=[building[:,0,:].min(axis=0),building[:,1,:].max(axis=0)]
 width,height=2560,1920
 specs=[('whole-site','Whole site · all captured surfaces',site,[1,-1,1.1],1e9),('building-front','Building · front oblique',building,[1,-1,.65],1e9),('building-rear','Building · rear oblique',building,[-1,1,.65],1e9),('ground-floor-cutaway','Ground floor · cutaway at Z = 3 m',[building[0],np.array([*building[1][:2],3.])],[.12,-.18,1.],3.)]
 cams=[camera(b,d,width,height,c) for _,_,b,d,c in specs];wp.init();dev='cuda:0'
 arrays={name:wp.array(np.asarray([c[name] for c in cams],dtype='float32'),dtype=wp.vec3 if name in ('right','up','forward','eye') else wp.float32,device=dev) for name in ('right','up','forward','eye','scale','clip')}
 depth=wp.array(np.full((len(cams),height,width),np.iinfo(np.uint64).max,dtype='uint64'),dtype=wp.uint64,device=dev)
 dtype=np.dtype([('x','<f4'),('y','<f4'),('z','<f4'),('intensity','<f4'),('ifc_label','<u4')]);total=0;start=time.time();stations=capture['stations'][:a.limit] if a.limit else capture['stations']
 for si,s in enumerate(stations):
  path=run/(s['id']+'.ply')
  with path.open('rb') as f:
   header=[]
   while True:
    line=f.readline();header.append(line)
    if line==b'end_header\n':break
    if not line:raise ValueError('Invalid PLY')
   offset=f.tell()
  header=b''.join(header);assert b'format binary_little_endian 1.0' in header and b'property uint ifc_label' in header
  n=(path.stat().st_size-offset)//dtype.itemsize;assert n==s['points']
  data=np.memmap(path,dtype=dtype,mode='r',offset=offset,shape=(n,))
  for begin in range(0,n,1000000):
   part=data[begin:begin+1000000];xyz=np.column_stack([part['x'],part['y'],part['z']]);ids=np.ascontiguousarray(part['ifc_label']);assert np.isfinite(xyz).all() and ids.max()<len(labels)
   p=wp.array(xyz,dtype=wp.vec3,device=dev);li=wp.array(ids,dtype=wp.uint32,device=dev)
   wp.launch(raster,dim=(len(cams),len(xyz)),inputs=[p,li,arrays['right'],arrays['up'],arrays['forward'],arrays['eye'],arrays['scale'],arrays['clip'],depth,width,height],device=dev);wp.synchronize();total+=len(xyz)
  del data
  if si%20==0 or si==len(stations)-1:print(json.dumps(dict(stations=si+1,total_stations=len(stations),processed_points=total,elapsed_s=round(time.time()-start,1))),flush=True)
 result=depth.numpy();palette=np.array([colorsys.hsv_to_rgb(int(hashlib.sha256((r.get('ifc_class') or 'Unknown').encode()).hexdigest()[:6],16)/0xffffff,.65,.9) for r in labels]);outputs=[]
 try:font=ImageFont.truetype('DejaVuSans.ttf',26)
 except OSError:font=ImageFont.load_default()
 for v,(name,title,*_) in enumerate(specs):
  keys=result[v];valid=keys!=np.iinfo(np.uint64).max;ids=(keys&np.uint64(0xffffffff)).astype('uint32');z=(keys>>np.uint64(32)).astype(float)/100000
  rgb=np.zeros((height,width,3),dtype='uint8');rgb[:]=[13,22,34]
  zlo,zhi=np.percentile(z[valid],[2,98]);shade=np.clip(1.-.32*(z[valid]-zlo)/max(zhi-zlo,.001),.65,1.)
  rgb[valid]=(palette[ids[valid]]*shade[:,None]*255).astype('uint8')
  img=Image.fromarray(rgb);draw=ImageDraw.Draw(img);draw.rectangle((0,0,width,105),fill=(13,22,34));draw.text((28,18),title,font=font,fill='white');draw.text((28,56),f'{total:,} returns processed · IFC class colours · depth-tested point projection',font=font,fill=(185,203,220));img.save(out/(name+'.png'));outputs.append(dict(name=name,title=title,occupied_pixels=int(valid.sum()),camera=cams[v]))
 receipt=dict(dataset=a.dataset,run=a.run,source_revision=capture['source_revision'],input_returns=sum(s['points'] for s in capture['stations']),processed_returns=total,stations=len(stations),complete=not a.limit,resolution=[width,height],elapsed_seconds=time.time()-start,method='All retained PLY points projected on GPU, one-pixel samples, nearest depth per pixel; no decimation, mesh filling or interpolated surfaces. IFC class colours with depth shading. View frustums and explicit cutaway clip apply. Multiple returns may occupy the same pixel.',views=outputs)
 (out/'receipt.json').write_text(json.dumps(receipt,indent=2));print('DONE',json.dumps(receipt),flush=True)
if __name__=='__main__':main()
