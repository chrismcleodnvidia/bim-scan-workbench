"""Viewer navigation using USD camera transforms and native OVStream input.

Interaction conventions follow NVIDIA viewport navigation and the OVRTX viewer
recipe: selection focus, orbit pivot, middle pan, right look/fly, wheel dolly.
"""
import math
import threading
import numpy as np

class FreeCamera:
    def __init__(self,eye=None,target=None):
        self.lock=threading.RLock();self.mode='orbit';self.speed=1.5;self.keys=set();self.buttons=set();self.last=None;self.events=0;self.transition=None;self.drag_origin=None;self.dragged=False
        self.preset(eye or [3.,-.8,2.5],target or [4.6,1.85,.95])

    def release(self):
        with self.lock:self.keys.clear();self.buttons.clear();self.last=None;self.drag_origin=None;self.dragged=False

    def preset(self,eye,target,smooth=False):
        eye=np.asarray(eye,dtype=float);target=np.asarray(target,dtype=float)
        if eye.shape!=(3,) or target.shape!=(3,) or not np.isfinite([eye,target]).all():raise ValueError('Invalid camera pose')
        with self.lock:
            self.release()
            if smooth and hasattr(self,'eye'):self.transition=(self.eye.copy(),self.pivot.copy(),eye,target,0.)
            else:self.transition=None;self.eye=eye.copy();self.pivot=target.copy();self._angles()

    def _angles(self):
        forward=self.pivot-self.eye;self.distance=max(.05,float(np.linalg.norm(forward)))
        self.yaw=math.atan2(forward[1],forward[0]);self.pitch=float(np.clip(math.atan2(forward[2],np.linalg.norm(forward[:2])),-1.5533,1.5533))

    def basis(self):
        cp=math.cos(self.pitch);f=np.array([cp*math.cos(self.yaw),cp*math.sin(self.yaw),math.sin(self.pitch)])
        r=np.array([math.sin(self.yaw),-math.cos(self.yaw),0.]);return f,r,np.cross(r,f)

    def configure(self,mode=None,speed=None):
        with self.lock:
            if mode is not None:
                if mode not in ['orbit','fly','walk']:raise ValueError('Unknown navigation mode')
                self.mode=mode;self.release()
            if speed is not None:
                if not math.isfinite(speed) or not .05<=speed<=20:raise ValueError('Invalid fly speed')
                self.speed=speed

    def frame(self,bounds,smooth=True):
        lo,hi=np.asarray(bounds,dtype=float)
        if not np.isfinite([lo,hi]).all() or np.any(hi<lo):raise ValueError('Invalid focus bounds')
        with self.lock:
            f,r,u=self.basis();center=(lo+hi)/2
            corners=np.array([[x,y,z] for x in [lo[0],hi[0]] for y in [lo[1],hi[1]] for z in [lo[2],hi[2]]])-center
            distance=max(.3,float(max(np.max(np.abs(corners@r)/(36/56)-corners@f),np.max(np.abs(corners@u)/(20.25/56)-corners@f)))*1.15)
            self.mode='orbit';self.preset(center-f*distance,center,smooth=smooth)

    def rotate(self,dx,dy,orbit):
        self.transition=None;self.yaw-=dx*.004;self.pitch=float(np.clip(self.pitch-dy*.004,-1.5533,1.5533))
        if orbit:self.eye=self.pivot-self.basis()[0]*self.distance
        else:self.pivot=self.eye+self.basis()[0]*self.distance

    def pan(self,dx,dy):
        self.transition=None;_,r,u=self.basis();delta=(-dx*r+dy*u)*max(.001,self.distance*.001)
        if self.mode=="walk":delta[2]=0
        self.eye+=delta;self.pivot+=delta

    def zoom(self,steps):
        self.transition=None;steps=float(np.clip(steps,-10,10));f=self.basis()[0]
        if self.mode=='orbit':self.distance=float(np.clip(self.distance*math.exp(-steps*.12),.05,10000));self.eye=self.pivot-f*self.distance
        elif self.mode!='walk':
            delta=f*steps*self.speed*.25;self.eye+=delta;self.pivot+=delta

    def input_handler(self,ov,on_action=None):
        self.right_button_code=ov.MouseButton.RIGHT
        def handle(event):
            action=None
            with self.lock:
                self.events+=1
                if event.type==ov.InputEventType.KEYBOARD:
                    k=event.keyboard;down=k.key_state==ov.KeyState.DOWN
                    if down:
                        fresh=k.key_code not in self.keys;self.keys.add(k.key_code)
                        if fresh and k.key_code in [70,72] and on_action:action='focus' if k.key_code==70 else 'home'
                    else:self.keys.discard(k.key_code)
                elif event.type==ov.InputEventType.MOUSE:
                    m=event.mouse
                    if m.type==ov.MouseEventType.BUTTON:
                        if m.button_state==ov.KeyState.DOWN:self.buttons.add(m.data);self.drag_origin=(m.x,m.y);self.dragged=False
                        else:self.buttons.discard(m.data)
                        self.last=(m.x,m.y)
                    elif m.type==ov.MouseEventType.MOVE:
                        if self.last and self.buttons:
                            if self.drag_origin and math.hypot(m.x-self.drag_origin[0],m.y-self.drag_origin[1])>4:self.dragged=True
                            if self.dragged:
                                dx=m.x-self.last[0];dy=m.y-self.last[1]
                                if ov.MouseButton.MIDDLE in self.buttons or (16 in self.keys and ov.MouseButton.LEFT in self.buttons):self.pan(dx,dy)
                                elif ov.MouseButton.RIGHT in self.buttons:self.rotate(dx,dy,False)
                                elif ov.MouseButton.LEFT in self.buttons:self.rotate(dx,dy,self.mode=='orbit' or 18 in self.keys)
                        self.last=(m.x,m.y)
                    elif m.type==ov.MouseEventType.WHEEL:self.zoom(m.scroll_y)
            if action:on_action(action)
        return handle

    def matrix(self,dt):
        with self.lock:
            f,r,u=self.basis();k=self.keys
            # Native button enums are IntEnum values; right-button state is set by the handler.
            flying=True # WASD translates the camera in every mode; orbit remains available by dragging.
            direction=np.zeros(3)
            if flying:
                direction=f*((87 in k or 38 in k)-(83 in k or 40 in k))+r*((68 in k or 39 in k)-(65 in k or 37 in k))
                direction+=np.array([0.,0.,float((69 in k or 33 in k)-(81 in k or 34 in k))])
            if self.mode=="walk":direction[2]=0
            length=np.linalg.norm(direction)
            if length:
                self.transition=None;delta=direction/length*min(dt,.1)*self.speed*(3 if 16 in k else .25 if 17 in k else 1);self.eye+=delta;self.pivot+=delta
            elif self.transition:
                a,b,c,d,t=self.transition;t=min(1.,t+max(0,dt)/.35);u_=t*t*(3-2*t);self.eye=a+(c-a)*u_;self.pivot=b+(d-b)*u_;self._angles();self.transition=None if t>=1 else (a,b,c,d,t)
            f,r,u=self.basis();m=np.eye(4);m[0,:3]=r;m[1,:3]=u;m[2,:3]=-f;m[3,:3]=self.eye
            if not np.isfinite(m).all():raise ValueError('Non-finite camera transform')
            return m

    def state(self):
        with self.lock:return dict(position=self.eye.tolist(),pivot=self.pivot.tolist(),distance=self.distance,yaw=self.yaw,pitch=self.pitch,input_events=self.events,mode=self.mode,speed_mps=self.speed,transitioning=self.transition is not None)
