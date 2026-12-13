"""OVStage-owned USD, OVRTX rendering, OVStream delivery, existing scan APIs."""
import argparse,json,queue,signal,threading,time,math,hashlib,os,colorsys,itertools
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
import ovrtx
ovrtx.register_schema_paths()
import ovstage,ovstream,numpy as np,warp as wp
from core import ROOT,DATA,PYTHON,project,read,write,command
from server import Handler,worker
from native.stage import SharedStage
from native.camera import FreeCamera
def category(row):
    cls=row.get('ifc_class');kind=str(row.get('attributes',{}).get('PredefinedType','')).upper()
    if cls=='IfcCovering' and kind=='CEILING':return 'ceilings'
    if cls=='IfcRoof' or cls=='IfcSlab' and kind=='ROOF':return 'roofs'
    if cls in ('IfcWall','IfcWallStandardCase','IfcCurtainWall'):return 'walls'

@wp.kernel
def swizzle(dst:wp.array3d(dtype=wp.uint8),src:wp.array3d(dtype=wp.uint8)):
    y,x=wp.tid();dst[y,x,0]=src[y,x,2];dst[y,x,1]=src[y,x,1];dst[y,x,2]=src[y,x,0];dst[y,x,3]=wp.uint8(255)

def main():
    p=argparse.ArgumentParser();p.add_argument('--host',default='127.0.0.1');p.add_argument('--port',type=int,default=8092);p.add_argument('--signal-port',type=int,default=49130);p.add_argument('--media-port',type=int,default=48028);p.add_argument('--dataset',required=True);p.add_argument('--frames',type=int,default=0);p.add_argument('--no-stream',action='store_true');a=p.parse_args()
    logs=ROOT/'logs';logs.mkdir(exist_ok=True);sessions=ROOT/'.cache/native';sessions.mkdir(parents=True,exist_ok=True)
    renderer=ovrtx.Renderer(ovrtx.RendererConfig(datastore_cache='local://'+str(ROOT/'.cache/ujitso'),log_file_path=str(logs/'ovrtx.log'),log_level='warn',suppress_deprecation_warnings=True,active_cuda_gpus='0',read_gpu_transforms=False,selection_outline_width=2,selection_fill_mode=ovrtx.SelectionFillMode.GROUP_FILL_COLOR))
    renderer.set_selection_group_styles({1:ovrtx.SelectionGroupStyle(outline_color=(1.,.6,.1,1),fill_color=(1.,.6,.1,.1))})
    commands=queue.Queue(maxsize=64);state={'status':'starting','frame':0,'renderer':'OVRTX','stage_manager':'OVStage'};running=True
    camera=FreeCamera();shared=None;info={};opts={};selected=None;highlight=None;class_paths={};class_groups={};frame_no=0;generation=0;last_error=None;capture=False;focus_on_pick=False
    width,height=1280,720
    def home(key,kind='home',station=None):
        record=read(project(key)/'project.json');lo,hi=np.array(record['bounds_m'])
        if info.get('source_revision')==record.get('source_revision'):
            rows=info.get('meta',{}).get('elements',{});boxes=[b for g,b in info.get('bounds',{}).items() if rows.get(g,{}).get('ifc_class') in ('IfcWall','IfcWallStandardCase','IfcCurtainWall','IfcRoof','IfcColumn','IfcWindow')]
            if boxes:lo=np.min(np.array(boxes)[:,0,:],axis=0);hi=np.max(np.array(boxes)[:,1,:],axis=0)
        center=(lo+hi)/2;d=max(hi-lo)
        normal=np.array([0.,-.001,1.]) if kind=='top' else np.array([.85,-1.,.7]);normal/=np.linalg.norm(normal)
        right=np.cross(-normal,[0.,0.,1.]);right/=np.linalg.norm(right);up=np.cross(right,-normal)
        corners=np.array([[x,y,z] for x in [lo[0],hi[0]] for y in [lo[1],hi[1]] for z in [lo[2],hi[2]]])-center
        distance=max(np.max(np.abs(corners@right)/(36/56)+corners@normal),np.max(np.abs(corners@up)/(20.25/56)+corners@normal))*1.08
        eye=center+normal*distance
        if kind=='walk':
            plan=read(project(key)/'plan.json') if (project(key)/'plan.json').exists() else {}
            rows=plan.get('stations',[])
            if opts.get('run') and station and station!='all':
                rows=read(project(key)/'view'/opts['run']/'run.json')['stations']
            eligible=[r for r in rows if r.get('position_m') and r.get('floor_z_m') is not None and 'exterior' not in r.get('group','').lower() and 'elevated' not in r.get('group','').lower()]
            interior=[r for r in eligible if np.all(np.array(r['position_m'])[:2]>lo[:2]+.5) and np.all(np.array(r['position_m'])[:2]<hi[:2]-.5)]
            eligible=interior or eligible
            row=next((r for r in rows if r['id']==station and r.get('position_m')),min(eligible,key=lambda r:('floor-supported' not in r.get('group',''),round(r['floor_z_m'],1),-r.get('clearance_m',0),np.linalg.norm(np.array(r['position_m'])[:2]-center[:2]))) if eligible else next((r for r in rows if r.get('position_m')),None))
            eye=np.array(row['position_m']) if row else np.array([center[0],center[1],lo[2]+1.6]);direction=np.array([center[0]-eye[0],center[1]-eye[1],0.]);direction=direction/np.linalg.norm(direction) if np.linalg.norm(direction)>.01 else np.array([0.,1.,0.]);center=eye+direction
        camera.configure(mode='walk' if kind=='walk' else 'orbit');camera.preset(eye.tolist(),center.tolist(),smooth=bool(opts))
    loader=ThreadPoolExecutor(max_workers=1)
    pending_load=None;requested_view=None
    prepared_cache={}
    def asset_key(new):
        return (new['dataset'],new.get('run',''),json.dumps(new.get('variants',[]),sort_keys=True))
    def prepare_view(new):
        folder=project(new['dataset']);record=read(folder/'project.json')
        if record['status']!='ready':raise ValueError('Dataset is not ready')
        if new.get('run') and new['run'] not in [r['id'] for r in record['runs']]:raise ValueError('Unknown capture')
        from core import scene_path
        files=[scene_path(folder),folder/'project.json',folder/'plan.json',ROOT/'local-config.json']
        files+=list((folder/'model').glob('*.usd*'))
        if new.get('run'):files+=list((folder/'view'/new['run']).glob('*'))
        signature=[(str(f),f.stat().st_size,f.stat().st_mtime_ns) for f in files if f.is_file()]
        code=b''.join((ROOT/f).read_bytes() for f in ['native/scene.py','native/materials.py','native/variants.py','native_ifc.py'])
        key=hashlib.sha256(code+json.dumps([asset_key(new),signature]).encode()).hexdigest()
        if key in prepared_cache:return prepared_cache[key]
        cache=sessions/'resident'/key;cache.mkdir(parents=True,exist_ok=True)
        path=cache/'scene.usda';response=cache/'info.json'
        cache_hit=path.exists() and response.exists()
        if not cache_hit:
            path.unlink(missing_ok=True)
            options={**new,'mode':'geometry','station':'all','hidden_categories':[],'hidden_guids':[],'white_mode':False,'show_stations':False,'materials':'library','preload':True}
            request=cache/'request.json';write(request,dict(folder=str(folder),options=options,path=str(path),camera_matrix=camera.matrix(0).tolist()))
            temp=cache/'info.pending.json'
            command([PYTHON,'-m','native.scene',request,temp],logs/'composition.log');os.replace(temp,response)
        cached_info=read(response);cached_info['prepared_cache_hit']=cache_hit;result=(path,cached_info);prepared_cache[key]=result
        return result
    applied_visibility={}
    def visibility_query(paths):
        paths=sorted(paths);name="visibility_"+hashlib.sha1("\n".join(paths).encode()).hexdigest()[:16]
        if name not in shared.queries:shared.bind(name,paths)
        return name,paths
    def present(new):
        nonlocal opts,generation,applied_visibility
        started=time.perf_counter();mode=new.get('mode','geometry')
        if info.get('scan_compatible') is False and mode!='geometry':raise ValueError('This design has no associated scan')
        visible={p:mode in ('geometry','overlay') for p in info.get('geometry_roots',[])}
        visible['/Workbench/Lighting/Sky']=mode in ('geometry','overlay')
        visible.update({'/Workbench/Scan':mode in ('cloud','overlay'),'/Workbench/Coverage':mode=='coverage','/Workbench/Stations':bool(new.get('show_stations'))})
        hidden=set(new.get('hidden_guids',[]));cats=set(new.get('hidden_categories',[]))
        for guid,row in info['meta']['elements'].items():
            path=row.get('usd_prim')
            if path and (category(row) or guid in hidden or path in applied_visibility):visible[path]=guid not in hidden and category(row) not in cats
        for path,guid in info['identity'].items():
            if path.startswith('/Workbench/Scan/'):visible[path]=guid not in hidden and category(info['meta']['elements'].get(guid,{})) not in cats
        changed=[p for p,v in visible.items() if applied_visibility.get(p)!=v]
        shared.begin()
        if 'point_sizes' in shared.queries and (not applied_visibility or new.get('point_width')!=opts.get('point_width')):
            q,n=shared.queries['point_sizes'];values=[np.array([new.get('point_width',.025)],dtype=np.float32) for _ in range(n)]
            shared.stage.write_attribute(q,'widths',ordinal=shared.ordinal,tensors=values,is_array=True).wait()
        if changed:
            name,paths=visibility_query(changed);shared.write_tokens(name,'visibility',['inherited' if visible[p] else 'invisible' for p in paths])
        white=bool((new.get('white_mode') or new.get('ifc_colors')) and mode in ('geometry','overlay'));old_white=bool((opts.get('white_mode') or opts.get('ifc_colors')) and opts.get('mode') in ('geometry','overlay'))
        if white!=old_white:shared.write_tokens('product','omni:rtx:debugMaterialType',['WhiteMode' if white else 'Normal'])
        shared.stage.compute_hierarchy(shared.ordinal,shared.ordinal,ovstage.HierarchyComputationModel.CPU_INCREMENTAL);shared.seal()
        # Stage changes invalidate render history without rebasing the sensor clock.
        colours_changed=new.get('ifc_colors')!=opts.get('ifc_colors') or not opts
        if colours_changed:
            operations=[renderer.set_selection_outline_group_strings_async(paths,class_groups[cls] if new.get('ifc_colors') else 0) for cls,paths in class_paths.items()]
            for operation in operations:operation.wait()
        applied_visibility=visible;opts=new;generation+=1
        if selected and colours_changed:select(selected)
        info['preview_points']=info.get('cloud_preview',0) if mode in ('cloud','overlay') else info.get('coverage_preview',0) if mode=='coverage' else 0
        info['last_presentation_ms']=round((time.perf_counter()-started)*1000,1)
    def load(new,prepared=None):
        nonlocal shared,info,opts,generation,selected,highlight,applied_visibility,class_paths,class_groups
        folder=project(new['dataset']);record=read(folder/'project.json')
        if record['status']!='ready':raise ValueError('Dataset is not ready')
        if new.get('run') and new['run'] not in [r['id'] for r in record['runs']]:raise ValueError('Unknown capture')
        changed=new['dataset']!=opts.get('dataset')
        path,next_info=prepared or prepare_view(new)
        info=next_info
        if changed:home(new['dataset']);selected=None
        if shared:shared.close()
        shared=SharedStage(renderer,path);shared.bind('camera',['/Workbench/Camera']);shared.bind('product',['/Render/View']);info=next_info;applied_visibility={};highlight=None
        class_paths={}
        for path,guid in info['identity'].items():
            cls=info['meta']['elements'].get(guid,{}).get('ifc_class','Unknown');class_paths.setdefault(cls,[]).append(path)
        class_groups={c:i+3 for i,c in enumerate(sorted(class_paths))}
        styles={1:ovrtx.SelectionGroupStyle(outline_color=(1.,.6,.1,1),fill_color=(1.,.6,.1,.25)),2:ovrtx.SelectionGroupStyle(outline_color=(.2,.7,1,1),fill_color=(.2,.7,1,.25))}
        for cls,g in class_groups.items():
            h=int(hashlib.sha256(cls.encode()).hexdigest()[:6],16)/0xffffff;r,gc,b=colorsys.hsv_to_rgb(h,.65,.9);styles[g]=ovrtx.SelectionGroupStyle(outline_color=(r,gc,b,0.),fill_color=(r,gc,b,.85))
        point_paths=[p for p in info['identity'] if p.startswith('/Workbench/Scan/')]
        if info.get('coverage_preview'):point_paths += ['/Workbench/Coverage/C'+str(i) for i in range(3)]
        if point_paths:shared.bind('point_sizes',point_paths)
        renderer.set_selection_group_styles(styles)
        for cat in ('walls','ceilings','roofs'):
            paths=[r['usd_prim'] for r in info['meta']['elements'].values() if r.get('usd_prim') and category(r)==cat]
            paths += [p for p,g in info['identity'].items() if p.startswith('/Workbench/Scan/') and category(info['meta']['elements'].get(g,{}))==cat]
            if paths:visibility_query(paths)
        roots=info.get('geometry_roots',[])+['/Workbench/Scan','/Workbench/Coverage','/Workbench/Stations','/Workbench/Lighting/Sky']
        if len(roots)<=8:
            for n in range(1,len(roots)+1):
                for paths in itertools.combinations(roots,n):visibility_query(paths)
        present(new)
        if selected:select(selected)
        renderer.update_from_stage(shared.ordinal);renderer.reset()
        # Prepared presentation layers reference earlier session layers; retain their dependencies.
    def select(guid):
        nonlocal selected,highlight
        if guid not in info['meta']['elements']:raise ValueError('Unknown IFC identity')
        if selected:
            previous=info['meta']['elements'][selected]['ifc_class'];renderer.set_selection_outline_group_strings(class_paths.get(previous,[]),class_groups.get(previous,0) if opts.get('ifc_colors') else 0)
        cls=info['meta']['elements'][guid]['ifc_class'];renderer.set_selection_outline_group_strings(class_paths.get(cls,[]),2)
        selected=guid;paths=[p for p,g in info['identity'].items() if g==guid]
        if opts['mode']=='cloud':paths=[p for p in paths if p.startswith('/Workbench/Scan/')]
        highlight=paths[-1] if paths else None
        if paths:renderer.set_selection_outline_group_strings(paths,1)
    def focus():
        bounds=info.get('bounds',{}).get(selected)
        if bounds:camera.frame(bounds)
        elif opts:home(opts['dataset'])
    class NativeHandler(Handler):
        def log_message(self,*args):pass
        def do_GET(self):
            from urllib.parse import urlparse,unquote
            url=unquote(urlparse(self.path).path)
            if url.startswith('/api/colours/'):
                from native.catalog import prepare
                index=read(prepare(project(url.rsplit('/',1)[-1]))/'index.json')
                classes={r.get('ifc_class','Unknown') for r in index['elements'].values()}
                return self.json({c:list(colorsys.hsv_to_rgb(int(hashlib.sha256(c.encode()).hexdigest()[:6],16)/0xffffff,.65,.9)) for c in classes})
            if url.startswith('/api/catalog/'):
                from native.catalog import prepare
                return self.file(prepare(project(url.rsplit('/',1)[-1]))/'index.json')
            if url.startswith('/api/element/'):
                from native.catalog import element
                parts=url.split('/');row=element(project(parts[3]),parts[4]);return self.json(row if row else {'error':'Unknown element'},200 if row else 404)
            if self.path=='/api/state':return self.json(state)
            if self.path=='/api/config':return self.json(dict(signalPort=a.signal_port,mediaPort=a.media_port,fps=30,renderer='OVRTX',stage='OVStage'))
            if self.path=='/api/snapshot':return self.file(logs/'native-snapshot.png')
            return super().do_GET()
        def do_POST(self):
            if self.path!='/api/command':return super().do_POST()
            from urllib.parse import urlparse
            if self.headers.get('X-BIM-Workbench')!='1' or (self.headers.get('Origin') and urlparse(self.headers['Origin']).netloc!=self.headers.get('Host')):return self.json({'error':'Same-origin request required'},403)
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<8192:raise ValueError('Invalid command size')
                c=json.loads(self.rfile.read(size));typ=c.get('type')
                if typ not in ['view','camera','navigation','pick','select','release','snapshot']:raise ValueError('Unknown command')
                if typ=='view':
                    project(c['dataset'])
                    if c.get('mode') not in ['geometry','cloud','overlay','coverage']:raise ValueError('Invalid view mode')
                    if not isinstance(c.get('run',''),str) or not isinstance(c.get('station','all'),str):raise ValueError('Invalid selection')
                    hidden=c.get('hidden_categories',[]);guids=c.get('hidden_guids',[])
                    if not isinstance(hidden,list) or any(x not in ['ceilings','roofs','walls'] for x in hidden):raise ValueError('Invalid visibility category')
                    if not isinstance(guids,list) or any(not isinstance(x,str) for x in guids):raise ValueError('Invalid hidden IFC identities')
                    if c.get('materials','source') not in ['source','library']:raise ValueError('Invalid material mode')
                    if not isinstance(c.get('variants',[]),list):raise ValueError('Invalid variants')
                    pw=float(c.get('point_width',.025))
                    if not math.isfinite(pw) or not .005<=pw<=.1:raise ValueError('Invalid point width')
                if typ=='camera' and c.get('preset') not in ['home','top','walk','focus','pose']:raise ValueError('Invalid camera preset')
                if typ=='camera' and c.get('preset')=='pose':
                    for key in ('eye','target'):
                        v=np.asarray(c.get(key),dtype=float)
                        if v.shape!=(3,) or not np.isfinite(v).all():raise ValueError('Invalid camera pose')
                if typ=='navigation':
                    if c.get('mode') not in ['orbit','fly','walk']:raise ValueError('Invalid navigation mode')
                    speed=float(c.get('speed',1.5))
                    if not math.isfinite(speed) or not .05<=speed<=20:raise ValueError('Invalid fly speed')
                if typ=='pick' and any(not isinstance(c.get(k),(int,float)) or not 0<=c[k]<=1 for k in ['x','y']):raise ValueError('Invalid pick coordinates')
                commands.put_nowait(c);return self.json({'queued':True},202)
            except (ValueError,KeyError,queue.Full,TypeError) as e:return self.json({'error':str(e)},400)
    httpd=ThreadingHTTPServer((a.host,a.port),NativeHandler);threading.Thread(target=httpd.serve_forever,daemon=True).start();threading.Thread(target=worker,daemon=True).start()
    wp.init();device=wp.get_device('cuda:0');buf=wp.zeros((height,width,4),dtype=wp.uint8,device=device);stream=wp.get_stream(device);event=wp.Event(device=device);server=None
    stream_error=None;stream_retry_at=0.;stream_restarts=0
    def start_stream():
        candidate=ovstream.Server(ovstream.ServerType.WEBRTC)
        try:
            candidate.start(ovstream.ServerConfig(width=width,height=height,target_fps=30,cuda_device=0,cuda_context=int(device.context),webrtc_signal_port=a.signal_port,stream_port=a.media_port))
            candidate.on_input=camera.input_handler(ovstream,lambda preset:commands.put_nowait(dict(type='camera',preset=preset)))
            return candidate
        except Exception:
            candidate.close();raise
    def close_stream(current):
        if current:
            for action in (current.stop,current.close):
                try:action()
                except ovstream.OvstreamError as e:print('STREAM_CLEANUP',str(e),flush=True)
    if not a.no_stream:
        ovstream.initialize();server=start_stream()
    def stop(*_):
        nonlocal running
        running=False
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    available=[read(f) for f in sorted(DATA.glob('*/project.json')) if read(f).get('status')=='ready']
    if a.dataset or available:
        key=a.dataset or available[0]['id'];record=read(project(key)/'project.json')
        load(dict(dataset=key,mode='geometry',run=record.get('preferred_run',''),station='all',show_stations=False,hidden_categories=[],hidden_guids=[],point_width=.025,variants=[],materials='library',white_mode=False))
    last=time.perf_counter()
    try:
        while running and (not a.frames or frame_no<a.frames):
            now=time.perf_counter();dt=min(now-last,.1);last=now
            while not commands.empty():
                c=commands.get_nowait()
                try:
                    last_error=None
                    if c['type']=='view':requested_view=dict(request_id=c.get('request_id'),dataset=c['dataset'],mode=c['mode'],run=c.get('run',''),station=c.get('station','all'),show_stations=bool(c.get('show_stations')),hidden_categories=c.get('hidden_categories',[]),hidden_guids=c.get('hidden_guids',[]),point_width=float(c.get('point_width',.025)),variants=c.get('variants',[]),materials=c.get('materials','source'),white_mode=bool(c.get('white_mode')),ifc_colors=bool(c.get('ifc_colors')))
                    elif c['type']=='camera' and opts:
                        if c['preset']=='pose':camera.configure(mode='orbit');camera.preset(c['eye'],c['target'],smooth=bool(c.get('smooth',True)))
                        elif c['preset']=='focus':focus()
                        else:home(opts['dataset'],c['preset'],c.get('station'))
                    elif c['type']=='navigation':camera.configure(c['mode'],float(c.get('speed',1.5)))
                    elif c['type']=='release':camera.release()
                    elif c['type']=='select' and shared:
                        select(c['guid'])
                        if c.get('focus'):focus()
                    elif c['type']=='pick' and shared:
                        focus_on_pick=bool(c.get('focus'));renderer.enqueue_pick_query('/Render/View',c['x'],c['y'],min(1,c['x']+1/width),min(1,c['y']+1/height))
                    elif c['type']=='snapshot':capture=True
                except Exception as e:last_error=str(e);print('COMMAND_ERROR',repr(e),flush=True)
            if pending_load and pending_load[1].done():
                new,future=pending_load;pending_load=None
                try:
                    prepared=future.result()
                    if requested_view is None:load(new,prepared)
                except Exception as e:last_error=str(e);print('LOAD_ERROR',repr(e),flush=True)
            if requested_view is not None and pending_load is None:
                new=requested_view;requested_view=None
                if shared and asset_key(new)==asset_key(opts):
                    try:present(new)
                    except Exception as e:last_error=str(e);print('PRESENT_ERROR',repr(e),flush=True)
                else:pending_load=(new,loader.submit(prepare_view,new))
            if not shared:time.sleep(.05);continue
            shared.begin();shared.write('camera',[camera.matrix(dt)]);shared.stage.compute_hierarchy(shared.ordinal,shared.ordinal,ovstage.HierarchyComputationModel.CPU_INCREMENTAL);shared.seal()
            render_start=time.perf_counter()
            products=renderer.step(render_products={'/Render/View'},delta_time=max(dt,1/120),ordinal=shared.ordinal)
            for product in products.values():
                for frame in product.frames:
                    if 'ovrtx_pick_hit' in frame.render_vars:
                        with frame.render_vars['ovrtx_pick_hit'].map(device=ovrtx.Device.CPU) as hit:
                            count=int(np.from_dlpack(hit.params['hitCount']).reshape(-1)[0]);ids=np.from_dlpack(hit['primPath']).reshape(-1);path=renderer.resolve_prim_path_id(int(ids[0])) if count else None;del ids
                        while path:
                            if path in info['identity']:
                                select(info['identity'][path])
                                if focus_on_pick:focus()
                                break
                            path=path.rpartition('/')[0]
                        focus_on_pick=False
                    with frame.render_vars['/Render/View/LdrColor'].map(device=ovrtx.Device.CUDA) as mapping:
                        src=wp.from_dlpack(mapping);wp.launch(swizzle,dim=(height,width),inputs=[buf,src],device=device);wp.synchronize_stream(stream);del src
            render_ms=round((time.perf_counter()-render_start)*1000,1)
            products=None;product=None;frame=None;stream.record_event(event)
            if not a.no_stream and server is None and time.monotonic()>=stream_retry_at:
                try:
                    server=start_stream();stream_restarts+=1;print('STREAM_RESTARTED',stream_restarts,flush=True)
                except ovstream.OvstreamError as e:
                    stream_error=str(e);stream_retry_at=time.monotonic()+5;print('STREAM_RETRY',stream_error,flush=True)
            if server and server.is_client_connected:
                try:server.stream_video(ovstream.VideoFrame.from_cuda_array(buf,sync=ovstream.CudaSync(stream=stream.cuda_stream,wait_event=event.cuda_event)))
                except ovstream.OvstreamError as e:
                    if 'no client connected' not in str(e):
                        stream_error=str(e);print('STREAM_ERROR',stream_error,flush=True)
                        close_stream(server);server=None;stream_retry_at=time.monotonic()+5
                else:stream_error=None
            frame_no+=1
            state=dict(stream_error=stream_error,stream_restarts=stream_restarts,loading_dataset=pending_load[0]['dataset'] if pending_load else None,status='ready',prepared_cache_hit=info.get('prepared_cache_hit'),render_ms=render_ms,last_presentation_ms=info.get('last_presentation_ms'),frame=frame_no,fps=round(1/max(dt,.001),1),generation=generation,renderer='OVRTX',stage_manager='OVStage',source_revision=info['source_revision'],selection=selected,camera=camera.state(),error=last_error,preview_points=info['preview_points'],variant_sets=info.get('variant_sets',[]),scan_compatible=info.get('scan_compatible',True),visibility_variant=info.get('visibility_variant','All'),design_fingerprint=info.get('design_fingerprint'),material_meshes=info.get('visual_materials',{}).get('assigned_meshes',0),**opts)
            if capture or frame_no==10:
                from PIL import Image
                wp.synchronize();Image.fromarray(buf.numpy()[:,:,[2,1,0]]).save(logs/'native-snapshot.pending.png');os.replace(logs/'native-snapshot.pending.png',logs/'native-snapshot.png');capture=False
            if frame_no%300==0:print(json.dumps(state),flush=True)
            time.sleep(max(0,1/(30 if server and server.is_client_connected else 10)-(time.perf_counter()-now)))
    finally:
        httpd.shutdown();httpd.server_close()
        close_stream(server)
        if not a.no_stream:ovstream.shutdown()
        if shared:shared.close()
        renderer.destroy()
if __name__=='__main__':main()
