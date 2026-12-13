"""Local hackathon viewer. One processing queue; no external services or boot changes."""
from core import bim_metadata,scene_path
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlparse,unquote,parse_qs
from pathlib import Path
import argparse,json,mimetypes,threading,queue,time,uuid,subprocess,shutil
from core import ROOT,DATA,PYTHON,PROFILES,read,write,project
JOBS={};QUEUE=queue.Queue();LOCK=threading.Lock()
def worker():
 while True:
  job,args=QUEUE.get();job.update(status='running',started=time.time());log=DATA/'jobs'/(job['id']+'.log');log.parent.mkdir(parents=True,exist_ok=True)
  try:
   with log.open('w') as out:result=subprocess.run([str(PYTHON),str(ROOT/'pipeline.py')]+args,stdout=out,stderr=subprocess.STDOUT,cwd=ROOT)
   job.update(status='complete' if result.returncode==0 else 'failed',finished=time.time())
   if args[0]=='import' and result.returncode==0:
    lines=log.read_text().splitlines();job['dataset']=next((x.split(' ',1)[1] for x in reversed(lines) if x.startswith('DATASET ')),None)
  except Exception as e:job.update(status='failed',error=str(e))
  write(DATA/'jobs'/(job['id']+'.json'),job);QUEUE.task_done()
def submit(args):
 job=dict(id=uuid.uuid4().hex,status='queued',action=args[0],dataset=args[1] if args[0]!='import' else None,created=time.time());JOBS[job['id']]=job;QUEUE.put((job,args));return job
class Handler(BaseHTTPRequestHandler):
 def json(self,value,status=200):
  body=json.dumps(value,allow_nan=False).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(body)
 def file(self,path):
  if not path.is_file():return self.json({'error':'Not found'},404)
  self.send_response(200);self.send_header('Content-Type',mimetypes.guess_type(path)[0] or 'application/octet-stream');self.send_header('Content-Length',str(path.stat().st_size));self.send_header('Cache-Control','no-cache');self.end_headers()
  try:
   with path.open('rb') as f:shutil.copyfileobj(f,self.wfile,1024*1024)
  except (BrokenPipeError,ConnectionResetError):pass
 def do_GET(self):
  try:
   path=unquote(urlparse(self.path).path)
   if path.startswith('/api/metadata/'):
    return self.json(bim_metadata(project(path.rsplit('/',1)[-1])))
   if path=='/api/projects':return self.json([read(p) for p in sorted(DATA.glob('*/project.json'))])
   if path=='/api/profiles':return self.json(PROFILES)
   if path=='/api/progress':
    progress=[]
    for source in DATA.glob('*/project.json'):
     p=read(source);published={r['id'] for r in p.get('runs',[])}
     for run in (source.parent/'runs').glob('*'):
      if run.name in published or not (run/'stations.json').exists() or (run/'quarantine.json').exists():continue
      try:
       plan=read(run/'stations.json');cap=read(run/'capture.json') if (run/'capture.json').exists() else {};progress.append(dict(dataset=p['id'],name=p['name'],run=run.name,profile=plan['profile'],completed=len(cap.get('stations',[])),total=len(plan['stations']),phase='capture complete; measurements not yet published' if cap.get('validation_status')=='passed_capture_checks' else 'saved capture checkpoint',updated=(run/'capture.json').stat().st_mtime if (run/'capture.json').exists() else run.stat().st_mtime))
      except (ValueError,FileNotFoundError):continue
    return self.json(progress)
   if path=='/api/jobs':
    result=[]
    for j in list(JOBS.values()):
     v=dict(j);log=DATA/'jobs'/(j['id']+'.log');v['log_tail']=log.read_text(errors='replace')[-2200:] if log.exists() else '';result.append(v)
    return self.json(result[-20:])
   if path.startswith('/data/'):
    relative=Path(path[6:]);parts=relative.parts
    if len(parts)<2:raise ValueError('Expected a dataset and asset')
    folder=project(parts[0]);target=(folder/Path(*parts[1:])).resolve()
    if not target.is_relative_to(folder):raise ValueError('Invalid path')
    return self.file(target)
   target=(ROOT/'web'/path.lstrip('/')).resolve() if path!='/' else ROOT/'web/index.html'
   if not target.is_relative_to(ROOT/'web'):raise ValueError('Invalid path')
   return self.file(target)
  except (ValueError,KeyError,FileNotFoundError) as e:self.json({'error':str(e)},400)
 def do_POST(self):
  try:
   # Browser mutations require same origin and a custom header. No cross-site form uploads.
   origin=self.headers.get('Origin');host=self.headers.get('Host')
   if self.headers.get('X-BIM-Workbench')!='1' or (origin and urlparse(origin).netloc!=host):return self.json({'error':'Same-origin request required'},403)
   url=urlparse(self.path);length=int(self.headers.get('Content-Length','0'))
   if url.path=='/api/import':
    if not 0<length<=512*1024*1024:raise ValueError('IFC upload must be between 1 byte and 512 MB')
    name=parse_qs(url.query).get('name',['building.ifc'])[0]
    if not name.lower().endswith('.ifc'):raise ValueError('Upload an uncompressed .ifc file')
    dest=DATA/'uploads'/(uuid.uuid4().hex+'.ifc');dest.parent.mkdir(parents=True,exist_ok=True)
    self.connection.settimeout(180)
    with dest.open('wb') as f:
     remaining=length
     while remaining:
      chunk=self.rfile.read(min(1048576,remaining))
      if not chunk:raise ValueError('Incomplete upload')
      f.write(chunk);remaining-=len(chunk)
    with dest.open('rb') as f:header=f.read(1024)
    if b'ISO-10303-21' not in header:dest.unlink();raise ValueError('Not an IFC STEP file')
    return self.json(submit(['import',str(dest),'--name',Path(name).stem[:80]]),202)
   if length>65536:raise ValueError('Request too large')
   body=json.loads(self.rfile.read(length));folder=project(body['dataset']);action=url.path.rsplit('/',1)[-1]
   if action=='survey':
    from survey import validate_brief
    brief=validate_brief(body['brief'],bim_metadata(folder));path=folder/'survey-inputs'/(uuid.uuid4().hex+'.json');write(path,brief)
    return self.json(submit(['survey',folder.name,'--brief',str(path)]),202)
   if action in ['plan','scan']:
    profile=body.get('profile','dense')
    if profile not in PROFILES:raise ValueError('Unknown scanner profile')
    args=[action,folder.name,'--profile',profile]
    if action=='plan':
     args+=['--spacing',str(float(body.get('spacing',3))),'--target',str(float(body.get('target',.99)))]
     if body.get('exterior'):args+=['--exterior']
     if body.get('elevated'):args+=['--elevated']
     if body.get('all_candidates'):args+=['--all-candidates']
     if body.get('stations'):
      stations=folder/'station-inputs'/(uuid.uuid4().hex+'.json');write(stations,{'stations':body['stations']});args+=['--stations',str(stations)]
    return self.json(submit(args),202)
   if action=='proposal':
    meta=bim_metadata(folder);row=meta['elements'][body['guid']];after=body.get('after','').strip()
    if not after or len(after)>500:raise ValueError('Provide a proposed name of 1–500 characters')
    proposal=dict(id=uuid.uuid4().hex,source_revision=meta['source_ifc_sha256'],guid=body['guid'],field='Name',before=row['name'],after=after,status='proposed for review',applied=False,created=time.time(),source_file='source.ifc')
    write(folder/'proposals'/(proposal['id']+'.json'),proposal);return self.json(proposal,201)
   return self.json({'error':'Unknown action'},404)
  except (ValueError,KeyError,FileNotFoundError) as e:self.json({'error':str(e)},400)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8092);p.add_argument('--host',default='127.0.0.1');a=p.parse_args();DATA.mkdir(exist_ok=True)
 threading.Thread(target=worker,daemon=True).start();print(f'BIM Scan Workbench http://{a.host}:{a.port}',flush=True);ThreadingHTTPServer((a.host,a.port),Handler).serve_forever()
