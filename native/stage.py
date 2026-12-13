"""App-owned ovstage, with explicit output ordinals that physics never re-ingests."""
import numpy as np

class SharedStage:
    def __init__(self,renderer,path):
        import ovstage as ov
        self.ov=ov;self.renderer=renderer;self.stage=ov.Stage('bim-scan-workbench');self.ordinal=1
        self.paths=None;self.queries={}
        ov.population.open_usd(self.stage,str(path),ordinal=1,domains=ov.PopulationDomain.ALL)
        self.stage.advance_write_floor(1,ov.Scope.ALL).wait()
        if renderer:renderer.attach_ovstage(self.stage)
        self.paths=ov.PathDictionary(self.stage);self.paths.__enter__()

    def bind(self,name,paths):
        if name in self.queries:self.stage.release_query(self.queries[name][0]).wait()
        pl=self.paths.create_path_list_from_strings(paths)
        self.queries[name]=(self.stage.query_from_path_list(pl),len(paths))

    def write(self,name,matrices):
        q,n=self.queries[name];ov=self.ov
        values=np.ascontiguousarray(matrices,dtype=np.float64).reshape(n,4,4)
        dtype=ov.numpy_to_dldatatype(values.dtype,lanes=16)
        tensor=ov.make_dltensor(values,dtype=dtype,shape=[n],ndim=1)
        self.stage.write_attribute(q,'omni:xform',ordinal=self.ordinal,tensors=tensor,
                                   is_array=False,semantic=ov.AttributeSemantic.MATRIX).wait()

    def begin(self):self.ordinal+=1

    def add_layer(self,path):
        """Compose a prepared wrapper (which may contain a payload) into this stage."""
        handle=self.ov.population.add_usd_reference(self.stage,str(path),'/')
        self.begin()
        self.ov.population.apply_usd_changes(self.stage,self.ordinal)
        self.seal()
        return handle

    def remove_layer(self,handle):
        self.ov.population.remove_usd(self.stage,handle)
        self.begin()
        self.ov.population.apply_usd_changes(self.stage,self.ordinal)
        self.seal()

    def visibility_layer(self,values):
        """Author transient visibility opinions without touching source layers."""
        import re
        tree={}
        for path,visible in values.items():
            if not re.fullmatch(r'/[A-Za-z_][A-Za-z_0-9]*(/[A-Za-z_][A-Za-z_0-9]*)*',path):
                raise ValueError('Invalid result prim path')
            node=tree
            for part in path.strip('/').split('/'):node=node.setdefault(part,{})
            node[':visible']=visible
        def serialize(node):
            result=''
            for key,value in node.items():
                if key==':visible':result+='token visibility = "'+('inherited' if value else 'invisible')+'"\n'
                else:result+='over "'+key+'" {\n'+serialize(value)+'}\n'
            return result
        text='#usda 1.0\n(\n upAxis = "Z"\n metersPerUnit = 1\n)\n'+serialize(tree)
        handle=self.ov.population.add_usd_reference_from_string(self.stage,text,'/')
        self.begin();self.ov.population.apply_usd_changes(self.stage,self.ordinal);self.seal()
        return handle

    def write_vectors(self,name,attribute,values,semantic):
        q,n=self.queries[name];ov=self.ov
        if n!=1:raise ValueError('Animation vectors require one mesh')
        values=np.ascontiguousarray(values,dtype=np.float32).reshape(-1,3)
        tensor=ov.make_dltensor(values,dtype=ov.numpy_to_dldatatype(values.dtype,lanes=3),shape=[len(values)],ndim=1)
        self.stage.write_attribute(q,attribute,ordinal=self.ordinal,tensors=tensor,
                                  is_array=True,semantic=semantic).wait()

    def write_colors(self,name,attribute,values):
        q,n=self.queries[name];values=np.ascontiguousarray(values,dtype=np.float32).reshape(n,3)
        tensor=self.ov.make_dltensor(values,dtype=self.ov.numpy_to_dldatatype(values.dtype,lanes=3),shape=[n],ndim=1)
        self.stage.write_attribute(q,attribute,ordinal=self.ordinal,tensors=tensor,is_array=False).wait()

    def write_floats(self,name,attribute,values):
        q,n=self.queries[name]
        values=np.ascontiguousarray(values,dtype=np.float32).reshape(n)
        self.stage.write_attribute(q,attribute,ordinal=self.ordinal,tensors=values,is_array=False).wait()

    def write_tokens(self,name,attribute,values):
        q,n=self.queries[name]
        values=np.array([self.paths.intern_token(v) for v in values],dtype=np.uint64)
        self.stage.write_attribute(q,attribute,ordinal=self.ordinal,tensors=values,is_array=False,semantic=self.ov.AttributeSemantic.TOKEN_ID).wait()

    def seal(self):self.stage.advance_write_floor(self.ordinal,self.ov.Scope.ALL).wait()

    def transforms(self):
        """Read committed local matrices by prim identity, resolving SDK row maps."""
        attr=self.paths.intern_token('omni:xform');out={}
        query=self.stage.query(attrs=[attr]);query.wait()
        read=self.stage.read_attributes(query,[attr],self.ov.OrdinalRange.latest(self.ordinal));read.wait()
        try:
            for group in read.groups():
                with group:
                    if not group.tensor_count:continue
                    names=self.paths.get_path_strings(group.prim_list)
                    if group.tensor(0).device.device_type==1:values=group.array(0)
                    else:
                        import warp as wp
                        values=wp.from_dlpack(group.dlpack(0)).numpy()
                    values=values.reshape(-1,4,4)
                    for i in range(group.prim_count):out[names[group.prim_index(i)]]=values[group.data_row_index(i)].tolist()
        finally:
            read.release().wait();query.release().wait()
        return out
    def scalar_values(self,attribute):
        attr=self.paths.intern_token(attribute);out={};query=self.stage.query(attrs=[attr]);query.wait()
        read=self.stage.read_attributes(query,[attr],self.ov.OrdinalRange.latest(self.ordinal));read.wait()
        try:
            for group in read.groups():
                with group:
                    if not group.tensor_count:continue
                    names=self.paths.get_path_strings(group.prim_list)
                    if group.tensor(0).device.device_type==1:values=group.array(0)
                    else:
                        import warp as wp
                        values=wp.from_dlpack(group.dlpack(0)).numpy()
                    for i in range(group.prim_count):out[names[group.prim_index(i)]]=float(values[group.data_row_index(i)])
        finally:read.release().wait();query.release().wait()
        return out

    def close(self):
        for q,_ in self.queries.values():self.stage.release_query(q).wait()
        if self.paths:self.paths.__exit__(None,None,None)
        if self.renderer:self.renderer.detach_ovstage()
        self.stage.destroy()
