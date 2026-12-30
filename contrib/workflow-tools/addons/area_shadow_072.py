bl_info={'name':'Area Light Update','version':(1,1,18),'blender':(5,2,0),'category':'Lighting','description':'Area Light for Cycles. Solid perspective lighting, shadow strength, Project, GI, distance fade, photometric units, mesh emitters and Gobo. EXR export requires Live Render Viewer.'}
import bpy,sys,struct,traceback,numpy as np
from pathlib import Path
from datetime import datetime
def drive(data,prop,src,expr,paths,index=-1):
 d=data.driver_add(prop,index).driver
 d.type='SCRIPTED'
 for n,path in paths.items():
  var=d.variables.new();var.name=n;var.type='SINGLE_PROP'
  var.targets[0].id=src;var.targets[0].data_path=path
 d.expression=expr

# Blenda 4D already omits b4d_internal rows from its Object Manager.
# Identify our own helpers by owner and role, never by their names.
def _owner14(o):
 if o is None or o.type!='LIGHT' or o.data.type!='AREA':return None
 parent=o.parent
 if parent is None or parent.type!='LIGHT' or parent.data.type!='AREA':return None
 if o.get('_as82_ray') in ('visible_glossy','visible_transmission','visible_volume_scatter') and o.get('_as82_master')==parent:
  if parent.get('as6_helper'):return _owner14(parent)
  if parent.get('as6_fill') and 'as6_t' in parent:return parent
 if o.get('as6_helper') and o.get('as6_source')==parent and parent.get('as6_fill')==o and 'as6_t' in parent:return parent
 return None

def _internal14(o):
 if not o.get('b4d_internal') and o.is_editable and _owner14(o) is not None:
  o['b4d_internal']=True

def _om_tree14(ob):
 # Keep a real child visible even if it was parented directly to a
 # helper in Blender's native Outliner. Never change the actual parent.
 p=ob.parent
 if p is not None and p.type=='LIGHT' and p.get('b4d_internal'):
  owner=_owner14(p)
  if owner is not None:return (owner,None)
 return None

def _om_hook14(mod):
 # This extension point only handles user objects parented to internals.
 tree=getattr(sys.modules.get(mod.__name__.rsplit('.',1)[0]+'.managers'),'OM_TREE',None)
 if isinstance(tree,list) and _om_tree14 not in tree:tree.append(_om_tree14)

def _om_unhook14():
 for k,mod in tuple(sys.modules.items()):
  if k.endswith('.blenda4d.managers'):
   tree=getattr(mod,'OM_TREE',None)
   if isinstance(tree,list) and _om_tree14 in tree:tree.remove(_om_tree14)

def make(l):
 h=bpy.data.objects.new('AS6 Fill | '+l.name,l.data.copy())
 h.data.animation_data_clear()
 l.users_collection[0].objects.link(h)
 for field in FIELDS:setattr(h.light_linking,field,getattr(l.light_linking,field))
 h.parent=l;h.hide_select=True;h.data.use_shadow=False;h.lightgroup=l.lightgroup
 l['as6_fill']=h;h['as6_source']=l;h['as6_helper']=True
 _internal14(h)
 for d,expr in [(l.data,'p*(1-t)'),(h.data,'p*t')]:
  d.driver_remove('energy')
  drive(d,'energy',l,expr,{'p':'["as6_power"]','t':'["as6_t"]'})
 for i in range(3):drive(h.data,'color',l,'v',{'v':f'data.color[{i}]'},i)
 for prop in ('size','size_y','spread','diffuse_factor','specular_factor','transmission_factor','volume_factor','exposure','temperature'):
  if hasattr(l.data,prop):drive(h.data,prop,l,'v',{'v':'data.'+prop})
 return h
def members(s):
 return [l for l in s.objects if 'as6_t' in l and l.type=='LIGHT' and l.data.type=='AREA']
def group(l,vl,requested):
 name=requested[:48] or 'Area'
 i=1
 while vl.lightgroups.get(name):
  i+=1;name=requested[:46]+' '+str(i)
 l.lightgroup=vl.lightgroups.add(name=name).name
 l['as6_owned']=l.lightgroup
 panel=camera117_panel(l)
 if panel:panel.lightgroup=l.lightgroup
def pair(s,l,vl,channels_only=False):
 if l.get('_al16_channels') and l.get('as6_fill') and not channels_only:
  if not l.data.use_shadow:raise ValueError('Enable Cast Shadows first')
  del l['_al16_channels']
  if not l.lightgroup:
   group(l,vl,l.name)
   for part in _sources15(l):part.lightgroup=l.lightgroup
  l.update_tag()
  return l['as6_fill']
 if s.get('as7_layers'):raise ValueError('Pair before setup')
 if 'as6_t' in l or l.get('as6_helper'):raise ValueError('Already paired')
 if l.type!='LIGHT' or l.data.type!='AREA' or l.data.animation_data or (not channels_only and not l.data.use_shadow):raise ValueError('Fractional contributions require unanimated Area data' if channels_only else 'Select an unanimated Area with Cast Shadow on')
 if l.data.node_tree:
  nt=l.data.node_tree
  if sum(n.type=='EMISSION' for n in nt.nodes)!=1:raise ValueError('Pairing requires one top-level Emission node')
  if any(nt.nodes.get(key) for key in ('AL113 Strength','AL113 Gain')):raise ValueError('Use the original paired Area light or a clean light graph')
 if l.data.users>1:l.data=l.data.copy()
 if channels_only:l['_al16_channels']=True
 elif not l.lightgroup:group(l,vl,l.name)
 elif not vl.lightgroups.get(l.lightgroup):vl.lightgroups.add(name=l.lightgroup)
 l['as6_power']=float(l.data.energy);l['as6_t']=0.
 l.id_properties_ui('as6_t').update(min=0.,max=1.,subtype='FACTOR')
 l.id_properties_ui('as6_power').update(min=0.,soft_max=5000.)
 h=make(l)
 stabilize(l)
 if l.al116_gobo.enabled:gobo_sync(l)
 if l.al117_ray.enabled:ray117_sync(l)
 if l.get('_al15_mode'):_mask15(l,True,s)
 if l.get('_al15_active'):_mesh_sync15(l)
 return h
def sync(s,vl):
 objects=tuple(s.objects)
 lamp_order=[o for o in objects if o.type=='LIGHT']
 lamps=set(lamp_order)
 main=[l for l in lamp_order if 'as6_t' in l and l.data.type=='AREA']
 _sync15(s,lamp_order,objects)
 for l in main:
  h=l.get('as6_fill')
  if not h or h.parent!=l or h not in lamps:
   if h and h.parent!=l:
    l.data=l.data.copy()
    group(l,vl,l.lightgroup or l.name)
   h=make(l)
  stabilize(l)
  profiles116(l)
  if l.al116_gobo.enabled:gobo_sync(l)
  if l.al117_ray.enabled:ray117_sync(l)
  for field in ('receiver_collection','blocker_collection'):
   value=getattr(l.light_linking,field)
   if getattr(h.light_linking,field)!=value:setattr(h.light_linking,field,value)
  for obj,src,attrs in [(h,l,['lightgroup','hide_viewport','visible_diffuse','visible_glossy','visible_transmission','visible_volume_scatter','visible_camera','visible_shadow']),(h.data,l.data,['shape','normalize','use_temperature']),(h.data.cycles,l.data.cycles,['use_multiple_importance_sampling'])]:
   for attr in attrs:
    if hasattr(src,attr) and getattr(obj,attr)!=getattr(src,attr):setattr(obj,attr,getattr(src,attr))
  if h.get('as6_owned')!=l.get('as6_owned',''):h['as6_owned']=l.get('as6_owned','')
 memberships={}
 lamps=[o for o in s.objects if o.type=='LIGHT']
 present=set(lamps)
 fills=[h for h in lamps if h.get('as6_helper') and not h.library]
 for p in lamps:
  if not p.get('_as82_ray'):continue
  src=p.get('_as82_master')
  # Retire the children of a stale fill during the same synchronization.
  owner=src.get('as6_source') if src and src.get('as6_helper') else None
  stale=src and src.get('as6_helper') and not src.library and len(src.users_scene)==1 and (not owner or owner not in main or owner.get('as6_fill')!=src)
  if src and src in present and not stale:sync_part(p,src,memberships)
  elif not p.library and len(p.users_scene)==1:remove_part(p)
 main=set(main)
 for h in fills:
  l=h.get('as6_source')
  if l and l in main and l.get('as6_fill')==h:continue
  name=h.get('as6_owned','')
  if len(h.users_scene)>1:continue
  remove_part(h)
  if name and vl.lightgroups.get(name) and not any(o.lightgroup==name for o in s.objects) and not (s.world and s.world.lightgroup==name):
   prev=vl.active_lightgroup_index
   vl.active_lightgroup_index=vl.lightgroups.find(name)
   bpy.ops.scene.view_layer_remove_lightgroup()
   if len(vl.lightgroups):vl.active_lightgroup_index=min(prev,len(vl.lightgroups)-1)
busy=False
# The local 1.1.10 viewer created sampling lights to compensate for
# offset helpers. The owned native energy rig uses Cycles isolation directly.
_view12=None
def _restore_view12():
 global _view12
 _unhook_menu16()
 if _view12:
  viewer,patches=_view12
  for key,original,ours in patches:
   if getattr(viewer,key,None) is ours:setattr(viewer,key,original)
  _view12=None

def _install_view12():
 global _view12
 viewer=sys.modules.get('dome_live_local')
 if _view12:
  prev,patches=_view12
  if prev is viewer and all(getattr(prev,key,None) is ours for key,old,ours in patches):return
  _restore_view12()
 if not viewer or getattr(viewer,'bl_info',{}).get('version')!=(1,1,10):return
 original=getattr(viewer,'_sync_samplers',None)
 free=getattr(viewer,'_free_samplers',None)
 if any(getattr(fn,'__module__',None)!=viewer.__name__ for fn in (original,free)):return
 def clear_sampler():
  had_objects=bool(viewer._sampler_objects)
  free()
  # Older rigs can retain the viewer's original proxies. When switching
  # groups, refresh stale layer bases before isolate() iterates them.
  if had_objects and viewer.solo and not bpy.app.is_job_running('RENDER'):
   ctx=bpy.context
   if ctx.area and ctx.area.type=='VIEW_3D' and ctx.view_layer:
    ctx.view_layer.update()
 def live_sampler(scene,layer,space):
  if viewer.solo and space.local_view:
   for ob in layer.objects:
    if not ob or ob.type!='MESH' or not (ob.get('_al16_dual') or ob.get('_al16_part') or ob.get('_al15_lamp') or ob.get('_al117_camera_surface')):continue
    visible=ob.lightgroup==viewer.solo['name']
    if ob.local_view_get(space)!=visible:ob.local_view_set(space,visible)
  if not viewer.solo or not space.local_view or viewer._sampler_objects:
   return original(scene,layer,space)
  native=False
  lamps=[]
  for ob in layer.objects:
   if ob is None or ob.type!='LIGHT':continue
   if ob.get('as6_helper') or ob.get('_as82_ray'):
    main=ob.get('as6_source') or ob.get('_as82_master')
    if main and main.get('as6_helper'):main=main.get('as6_source')
    if not main or main.get('_al1111_owner')!=main or main.get('_al119_owner')!=main:
     return original(scene,layer,space)
    native=True
   lamps.append(ob)
  if not native:return original(scene,layer,space)
  name=viewer.solo['name']
  for ob in lamps:
   visible=ob.lightgroup==name
   if ob.local_view_get(space)!=visible:ob.local_view_set(space,visible)
 patches=(('_sync_samplers',original,live_sampler),('_free_samplers',free,clear_sampler))
 for key,old,fn in patches:setattr(viewer,key,fn)
 global _menu16
 _menu16=_hook_menu16(viewer)
 _view12=(viewer,patches)



def tick():
 try:_install_view12();install_ui()
 except Exception:traceback.print_exc()
 try:project_tick()
 except Exception:traceback.print_exc()
 try:
  if not busy and bpy.context.window and not bpy.app.is_job_running('RENDER') and bpy.context.scene:sync(bpy.context.scene,bpy.context.view_layer)
 except Exception:traceback.print_exc()
 return .35
def build(items,f,extract):
 def attr(k,t,b):return k+b'\0'+t+b'\0'+struct.pack('<I',len(b))+b

 H,_,w=next(iter(items.values())).shape
 ch={key+'.'+c:a[:,i,:] for key,a in items.items() for i,c in enumerate('BGR')}
 names=sorted(ch)
 box=struct.pack('<4i',0,0,w-1,H-1)
 head=struct.pack('<II',20000630,2)+attr(b'channels',b'chlist',b''.join(c.encode()+bytes([0])+struct.pack('<4i',2,0,1,1) for c in names)+b'\0')
 head+=attr(b'compression',b'compression',b'\0')+attr(b'dataWindow',b'box2i',box)+attr(b'displayWindow',b'box2i',box)+attr(b'lineOrder',b'lineOrder',b'\0')
 head+=attr(b'pixelAspectRatio',b'float',struct.pack('<f',1))+attr(b'screenWindowCenter',b'v2f',bytes(8))+attr(b'screenWindowWidth',b'float',struct.pack('<f',1))+b'\0'

 size=w*4*len(ch)
 with f.open('wb') as h:
  h.write(head)
  (np.arange(H,dtype='<u8')*(8+size)+len(head)+8*H).tofile(h)
  for y in range(H):
   h.write(struct.pack('<ii',y,size))
   for n in names:h.write(ch[n][y].tobytes())
 for k,a in items.items():assert np.array_equal(extract(f,k),a)

def exact(s,vl,r):
 global busy
 if s.get('as7_layers'):return mixed(s,vl,r,sys.modules.get('dome_live_local'))
 v=sys.modules.get('dome_live_local')
 if not v:raise ValueError('Enable Live Render Viewer')
 sync(s,vl);ls=members(s)
 if not ls:raise ValueError('No paired Area lights')
 for l in ls:
  if not vl.lightgroups.get(l.lightgroup) or any(o!=l.al15_mesh and not (o.get('_al16_dual') and o.get('_al16_lamp')==l) and not (o.get('_al16_part') and o.get('_al16_source')==l.al15_mesh) and o.lightgroup==l.lightgroup and o not in (l,l['as6_fill']) and o not in channel_parts(l) and not (o.parent==l and o.get('_al117_camera_surface')) for o in s.objects) or (s.world and s.world.lightgroup==l.lightgroup):raise ValueError('Each pair needs a unique Light Group')
 r.mkdir(exist_ok=False,parents=True)
 ts=[l['as6_t'] for l in ls]
 prior_full=[l.get('as7_full',0.) for l in ls]
 prefix=vl.name+'.Combined'
 busy=True
 try:
  # Force one branch at a time. No mutation of a keyframed Cast Shadows switch.
  for x in [0,1]:
   for l in ls:l['as7_full']=float(2+x);l.update_tag()
   for l in ls:
    for p in channel_parts(l):sync_part(p,p.parent)
   vl.update()
   if 'FINISHED' not in bpy.ops.render.render(scene=s.name):raise RuntimeError('Cancelled')
   v.snapshot(s,r/(str(x)+'.exr'))
 finally:
  try:
   for l,full in zip(ls,prior_full):
    l['as7_full']=full;l.update_tag()
   for l in ls:
    for p in channel_parts(l):sync_part(p,p.parent)
  finally:
   busy=False;vl.update()
 def read(x,k):return v.extract(r/(str(x)+'.exr'),k)
 out={prefix:read(0,prefix).astype(np.float64)}
 for gr in vl.lightgroups:
  k=prefix+'_'+gr.name;a=read(0,k)
  t=next((t for l,t in zip(ls,ts) if l.lightgroup==gr.name),0.)
  out[k]=a*(1-t)+read(1,k)*t
  out[prefix]+=out[k].astype(np.float64)-a
 out[prefix]=out[prefix].astype('<f4')
 build(out,r/'Precise.exr',v.extract)
 # Two valid group names can map to the same Windows filename.
 used=set()
 for k,a in out.items():
  stem=bpy.path.clean_name(k)
  name=stem
  idx=1
  while name.casefold() in used:
   idx+=1;name=stem+'_'+str(idx)
  used.add(name.casefold())
  v.standalone(r/(name+'.exr'),a)
 a=out[prefix];hh,_,ww=a.shape
 im=bpy.data.images.new('Area Precise',ww,hh,float_buffer=True)
 try:
  p=np.ones((hh,ww,4),np.float32);p[:,:,:3]=a[::-1,::-1,:].transpose(0,2,1)
  im.pixels.foreach_set(p.ravel());im.update()
  if s.render.image_settings.file_format=='PNG':im.save_render(str(r/'Precise.png'),scene=s)
 finally:bpy.data.images.remove(im)
 return out

from bpy.app.handlers import persistent
def mode(s,full):
 if not s.get('as7_layers'):return
 for l in members(s):
  l['as7_full']=float(full);l.update_tag()
@persistent
def begin(s,*args):
 _end12()
 memberships={}
 project_refresh116(s)
 _sync15(s,[o for o in s.objects if o.type=='LIGHT'])
 if not busy:
  for l in members(s):
   h=l.get('as6_fill')
   if h and h.parent==l:
    stabilize(l)
    profiles116(l)
    for field in ('hide_viewport','visible_shadow','visible_camera','lightgroup'):
     if getattr(h,field)!=getattr(l,field):setattr(h,field,getattr(l,field))
    if l.al116_gobo.enabled:gobo_sync(l)
    if l.al117_ray.enabled:ray117_sync(l)
    for field in ('receiver_collection','blocker_collection'):
     value=getattr(l.light_linking,field)
     if getattr(h.light_linking,field)!=value:setattr(h.light_linking,field,value)
    for p in channel_parts(l):sync_part(p,p.parent,memberships)
    for k in channels.values():
     if getattr(h,k)!=getattr(l,k):setattr(h,k,getattr(l,k))
 if s.get('as7_layers'):
  mode(s,True)
@persistent
def end(s,*args):mode(s,False)
def setup(s,vl):
 if any(len(l.users_collection)!=1 or len(l.users_scene)!=1 for l in members(s)) or bpy.data.scenes.get(s.name)!=s:raise ValueError('Use local lights in one collection')
 if s.compositing_node_group or len(s.view_layers)!=1 or s.render.engine!='CYCLES':raise ValueError('Use a single Cycles layer with no compositor')
 sync(s,vl)
 lights=sorted(members(s),key=lambda l:l.lightgroup)
 if not lights:raise ValueError('No split lights')
 for l in lights:
  if not vl.lightgroups.get(l.lightgroup) or any(o!=l.al15_mesh and not (o.get('_al16_dual') and o.get('_al16_lamp')==l) and not (o.get('_al16_part') and o.get('_al16_source')==l.al15_mesh) and o.lightgroup==l.lightgroup and o not in (l,l['as6_fill']) and o not in channel_parts(l) and not (o.parent==l and o.get('_al117_camera_surface')) for o in s.objects) or (s.world and s.world.lightgroup==l.lightgroup):raise ValueError('Use unique groups')
 layers=[];cols=[]
 for j,name in enumerate(['AS Blocked','AS Clear']):
  coll=bpy.data.collections.new(name)
  s.collection.children.link(coll);cols.append(coll)
  for l in lights:
   o=l if not j else l['as6_fill']
   prev=list(o.users_collection)
   coll.objects.link(o)
   for old in prev:old.objects.unlink(o)
  for l in lights:
   for p in channel_parts(l):sync_part(p,p.parent)
  layer=s.view_layers.new(name)
  layers.append(layer)
  for g in vl.lightgroups:
   if not layer.lightgroups.get(g.name):layer.lightgroups.add(name=g.name)
 for j,layer in enumerate(layers):
  layer.layer_collection.children[cols[1-j].name].exclude=True
  layer.update()
 vl.use=False
 s['as7_layers']=True
 for l in lights:
  l['as7_full']=0.
  if l.get('_al113_owner')==l:continue
  for obj,expr in ((l,'p*(1-t)'),(l['as6_fill'],'p*t')):
   obj.data.driver_remove('energy')
   drive(obj.data,'energy',l,'p if full else '+expr,{'p':'["as6_power"]','t':'["as6_t"]','full':'["as7_full"]'})
 tr=bpy.data.node_groups.new('Area Final','CompositorNodeTree')
 s.compositing_node_group=tr
 tr.interface.new_socket(name='Image',in_out='OUTPUT',socket_type='NodeSocketColor')
 def node(t,x,y):
  n=tr.nodes.new(t);n.location=(x,y);return n
 link=tr.links.new
 refs=[]
 for j,layer in enumerate(layers):
  n=node('CompositorNodeRLayers',-650,500-950*j);n.scene=s;n.layer=layer.name
  refs.append(n)
 acc=refs[0].outputs['Image']
 for i,l in enumerate(lights):
  k='Combined_'+l.lightgroup
  d=node('ShaderNodeVectorMath',-250,250-i*230);d.operation='SUBTRACT'
  link(refs[1].outputs[k],d.inputs[0]);link(refs[0].outputs[k],d.inputs[1])
  n=node('ShaderNodeMix',i*240,500)
  n.data_type='RGBA';n.blend_type='ADD';n.clamp_result=False
  n.label=l.lightgroup
  link(acc,n.inputs[6]);link(d.outputs[0],n.inputs[7])
  drive(n.inputs[0],'default_value',l,'t',{'t':'["as6_t"]'})
  acc=n.outputs[2]
 link(acc,node('NodeGroupOutput',len(lights)*240,500).inputs[0])
 s.render.compositor_device='CPU'
 if hasattr(s.render,'use_compositing'):s.render.use_compositing=True
 vl.update()
class AS7_OT_setup(bpy.types.Operator):
 bl_idname='as7.setup'
 bl_label='Prepare two-layer F12 (test copy only)'
 bl_options={'UNDO','REGISTER'}
 def execute(self,c):
  try:setup(c.scene,c.view_layer)
  except Exception as e:self.report({'ERROR'},str(e));return {'CANCELLED'}
  return {'FINISHED'}

def mixed(s,vl,r,v):
 if not v:raise ValueError('Enable Live Render Viewer')
 if vl.name in {'AS Clear','AS Blocked'}:raise ValueError('Select original preview layer')
 if not s.compositing_node_group:raise ValueError('Missing compositor')
 ts={n.label:n.inputs[0].default_value for n in s.compositing_node_group.nodes if n.bl_idname=='ShaderNodeMix' and n.label}
 if set(ts)!={l.lightgroup for l in members(s)}:raise ValueError('Light layout changed. Rebuild from the pre-setup scene.')
 r.mkdir(exist_ok=False,parents=True)
 raw=r/'References.exr'
 v.snapshot(s,raw)
 def read(layer,k=''):return v.extract(raw,'AS '+layer+'.Combined'+k)
 key=vl.name+'.Combined'
 result={key:read('Blocked').astype('d')}
 for g in vl.lightgroups:
  suffix='_'+g.name
  base=read('Blocked',suffix)
  diff=(read('Clear',suffix)-base)*ts.get(g.name,0.)
  result[key+suffix]=base+diff
  result[key]+=diff
 result[key]=result[key].astype('<f4')
 image=v.extract(raw,'Composite.Combined')
 if not np.allclose(image,result[key],rtol=2e-5,atol=2e-5):raise ValueError('Result changed. Render again before export.')
 build(result,r/'Precise.exr',v.extract)
 for i,(k,x) in enumerate(result.items()):v.standalone(r/(str(i)+'_'+bpy.path.clean_name(k)+'.exr'),x)
 return result

class AS6_OT_export(bpy.types.Operator):
 bl_idname='as6.export'
 bl_label='Precise EXR (2 renders)'
 directory:bpy.props.StringProperty(subtype='DIR_PATH')
 def invoke(self,c,event):
  c.window_manager.fileselect_add(self);return {'RUNNING_MODAL'}
 def execute(self,c):
  try:
   r=Path(bpy.path.abspath(self.directory))/datetime.now().strftime('Area %Y%m%d-%H%M%S')
   exact(c.scene,c.view_layer,r)
   self.report({'INFO'},str(r/'Precise.exr')+('' if c.scene.get('as7_layers') else ' | Render Result is the unshadowed reference'))
  except Exception as e:self.report({'ERROR'},str(e));return {'CANCELLED'}
  return {'FINISHED'}
class AS6_OT_pair(bpy.types.Operator):
 bl_idname='as6.pair'
 bl_label='Enable Area Shadow Strength'
 bl_options={'UNDO','REGISTER'}
 def execute(self,c):
  ob=locked(c) or area_of(c.object)
  if _mesh17(ob):return {'CANCELLED'}
  try:pair(c.scene,ob,c.view_layer)
  except Exception as exc:self.report({'ERROR'},str(exc));return {'CANCELLED'}
  return {'FINISHED'}
class AS8_OT_group(bpy.types.Operator):
 bl_idname='as8.rename_group'
 bl_label='Light Group'
 bl_options={'UNDO','REGISTER'}
 name:bpy.props.StringProperty(name='Light Group',maxlen=49)
 def invoke(self,c,e):
  l=c.object.get('as6_source') or c.object
  self.name=l.lightgroup or l.name
  return c.window_manager.invoke_props_dialog(self)
 def execute(self,c):
  l=getattr(self,'target',None) or c.object.get('as6_source') or c.object
  s=c.scene;old=l.lightgroup;name=self.name.strip()
  h=l.get('as6_fill')
  if not name or len(name.encode())>48 or any(ch in name for ch in './\\'):
   self.report({'ERROR'},'Use 1-48 bytes without dots or slashes');return {'CANCELLED'}
  layers=list(s.view_layers) if s.get('as7_layers') else [c.view_layer]
  shared=lambda key:bool(key and ((s.world and s.world.lightgroup==key) or any(o not in (l,h,l.al15_mesh) and not (o.get('_al16_dual') and o.get('_al16_lamp')==l) and not (o.get('_al16_part') and o.get('_al16_source')==l.al15_mesh) and o not in channel_parts(l) and o.lightgroup==key for o in s.objects)))
  if shared(name) or (old!=name and any(v.lightgroups.get(name) for v in layers)):
   self.report({'ERROR'},'Choose a new unique name');return {'CANCELLED'}
  rename=bool(old and not shared(old) and (s.get('as7_layers') or l.get('as6_owned')==old))
  tree=s.compositing_node_group if s.get('as7_layers') else None
  if tree and (not rename or any(not v.lightgroups.get(old) for v in layers)):
   self.report({'ERROR'},'Incomplete or shared group in fixed rig');return {'CANCELLED'}
  wires=[(x.from_node,x.to_socket) for x in tree.links if x.from_node.type=='R_LAYERS' and x.from_socket.name=='Combined_'+old] if tree else []
  if tree and len(wires)!=2:
   self.report({'ERROR'},'Cannot safely rename this compositor pass');return {'CANCELLED'}
  def assign(src,dst):
   for v in layers:
    g=v.lightgroups.get(src) if rename else None
    if g:g.name=dst
    elif not v.lightgroups.get(dst):v.lightgroups.add(name=dst)
    v.update_render_passes()
   l.lightgroup=dst
   panel=camera117_panel(l)
   if panel:panel.lightgroup=dst
   if h:h.lightgroup=dst
   for p in channel_parts(l):p.lightgroup=dst
   if l.get('_al16_dual_on'):_dual_sync16(l)
   if l.get('_al15_active'):_mesh_sync15(l)
   if tree:
    for n in tree.nodes:
     if n.type=='R_LAYERS':n.layer=n.layer
     if n.type=='MIX' and n.label==src:n.label=dst
    for n,sock in wires:
     out=n.outputs['Combined_'+dst]
     if not any(x.from_socket==out for x in sock.links):tree.links.new(out,sock)
  try:assign(old,name)
  except Exception as exc:
   if rename:assign(name,old)
   self.report({'ERROR'},str(exc));return {'CANCELLED'}
  if old!=name:
   l['as6_owned']=name
   if h:h['as6_owned']=name
   if old and getattr(s,'dl_pass_name','')==old:s.dl_pass_name=name
  return {'FINISHED'}

# Keep the original transparency track as the sole source of animation and power.
_SHADOW_PATH='["as6_t"]'
# Keep all original ID values and masks current. Only dependency
# notifications from rapid interactive edits may share a deadline.
import time as _time12
_dirty12={}
_size12=(0.,False)

def _large12(now):
 global _size12
 if now>=_size12[0]:
  _size12=(now+.35,len(bpy.data.objects)>=800)
 return _size12[1]

def _key12(lamp):
 return (lamp.as_pointer(),getattr(lamp,'session_uid',0))

def _flush12(*args,force=True):
 now=_time12.perf_counter()
 for key,(lamp,at,retry,deadline) in tuple(_dirty12.items()):
  if not force and now<at:continue
  _dirty12.pop(key,None)
  try:
   if lamp.is_editable and _key12(lamp)==key:lamp.update_tag()
  except ReferenceError:pass  # ID deleted before the next event loop
  except RuntimeError:
   if not force and not retry:_dirty12[key]=(lamp,now+.04,True,now+.04)
   else:traceback.print_exc()
 if _dirty12:
  return max(.001,min(row[1] for row in _dirty12.values())-_time12.perf_counter())

def _commit12():
 return _flush12(force=False)

def _end12(*args):
 _flush12()
 if bpy.app.timers.is_registered(_commit12):bpy.app.timers.unregister(_commit12)

def _notify12(lamp,c=None):
 key=_key12(lamp)
 now=_time12.perf_counter()
 if (not c or not c.area or c.area.type!='PROPERTIES' or not c.scene or
     not c.window or c.scene.tool_settings.use_keyframe_insert_auto or
     (c.screen and c.screen.is_animation_playing) or not _large12(now) or
     bpy.app.is_job_running('RENDER')):
  _dirty12.pop(key,None)
  lamp.update_tag()
  return
 # Give continuous input a hard limit and a short trailing notification.
 prior=_dirty12.get(key)
 deadline=prior[3] if prior else now+.280
 at=min(deadline,now+.105)
 _dirty12[key]=(lamp,at,False,deadline)
 if not bpy.app.timers.is_registered(_commit12):
  bpy.app.timers.register(_commit12,first_interval=max(.001,at-now))
 if c.region:c.region.tag_redraw()
 else:c.area.tag_redraw()

@persistent
def _barrier12(*args):
 global _size12
 _size12=(0.,False)
 _end12()



def strength_read(l):
 return 100.0*(1.0-float(l.get('as6_t',0.0)))

def strength_driven(l):
 return any(fc.data_path==_SHADOW_PATH for fc in getattr(l.animation_data,'drivers',()))

def strength_write(l,v):
 if not l.get('as6_fill') or strength_driven(l):return
 l['as6_t']=(100.0-v)/100.0
 strength_update(l,bpy.context)

def strength_update(l,c):
 if not l.get('as6_fill') or strength_driven(l):return
 if l.get('_al16_partial')!=_partial16(l):distribute114(l,c)
 else:_notify12(l,c)
 sc=getattr(c,'scene',None)
 if not sc or not c.area or c.area.type!='PROPERTIES':return
 ts=sc.tool_settings
 if not ts.use_keyframe_insert_auto or getattr(ts,'use_keyframe_insert_keyingset',False):return
 opts={'INSERTKEY_REPLACE'} if ts.auto_keying_mode=='REPLACE_KEYS' else set()
 if getattr(c.preferences.edit,'use_keyframe_insert_available',False):opts.add('INSERTKEY_AVAILABLE')
 l.keyframe_insert(data_path=_SHADOW_PATH,options=opts)

def strength_field(box,l):
 row=box.row(align=True)
 row.active=l.data.use_shadow and not strength_driven(l)
 row.use_property_decorate=False
 row.prop(l,'al1110_strength',slider=True)
 row.prop_decorator(l,_SHADOW_PATH)

def controls(col,ob):
 if _mesh17(ob):return
 l=ob.get('as6_source') or ob
 box=col.column(align=True)
 if l.get('as6_fill') and not l.get('_al16_channels'):
  strength_field(box,l)

 elif bpy.context.scene.get('as7_layers'):
  box.label(text='Fixed rig: pair before layer setup')
 else:
  box.operator('as6.pair',text='Enable Shadow Strength',icon='LIGHT_AREA')



channels={'diffuse_factor':'visible_diffuse','specular_factor':'visible_glossy','transmission_factor':'visible_transmission','volume_factor':'visible_volume_scatter'}
_parts114={}
_links114={}
def pieces(l):
 key=l.as_pointer()
 cached=_parts114.get(key)
 if cached:
  try:
   if all(o.parent==l and o.get('_as82_master')==l and o.get('_as82_ray') for o in cached):return list(cached)
  except ReferenceError:pass
 result=[o for o in l.children if o.get('_as82_ray') and o.get('_as82_master')==l]
 if len(result)==3:_parts114[key]=tuple(result)
 else:_parts114.pop(key,None)
 return result
def _member1111(c,o,memberships):
 if memberships is None:return c.objects.get(o.name)==o
 ids=memberships.get(c)
 if ids is None:
  ids=memberships[c]=set(c.objects)
 return o in ids

def collections114(o,memberships=None):
 key=o.as_pointer()
 hit=_links114.get(key)
 if hit and hit[0]==o.users:
  try:
   if all(_member1111(c,o,memberships) for c in hit[1]):return hit[1]
  except ReferenceError:pass
 result=frozenset(o.users_collection)
 _links114[key]=(o.users,result)
 return result
def channel_parts(l):
 return pieces(l)+(pieces(l['as6_fill']) if l.get('as6_fill') else [])
def sync_part(p,src,memberships=None,creating=False):
 _internal14(p)
 # A coincident analytic lamp can win a BSDF hit even for an excluded
 # lobe. Only the primary layer, prioritized for sharp reflection, owns
 # BSDF intersections. Other energy layers remain in the Cycles Light Tree.
 if p.data.cycles.use_multiple_importance_sampling:p.data.cycles.use_multiple_importance_sampling=False
 for attr in ('lightgroup','hide_viewport','visible_shadow'):
  if getattr(p,attr)!=getattr(src,attr):setattr(p,attr,getattr(src,attr))
 for attr in ('shape','normalize','use_temperature','use_shadow_jitter'):
  if hasattr(src.data,attr) and getattr(p.data,attr)!=getattr(src.data,attr):setattr(p.data,attr,getattr(src.data,attr))
 for k in ('receiver_collection','blocker_collection'):
  if getattr(p.light_linking,k)!=getattr(src.light_linking,k):setattr(p.light_linking,k,getattr(src.light_linking,k))
 have=frozenset() if creating else collections114(p,memberships)
 want=collections114(src,memberships)
 if have!=want:
  for coll in want-have:coll.objects.link(p)
  for coll in have-want:coll.objects.unlink(p)
  if memberships is not None:
   for coll in have^want:memberships.pop(coll,None)
  _links114[p.as_pointer()]=(p.users,want)
def remove_part(p):
 d=p.data
 bpy.data.objects.remove(p,do_unlink=True)
 if d.users==0:bpy.data.lights.remove(d)
# In native mode apply the interval weights to physical lamp energies.
# When the four channels are at unity only the parent and its clear fill
# emit. This gives the Light Tree the same weights as the two-lamp rig.
def stable_weight(d,l,ray,fill):
 for key in ('_al116_auto','_al117_ray_auto'):
  if d.get(key):del d[key]
 d.driver_remove('energy')
 paths={'v':'["_al114_'+ray+'"]','t':'["as6_t"]','full':'["as7_full"]','cast':'data.use_shadow'}
 # Full 1 renders both compositor layers, 2 and 3 select exact references.
 split='(0 if full=='+('2' if fill else '3')+' else 1 if full else '+('t*cast' if fill else '(1-t*cast)')+')'
 paths['surface']='["_al16_surface_'+ray+'"]'
 direct='0' if fill else '1'
 power='p*v*('+direct+' if surface and not full and cast and 0<t<1 else '+split+')'
 drive(d,'energy',l,power,dict(paths,p='["as6_power"]'))
 d.use_nodes=True
 tree=d.node_tree
 emit=next(n for n in tree.nodes if n.type=='EMISSION')
 gain=tree.nodes.get('AL113 Gain')
 if not gain:
  x,y=emit.location
  def new(kind,name,dx,dy):
   n=tree.nodes.new(kind);n.name=n.label=name;n.location=(x+dx,y+dy);return n
  path=new('ShaderNodeLightPath','AL113 Path',-900,-350)
  neg=new('ShaderNodeMath','AL113 Negative Distance',-680,-350);neg.operation='MULTIPLY'
  neg.inputs[1].default_value=-1
  tree.links.new(path.outputs['Ray Length'],neg.inputs[0])
  # Ray length is non-negative, so max(-distance, weight) is exactly
  # weight, including zero. Retain a shader evaluation for zero energy.
  gain=new('ShaderNodeMath','AL113 Gain',-460,-350);gain.operation='MAXIMUM'
  tree.links.new(neg.outputs[0],gain.inputs[0])
  mul=new('ShaderNodeMath','AL113 Strength',-225,-200);mul.operation='MULTIPLY'
  socket=emit.inputs['Strength']
  if socket.is_linked:tree.links.new(socket.links[0].from_socket,mul.inputs[0])
  else:mul.inputs[0].default_value=socket.default_value
  tree.links.new(gain.outputs[0],mul.inputs[1]);tree.links.new(mul.outputs[0],socket)
 value=gain.inputs[1];value.driver_remove('default_value')
 # Old files may have a compensating driver here. Energy now lives on the lamp.
 value.default_value=1.0

def _partial16(l):
 return 0.<float(l.get('as6_t',0.))<1.

def native117(values,split=False):
 # A glossy ray can hit only one co-located source. Sharing the same
 # channel between several lights made mirror highlights lose energy.
 order=dict.fromkeys(values[i] for i in (1,2,0,3))
 bands=((1,2),(0,3)) if split else ((0,1,2,3),)
 parts=[]
 for band in bands:
  for v in order:
   mask=tuple(i in band and x==v for i,x in enumerate(values))
   if v>0. and any(mask):parts.append((v,mask))
 return parts+[(0.,(False,)*4)]*(4-len(parts))

def distribute114(l,context=None):
 keys=tuple(channels.values())
 values=[float(l['_as82_'+k]) for k in keys]
 split=_partial16(l)
 dual=_dual_sync16(l)
 if dual:values[1]=values[2]=0.
 parts=native117(values,split)
 if dual:
  # Keep both physical paths free of coincident analytic intersections.
  parts=[(0.,(False,)*4)]+parts[:3]
 if l.get('_al16_partial')!=split:l['_al16_partial']=split
 for src in (l,l['as6_fill']):
  layers={p['_as82_ray']:p for p in pieces(src)}
  layers[keys[0]]=src
  for k,(value,mask) in zip(keys,parts):
   ob=layers[k]
   if ob!=src and ob.location.z:ob.location.z=0.0
   surface=bool(split and (mask[1] or mask[2]))
   if l.get('_al16_surface_'+k)!=surface:l['_al16_surface_'+k]=surface
   if l.get('_al114_'+k)!=value:l['_al114_'+k]=value
   for ray,on in zip(keys,mask):
    if getattr(ob,ray)!=on:setattr(ob,ray,on)
 _notify12(l,context)

def link_animation1111(l):
 # Only generated helpers get these drivers. This also covers render(animation=True)
 # while timers are suspended, including when the first frame is hidden.
 fill=l['as6_fill']
 for h in [fill]+channel_parts(l):
  h.driver_remove('hide_render')
  drive(h,'hide_render',l,'v',{'v':'hide_render'})
  if h.parent==l and h!=fill:
   h.data.driver_remove('use_shadow')
   drive(h.data,'use_shadow',l,'v',{'v':'data.use_shadow'})
 l['_al1111_owner']=l

def mark_native119(l):
 link_animation1111(l)
 # Retire saved switches only once every old lamp and node driver is replaced.
 for key in ('al117_fixed','_al117_fixed','_al117_owner','_al116_binary'):
  if key in l:del l[key]
 l['_al119_owner']=l
 l['_al16_owner']=l
 l.update_tag()

def stabilize(l):
 h=l.get('as6_fill')
 if not h or h.parent!=l or not l.is_editable:return
 _internal14(h)
 # Earlier builds offset the clear branch. Even this tiny shift changes
 # light-tree selection on glossy, linked receivers. Retire only that offset.
 if h.get('as6_helper') and abs(h.location.z-0.0001)<1e-10:h.location.z=0.0
 if h.data.use_shadow:h.data.use_shadow=False
 for prop in ('shape','normalize','use_temperature'):
  if hasattr(l.data,prop) and getattr(l.data,prop)!=getattr(h.data,prop):setattr(h.data,prop,getattr(l.data,prop))
 if l.get('_al113_owner')==l and h.get('_al113_owner')==l and len(channel_parts(l))==6:
  if l.get('_al119_owner')!=l or l.get('_al1111_owner')!=l or l.get('_al16_owner')!=l:
   for src in (l,h):
    for ob in [src]+pieces(src):stable_weight(ob.data,l,ob.get('_as82_ray','visible_diffuse'),src==h)
   distribute114(l)
   mark_native119(l)
  elif l.get('_al16_partial')!=_partial16(l) or bool(l.get('_al16_dual_on'))!=_dual16(l):distribute114(l)
  elif l.get('_al16_dual_on'):_dual_sync16(l)
  return
 if any(d.node_tree and not any(n.type=='EMISSION' for n in d.node_tree.nodes) for d in (l.data,h.data)):return
 if 'as7_full' not in l:l['as7_full']=0.
 for k in channels.values():
  if not l.get('_al113_owner') or '_as82_'+k not in l:l['_as82_'+k]=float(getattr(l,k))
  l['_al114_'+k]=.25
  l['_al16_surface_'+k]=False
 for src in (l,h):
  if src.data.users>1:src.data=src.data.copy()
  for p in list(pieces(src)):remove_part(p)
  created=[]
  for index,k in enumerate(channels.values()):
   if index==0:
    ob=src
   else:
    d=src.data.copy();d.animation_data_clear()
    ob=bpy.data.objects.new('AS | '+src.name+' | '+k[8:],d)
    ob['_as82_master']=src;ob['_as82_ray']=k
    ob.parent=src;ob.location.z=0.0;ob.hide_select=True;ob.visible_camera=False
    sync_part(ob,src,creating=True)
    created.append(ob)
    for i in range(3):drive(d,'color',src,'v',{'v':'data.color['+str(i)+']'},i)
    for prop in ('size','size_y','spread','temperature','exposure'):
     if hasattr(d,prop):drive(d,prop,src,'v',{'v':'data.'+prop})
   for channel in channels.values():setattr(ob,channel,channel==k)
   stable_weight(ob.data,l,k,src==h)
   if ob!=src:ob.data.cycles.use_multiple_importance_sampling=False
  _parts114[src.as_pointer()]=tuple(created)
  src['_al113_owner']=l
 distribute114(l)
 mark_native119(l)

def _used_groups16(c):
 # Only references, not the list of registered passes, indicate live groups.
 # Keep world, emissive geometry and non-Area lights. Never remove a stored pass.
 names={getattr(c.scene.world,'lightgroup','')}
 for o in c.view_layer.objects:
  if not o or not o.lightgroup:continue
  if o.get('as6_helper') or o.get('_as82_ray') or o.get('_al16_part') or o.get('_al16_dual') or o.get('_al117_camera_surface'):continue
  names.add(o.lightgroup)
 return tuple(g for g in c.view_layer.lightgroups if g.name in names)

def _hook_menu16(viewer):
 cls=getattr(viewer,'DL_MT_passes',None)
 if not cls:return
 original=cls.draw
 class Proxy:
  def __init__(self,o,**values):
   self._object=o
   self.__dict__.update(values)
  def __getattr__(self,key):
   return getattr(self._object,key)
 def draw(menu,c):
  layer=Proxy(c.view_layer,lightgroups=_used_groups16(c))
  return original(menu,Proxy(c,view_layer=layer))
 cls.draw=draw
 return cls,original,draw
_menu16=None
def _unhook_menu16():
 global _menu16
 if _menu16:
  cls,original,ours=_menu16
  if cls.draw is ours:cls.draw=original
  _menu16=None

def _weight16(o,k):
 return float(o.get('_as82_'+k,getattr(o,k))) if o.get('as6_fill') else float(getattr(o,k))

def blend_ray(l,ray,t,context=None):
 # Skip redundant RNA events only after the rig has been initialized.
 if (l.get('_al119_owner')==l and l.get('as6_fill') and
     l.get('_as82_'+ray)==t and not l.get('_al16_error')):return
 if not l.get('as6_fill'):
  # Untouched and binary lights use just one native source. Create the
  # fractional energy split only on the first genuinely fractional change.
  if t in (0.,1.):
   setattr(l,ray,bool(t))
   if l.get('_al15_active'):_mesh_weights16(l,l['_al15_active'])
   _notify12(l,context)
   return
  c=context or bpy.context
  try:
   pair(c.scene,l,c.view_layer,channels_only=True)
  except ValueError as exc:
   l['_al16_error']=str(exc)
   return
 if '_al16_error' in l:del l['_al16_error']
 stabilize(l)
 l['_as82_'+ray]=float(t)
 # A bound mesh has its own shader and visibility masks. The planar
 # branches are gated until _shape_set15 redistributes on exit.
 m=l.get('_al15_active')
 if (m and l.get('_al15_mode') and m.get('_al15_lamp')==l and
     l.get('_al119_owner')==l and not l.get('_al16_dual_on')):
  _mesh_weights16(l,m)
  return
 if l.get('_al119_owner')==l:distribute114(l,context)
 else:l.update_tag()
 if l.get('_al15_active'):_mesh_weights16(l,l['_al15_active'])

def ray_prop(ray):
 def get(o):return _weight16(o,ray)
 def setval(o,t):blend_ray(o,ray,float(t),bpy.context)
 return bpy.props.FloatProperty(min=0,max=100,soft_max=1,precision=2,default=1.0,get=get,set=setval,options=set())

# Mesh emitters use disjoint visibility masks. Each ray encounters one surface
# even when it is a perfectly sharp reflection. A Light Path filter alone
# cannot distinguish the BSDF components in direct light sampling.
def _scalar18(socket,value):
 # Node inputs are single precision. Rewriting 1-w at double precision
 # can dirty an unchanged shader on every viewer / dependency graph tick.
 v=struct.unpack("=f",struct.pack("=f",value))[0]
 if socket.default_value!=v:socket.default_value=v

def _volume_anchor18(mat,weight):
 # Let the actual emitter handle volume rays. A shadow-linked coincident
 # replica is unnecessary on this path. Camera power stays independent.
 nt=mat.node_tree
 scale=nt.nodes.get('Volume multiplier')
 if not scale:
  if weight==1.:return
  dst=nt.nodes['Area emission'].inputs[0]
  scale=nt.nodes.new('ShaderNodeVectorMath')
  scale.name='Volume multiplier';scale.operation='SCALE';scale.location=(-180,410)
  gain=nt.nodes.new('ShaderNodeMath')
  gain.name='Volume gain';gain.operation='MULTIPLY_ADD';gain.location=(-390,610)
  path=nt.nodes.new('ShaderNodeLightPath')
  path.name='Volume ray';path.location=(-630,620)
  nt.links.new(path.outputs['Is Camera Ray'],gain.inputs[0])
  nt.links.new(gain.outputs[0],scale.inputs['Scale'])
  nt.links.new(dst.links[0].from_socket,scale.inputs[0])
  nt.links.new(scale.outputs[0],dst)
 gain=nt.nodes['Volume gain']
 for index,v in [(1,1.-weight),(2,weight)]:
  _scalar18(gain.inputs[index],v)

def _mesh_material16(l,m):
 mat=m['_al15_mat'].copy()
 mat.name='Area contribution | '+l.name
 nt=mat.node_tree
 # A cloned branch has its own independent scalar, never inherit the anchor.
 anchor=nt.nodes.get('Volume multiplier')
 if anchor:
  nt.links.new(anchor.inputs[0].links[0].from_socket,nt.nodes['Area emission'].inputs[0])
  for key in ('Volume multiplier','Volume gain','Volume ray'):
   nt.nodes.remove(nt.nodes[key])
 scale=nt.nodes.new('ShaderNodeVectorMath')
 scale.name='Contribution'
 scale.operation='SCALE'
 scale.location=(-160,380)
 dst=nt.nodes['Area emission'].inputs[0]
 nt.links.new(dst.links[0].from_socket,scale.inputs[0])
 nt.links.new(scale.outputs[0],dst)
 return mat

def _branch16(l,m):
 # Leave no owned datablocks behind if creation fails midway.
 made=[]
 try:return _make_branch18(l,m,made)
 except Exception:
  for container,item in reversed(made):
   try:container.remove(item,do_unlink=True)
   except (RuntimeError,ReferenceError):pass
  raise

def _make_branch18(l,m,made):
 mat=_mesh_material16(l,m)
 made.append((bpy.data.materials,mat))
 tr=bpy.data.node_groups.new('Area channels | '+l.name,'GeometryNodeTree')
 made.append((bpy.data.node_groups,tr))
 tr.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry')
 tr.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
 info=tr.nodes.new('GeometryNodeObjectInfo')
 info.transform_space='RELATIVE'
 info.inputs['Object'].default_value=m
 info.location=(-350,0)
 surface=tr.nodes.new('GeometryNodeSetMaterial')
 surface.inputs['Material'].default_value=mat
 out=tr.nodes.new('NodeGroupOutput')
 out.location=(240,0)
 tr.links.new(info.outputs['Geometry'],surface.inputs['Geometry'])
 tr.links.new(surface.outputs[0],out.inputs[0])
 mesh=bpy.data.meshes.new('Area channel')
 made.append((bpy.data.meshes,mesh))
 ob=bpy.data.objects.new('Area contribution | '+l.name,mesh)
 made.append((bpy.data.objects,ob))
 ob['_al16_part']=True
 ob['_al16_source']=m
 ob['_al16_mat']=mat
 ob['_al16_tree']=tr
 ob['b4d_internal']=True
 ob.hide_select=True
 ob.visible_camera=False
 ob.visible_shadow=False
 ob.parent=m
 ob.data.materials.append(mat)
 ob.modifiers.new('B4D Area contribution','NODES').node_group=tr
 for col in m.users_collection:col.objects.link(ob)
 return ob

def _dispose16(ob):
 if not ob or not (ob.get('_al16_part') or ob.get('_al16_dual')):return
 tr=ob.get('_al16_tree')
 mat=ob.get('_al16_mat')
 data=ob.data
 bpy.data.objects.remove(ob,do_unlink=True)
 if data and data.users==0:bpy.data.meshes.remove(data)
 if tr and tr.users==0:bpy.data.node_groups.remove(tr)
 if mat and mat.users==0:bpy.data.materials.remove(mat)

def _mesh_blockers16(l,m):
 # A coincident shadow caster would block sampled light from its own
 # fractional layers. Preserve all user-selected blockers except this emitter.
 src=l.light_linking.blocker_collection
 if src and any(r.light_linking.link_state=='INCLUDE' for r in src.collection_objects) and m.name not in src.objects:return src
 target=m.get('_al16_blockers')
 if not target:
  target=bpy.data.collections.new('Area mesh shadow linking | '+l.name)
  m['_al16_blockers']=target
 wanted={m:'EXCLUDE'}
 if src:
  wanted.update({o:r.light_linking.link_state for o,r in zip(src.objects,src.collection_objects) if o!=m})
 for o in list(target.objects):
  if o not in wanted:target.objects.unlink(o)
 for o in wanted:
  if o.name not in target.objects:target.objects.link(o)
 for o,r in zip(target.objects,target.collection_objects):
  if r.light_linking.link_state!=wanted[o]:r.light_linking.link_state=wanted[o]
 return target

def _mesh_weights16(l,m):
 if not m or m.get('_al15_lamp')!=l:return
 if '_al16_saved' not in m:
  for k in channels.values():m['_al16_old_'+k]=getattr(m,k)
  for f in FIELDS:
   val=getattr(m.light_linking,f)
   if val:m['_al16_old_'+f]=val
  m['_al16_saved']=True
 values={k:_weight16(l,k) for k in channels.values()}
 anchor=values['visible_volume_scatter'] or 1.
 _volume_anchor18(m['_al15_mat'],anchor)
 # Use stable ray order as weights cross during a drag. Never switch
 # a volume path between the master and an overlapping secondary surface.
 weights=list(dict.fromkeys(t for t in values.values() if t and t!=anchor))
 for k,t in values.items():
  if getattr(m,k)!=(t==anchor):setattr(m,k,t==anchor)
 for f in FIELDS:
  val=getattr(l.light_linking,f)
  if getattr(m.light_linking,f)!=val:setattr(m.light_linking,f,val)
 block=_mesh_blockers16(l,m) if weights else None
 for j in range(4):
  key='_al16_layer'+str(j)
  part=m.get(key)
  if part and part.get('_al16_source')!=m:part=None
  if j>=len(weights):
   if part:
    if bpy.app.is_job_running('RENDER'):
     if not part.hide_render:part.hide_render=True
    else:
     del m[key]
     _dispose16(part)
   continue
  t=weights[j]
  if not part:
   part=_branch16(l,m)
   m[key]=part
  for k,v in values.items():
   if getattr(part,k)!=(t==v):setattr(part,k,v==t)
  for k,v in [('lightgroup',l.lightgroup),('hide_render',m.hide_render),('hide_viewport',m.hide_viewport)]:
   if getattr(part,k)!=v:setattr(part,k,v)
  ll=part.light_linking
  if ll.receiver_collection!=m.light_linking.receiver_collection:ll.receiver_collection=m.light_linking.receiver_collection
  if ll.blocker_collection!=block:ll.blocker_collection=block
  scale=part['_al16_mat'].node_tree.nodes['Contribution'].inputs['Scale']
  _scalar18(scale,t)

def _unlink_weights16(m):
 if not m.get('_al16_saved'):return
 for j in range(4):
  key='_al16_layer'+str(j)
  part=m.get(key)
  if key in m:del m[key]
  if part and part.get('_al16_source')==m:_dispose16(part)
 for k in channels.values():
  setattr(m,k,bool(m['_al16_old_'+k]))
  del m['_al16_old_'+k]
 for f in FIELDS:
  key='_al16_old_'+f
  setattr(m.light_linking,f,m.get(key))
  if key in m:del m[key]
 col=m.get('_al16_blockers')
 if '_al16_blockers' in m:del m['_al16_blockers']
 if col and not col.users:bpy.data.collections.remove(col)
 del m['_al16_saved']

# For two unequal nonzero mirror and glass weights we need two independently
# intersectable surfaces. Co-located analytic lights lose one singular path.
# Use only for a Lambertian emitter, preserving the artist's settings otherwise.
def _dual16(l):
 if not l.get('as6_fill') or l.get('_al15_mode') or l.data.type!='AREA':return False
 g=l.get('_as82_visible_glossy',0.)
 t=l.get('_as82_visible_transmission',0.)
 return g!=t and min(g,t)>0 and l.data.spread>0.001 and l.data.cycles.use_multiple_importance_sampling

def _dual_new16(l,ray):
 import math
 shape=l.data.shape
 disc=shape in ('DISK','ELLIPSE')
 height='data.size_y' if shape in ('RECTANGLE','ELLIPSE') else 'data.size'
 pts=[(-.5,-.5,0),(-.5,.5,0),(.5,.5,0),(.5,-.5,0)]
 if disc:pts=[(.5*math.cos(i*math.pi/96),-.5*math.sin(i*math.pi/96),0) for i in range(192)]
 mesh=bpy.data.meshes.new('Area path')
 mesh.from_pydata(pts,[],[list(range(len(pts)))])
 mesh.update()
 ob=bpy.data.objects.new('Area path | '+ray[8:]+' | '+l.name,mesh)
 ob['b4d_internal']=True
 ob['_al16_dual']=ray
 ob['_al16_lamp']=l
 ob['_al16_shape']=shape
 ob.parent=l
 ob.hide_select=True
 ob.display_type='WIRE'
 ob.visible_camera=ob.visible_shadow=False
 for k in channels.values():setattr(ob,k,k==ray)
 for i,key in enumerate(('data.size',height)):_cam117_drive(ob,'scale',l,'v',{'v':key},i)
 for col in l.users_collection:col.objects.link(ob)
 mat=bpy.data.materials.new('Area radiance | '+l.name)
 ob['_al16_mat']=mat
 mesh.materials.append(mat)
 mat.use_nodes=True
 if hasattr(mat.cycles,'emission_sampling'):mat.cycles.emission_sampling='FRONT'
 nt=mat.node_tree
 nt.nodes.clear()
 def node(kind,name,x,y):
  n=nt.nodes.new(kind);n.name=name;n.location=(x,y);return n
 rgb=node('ShaderNodeRGB','Area tint',-820,300)
 emit=node('ShaderNodeEmission','Area emission',-180,200)
 for i in range(3):
  keys={'v':'data.color[%d]'%i}
  exp='v'
  if hasattr(l.data,'temperature_color'):
   keys.update(k='data.temperature_color[%d]'%i,on='data.use_temperature')
   exp='v*(k if on else 1)'
  _cam117_drive(rgb.outputs[0],'default_value',l,exp,keys,i)
 keys={'p':'["as6_power"]','ev':'data.exposure','v':'["_as82_'+ray+'"]','x':'data.size','y':height,'sx':'scale[0]','sy':'scale[1]','norm':'data.normalize'}
 area='abs(x*y*sx*sy)'+('*0.7853981634' if disc else '')
 geo=node('ShaderNodeNewGeometry','Facing',-190,540)
 # A linear cutoff in tangent space. The cosine-weighted integral over
 # the hemisphere is pi * (1 - half_angle / tan(half_angle)).
 incoming=node('ShaderNodeVectorMath','Incidence',-800,-300)
 incoming.operation='DOT_PRODUCT'
 nt.links.new(geo.outputs['Incoming'],incoming.inputs[0])
 nt.links.new(geo.outputs['Normal'],incoming.inputs[1])
 def fn(op,key,x,y,a,b=None):
  n=node('ShaderNodeMath',key,x,y);n.operation=op
  nt.links.new(a,n.inputs[0])
  if b is not None:
   if isinstance(b,(float,int)):n.inputs[1].default_value=b
   else:nt.links.new(b,n.inputs[1])
  return n
 angle=fn('ARCCOSINE','Angle',-585,-300,incoming.outputs['Value'])
 slope=fn('TANGENT','Tangent',-395,-300,angle.outputs[0])
 factor=fn('MULTIPLY_ADD','Spread cutoff',-195,-300,slope.outputs[0])
 factor.use_clamp=True
 factor.inputs[2].default_value=1.
 _cam117_drive(factor.inputs[1],'default_value',l,'-1/tan(a/2) if a<3.14159 else 0',{'a':'data.spread'})
 watts=node('ShaderNodeValue','Radiance',-755,-570)
 _cam117_drive(watts.outputs[0],'default_value',l,'p*v*pow(2,ev)/(3.141592654*(max(1e-12,'+area+') if norm else 1))',keys)
 norm=fn('MULTIPLY','Spread normalization',-425,-550,watts.outputs[0])
 _cam117_drive(norm.inputs[1],'default_value',l,'1/max(1e-12,1-a/(2*tan(a/2))) if 0<a<3.14159 else 1',{'a':'data.spread'})
 val=fn('MULTIPLY','Directional radiance',20,-365,norm.outputs[0],factor.outputs[0])
 nt.links.new(val.outputs[0],emit.inputs[1])
 through=node('ShaderNodeBsdfTransparent','Reverse',-190,-100)
 mix=node('ShaderNodeMixShader','One sided',60,230)
 out=node('ShaderNodeOutputMaterial','Output',300,200)
 nt.links.new(geo.outputs['Backfacing'],mix.inputs[0])
 nt.links.new(emit.outputs[0],mix.inputs[1])
 nt.links.new(through.outputs[0],mix.inputs[2])
 nt.links.new(mix.outputs[0],out.inputs[0])
 return ob

def _dual_sync16(l):
 use=_dual16(l)
 for ray in ('visible_glossy','visible_transmission'):
  key='_al16_plane_'+ray
  ob=l.get(key)
  if ob and (ob.get('_al16_lamp')!=l or ob.get('_al16_dual')!=ray):ob=None
  if ob and (not use or ob.get('_al16_shape')!=l.data.shape):
   del l[key]
   _dispose16(ob)
   ob=None
  if not use:continue
  if not ob:
   ob=_dual_new16(l,ray)
   l[key]=ob
  for k in ('lightgroup','hide_render','hide_viewport'):
   v=getattr(l,k)
   if getattr(ob,k)!=v:setattr(ob,k,v)
  for f in FIELDS:
   val=getattr(l.light_linking,f)
   if getattr(ob.light_linking,f)!=val:setattr(ob.light_linking,f,val)
  _mesh_filter_graph16(l,ob['_al16_mat'],True)
 if bool(l.get('_al16_dual_on'))!=use:l['_al16_dual_on']=use
 if not use or not l.al116_gobo.enabled or not l.al116_gobo.image:
  tree=l.get('_al16_uv')
  if tree and tree.get('_al16_lamp')==l:
   del l['_al16_uv']
   if not tree.users:bpy.data.node_groups.remove(tree)
 return use

def _dual_uv16(l,go):
 if not go:return
 tree=l.get('_al16_uv')
 if not tree or tree.get('_al16_lamp')!=l:
  tree=go.copy()
  tree['_al16_lamp']=l
  l['_al16_uv']=tree
  n=tree.nodes.new('ShaderNodeTexCoord')
  n.location=(-1700,440)
  tree.links.new(n.outputs['Generated'],tree.nodes['Rotation'].inputs['Vector'])
 _g116_media(tree,l.al116_gobo)
 return tree


def rename_update(o,c):
 name=o.get('_as82_text','')
 if '_as82_text' in o:del o['_as82_text']
 if name==o.lightgroup:return
 class Request:
  def report(self,level,msg):
   def draw(self,ctx):self.layout.label(text=msg)
   if not bpy.app.background:c.window_manager.popup_menu(draw,title='Light Group',icon='ERROR')
   print('Area group:',msg)
 req=Request();req.name=name;req.target=o
 AS8_OT_group.execute(req,c)
def register_fields():
 bpy.types.Object.al1110_strength=bpy.props.FloatProperty(
  name='Shadow Strength',description='0% removes the shadow and 100% gives full shadow strength. Key the original transparency track with the diamond',
  subtype='PERCENTAGE',min=0.,max=100.,default=100.,precision=2,options={'SKIP_SAVE'},
  get=strength_read,set=strength_write)
 bpy.types.Object.as82_group=bpy.props.StringProperty(name='Light Group',get=lambda o:o.lightgroup,set=lambda o,t:o.__setitem__('_as82_text',t),update=rename_update,options=set())
 for ray in channels.values():setattr(bpy.types.Object,'as82_'+ray,ray_prop(ray))
def unregister_fields():
 del bpy.types.Object.al1110_strength
 del bpy.types.Object.as82_group
 for ray in channels.values():delattr(bpy.types.Object,'as82_'+ray)


FIELDS=('receiver_collection','blocker_collection')
_manager=None
_watch=set()
_cache={}
def area_of(o):
 return (o.get('as6_source') or o) if o and o.type=='LIGHT' and o.data.type=='AREA' else None

def valid_obj(o):
 return o and o.type not in {'LIGHT','CAMERA','SPEAKER'} and not o.get('as6_helper') and not o.get('_as82_ray') and not o.get('_al117_camera_surface') and not o.get('_al16_part') and not o.get('_al16_dual')

def parent_index(objects):
 index={}
 for obj in objects:
  if obj.parent:index.setdefault(obj.parent,[]).append(obj)
 return index

def targets(l,index=None,scene=None):
 # A child's explicit row takes precedence over its nearest checked ancestor.
 scene=scene or bpy.context.scene
 rows={it.obj:it for it in l.al112_items if it.obj and scene.objects.get(it.obj.name)==it.obj}
 expanded=dict(rows)
 if not any(it.children for it in rows.values()):return expanded
 if index is None:index=parent_index(scene.objects)
 for ob,it in rows.items():
  if not it.children:continue
  todo=list(index.get(ob,()))
  while todo:
   ch=todo.pop()
   if ch in rows:continue
   if valid_obj(ch):expanded[ch]=it
   todo.extend(index.get(ch,()))
 return expanded

def redraw():
 if bpy.context.screen:
  for ar in bpy.context.screen.areas:ar.tag_redraw()

_owners114={}
def shared114(l,coll,field):
 key=(coll.as_pointer(),field)
 if _owners114.get(key)==(l,coll.users):return False
 for o in bpy.data.objects:
  if o.type=='LIGHT' and o!=l and not o.get('as6_helper') and not o.get('_as82_ray') and not o.get('_al117_camera_surface') and any(getattr(o.light_linking,f)==coll for f in FIELDS):return True
 _owners114[key]=(l,coll.users)
 return False
# Reuse an unlinked, non-renderable sentinel for empty include lists.
# An individual collection holds its own link_state even if the object is shared.
_sentinel1111=None
def empty1111():
 global _sentinel1111
 def suitable(o):
  return o and o.type=='EMPTY' and o.get('al112_empty') and not o.library and not o.instance_collection and not o.users_scene
 try:
  if suitable(_sentinel1111):return _sentinel1111
 except ReferenceError:pass
 obj=next((o for o in bpy.data.objects if suitable(o)),None)
 if obj is None:
  obj=bpy.data.objects.new('Project | Empty Include',None)
  obj['al112_empty']=True
 _sentinel1111=obj
 return obj

def project_sync(l,force=False,index=None,scene=None):
 if not l or not l.is_editable:return
 ll=l.light_linking
 if not l.get('_al116_saved'):
  for field in FIELDS:
   existing=getattr(ll,field)
   if existing and not existing.get('al112_owned'):l['_al116_prev_'+field]=existing
  l['_al116_saved']=True
 data=targets(l,index,scene)
 mode=l.al112_mode
 catchers=()
 if not l.al117_matte:
  current=scene or bpy.context.scene
  candidates=current.objects if mode=='EXCLUDE' else data
  catchers=tuple(ob for ob in candidates if ob.is_shadow_catcher and valid_obj(ob))
 state=(mode,tuple(ob.as_pointer() for ob in catchers),tuple((ob.as_pointer(),it.light,it.shadow) for ob,it in data.items()))
 def linked():
  # A generated bevel or an external link edit can change membership
  # without changing the collection pointer or the Project rows.
  def signature(coll):
   if not coll:return None
   return (coll.as_pointer(),bool(coll.children),tuple(ob.as_pointer() for ob in coll.objects),
           tuple(row.light_linking.link_state for row in coll.collection_objects))
  return tuple(signature(getattr(ll,f)) for f in FIELDS)
 if not force and _cache.get(l.as_pointer())==(state,linked()):return
 for i,field in enumerate(FIELDS):
  coll=getattr(ll,field)
  wanted={ob for ob,it in data.items() if (it.shadow if i else it.light)}
  if not i and catchers:
   if mode=='EXCLUDE':wanted.update(catchers)
   else:wanted.difference_update(catchers)
  if mode=='EXCLUDE' and not wanted:
   if coll:setattr(ll,field,None)
   continue
  if not coll or not coll.get('al112_owned') or coll.library or coll.children or getattr(ll,FIELDS[1-i])==coll or shared114(l,coll,field):
   coll=bpy.data.collections.new(l.name+(' | Shadow' if i else ' | Light'))
   coll['al112_owned']=True
   setattr(ll,field,coll)
  if not wanted:
   # Blender treats an empty collection as unrestricted. Use a non-rendering member.
   marker=next((o for o in coll.objects if o.get('al112_empty')),None)
   if not marker:
    marker=empty1111()
   wanted={marker}
  for ob in list(coll.objects):
   if ob not in wanted:coll.objects.unlink(ob)
  for ob in wanted:
   if ob.name not in coll.objects:coll.objects.link(ob)
  for entry in coll.collection_objects:
   if entry.light_linking.link_state!=mode:entry.light_linking.link_state=mode
  coll.update_tag()
 for p in ([l['as6_fill']]+channel_parts(l) if l.get('as6_fill') else []):
  if p:
   for f in FIELDS:
    if getattr(p.light_linking,f)!=getattr(ll,f):setattr(p.light_linking,f,getattr(ll,f))
 if l.get('_al15_active'):_mesh_weights16(l,l['_al15_active'])
 if l.get('_al16_dual_on'):_dual_sync16(l)
 l.update_tag();_cache[l.as_pointer()]=(state,linked())
 if not bpy.app.is_job_running('RENDER'):redraw()

def updated(owner,c):
 l=owner.id_data
 if area_of(l) and not l.get('_al112_busy'):
  l['al112_set']=True
  project_sync(l,True)

class AL112_PG_item(bpy.types.PropertyGroup):
 obj:bpy.props.PointerProperty(type=bpy.types.Object)
 light:bpy.props.BoolProperty(name='Light Linking',description='Apply Mode to direct lighting',default=True,update=updated,options=set())
 shadow:bpy.props.BoolProperty(name='Shadow Linking',description='Apply Mode to shadow casting',default=True,update=updated,options=set())
 children:bpy.props.BoolProperty(name='Apply to Children',description='Extend this row to child objects',default=True,update=updated,options=set())

def add_objects(l,objs):
 existing={x.obj for x in l.al112_items}
 for ob in objs:
  if valid_obj(ob) and ob not in existing:
   l.al112_items.add().obj=ob;existing.add(ob)
 if existing:updated(l,None)

# Optional integration with the standalone Lock Details Panel extension.
def panel_target(c,area=None):
 query=getattr(_manager,'details_lock_query',None)
 return query(c,area) if query else None

def locked(c):
 info=panel_target(c)
 return area_of(info[0]) if info else None

def project_light(c,area=None):
 if not _manager or not c.view_layer:return None
 # A modal drag can start in the Object Manager, outside the locked panel.
 if area is None and c.window and (not c.area or _manager.roles.role(c.area)!='ATTRIBUTES'):
  for ar in c.window.screen.areas:
   if _manager.roles.role(ar)!='ATTRIBUTES':continue
   p=panel_target(c,ar)
   if p and p[1]=='PROJECT' and area_of(p[0]):return area_of(p[0])
 info=panel_target(c,area)
 if info:return area_of(info[0]) if info[1]=='PROJECT' else None
 if getattr(c.window_manager,'b4d_am_tab',None)!='PROJECT':return None
 return area_of(c.view_layer.objects.active)

def at_mouse(c,e,pick=False):
 for ar in c.window.screen.areas:
  if not (ar.x<=e.mouse_x<ar.x+ar.width and ar.y<=e.mouse_y<ar.y+ar.height):continue
  reg=next((r for r in ar.regions if r.type=='WINDOW'),None)
  if not reg:break
  with c.temp_override(area=ar,region=reg):
   if _manager and _manager.roles.role(ar)=='OBJECTS':
    rows=_manager.visible_rows(c);idx=_manager.row_at(c,reg,e.mouse_y)
    if 0<=idx<len(rows) and (pick or e.mouse_x-reg.x<=_manager._name_end(c,reg,idx,rows)):return rows[idx][0]
   elif pick and ar.type=='VIEW_3D':
    from bpy_extras import view3d_utils as u
    rv=ar.spaces.active.region_3d;xy=(e.mouse_x-reg.x,e.mouse_y-reg.y)
    origin=u.region_2d_to_origin_3d(reg,rv,xy);direction=u.region_2d_to_vector_3d(reg,rv,xy)
    hit,_,_,_,obj,_=c.scene.ray_cast(c.evaluated_depsgraph_get(),origin,direction)
    if hit:return obj.original
  break

def drop(c,objs,e):
 mod=sys.modules.get(_manager.__package__+'.link_drop')
 ar=mod and mod._over_attributes(c,e)
 if not ar:return False
 l=project_light(c,ar)
 if not l:return _quick15(c,objs,e)
 path=mod._hovered_path(c.window,ar) or ''
 if path!='bpy.data.objects["'+bpy.utils.escape_identifier(l.name)+'"].al112_drop':return False
 add_objects(l,objs)
 return True

class AL112_OT_drag(bpy.types.Operator):
 bl_idname='al112.drag'
 bl_label='Project object drop'
 bl_options={'INTERNAL'}
 def invoke(self,c,e):
  self.win=c.window.as_pointer()
  if self.win in _watch:return {'CANCELLED'}
  _watch.add(self.win);self.names=[]
  c.window_manager.modal_handler_add(self)
  return {'RUNNING_MODAL'}
 def cancel(self,c):_watch.discard(self.win)
 def modal(self,c,e):
  if not _manager or (e.type in {"LEFTMOUSE","TIMER"} and not _watch15(c)):
   self.cancel(c);return {'CANCELLED','PASS_THROUGH'}
  if e.type in {'ESC','WINDOW_DEACTIVATE','RIGHTMOUSE'}:self.names=[]
  if e.type!='LEFTMOUSE':return {'PASS_THROUGH'}
  if e.value=='PRESS':
   self.names=[]
   obj=at_mouse(c,e)
   if valid_obj(obj) or (obj and _details15(c)):
    self.names=[obj.name]+([o.name for o in c.selected_objects if o!=obj] if obj.select_get() else [])
  elif e.value=='RELEASE' and self.names:
   objs=[c.scene.objects[n] for n in self.names if n in c.scene.objects];self.names=[]
   if drop(c,objs,e):bpy.ops.ed.undo_push(message='Area Light link')
  return {'PASS_THROUGH'}

class AL112_OT_edit(bpy.types.Operator):
 bl_idname='al112.edit'
 bl_label='Remove from Project'
 bl_options={'UNDO'}
 index:bpy.props.IntProperty()
 def execute(self,c):
  l=locked(c) or area_of(c.view_layer.objects.active)
  if not l or not 0<=self.index<len(l.al112_items):return {'CANCELLED'}
  l.al112_items.remove(self.index);updated(l,c)
  return {'FINISHED'}

class AL112_OT_pick(bpy.types.Operator):
 bl_idname='al112.pick'
 bl_label='Pick Objects'
 bl_description='Click in the viewport or Object Manager. Shift-click for multiple objects. Enter to finish, Esc to cancel'
 bl_options={'UNDO'}
 def invoke(self,c,e):
  self.light=(locked(c) or c.view_layer.objects.active).name;self.names=[]
  c.window.cursor_modal_set('EYEDROPPER')
  c.workspace.status_text_set('Project   |   Click to pick   |   Shift-click for multiple   |   Enter to finish   |   Esc to cancel')
  c.window_manager.modal_handler_add(self)
  return {'RUNNING_MODAL'}
 def cancel(self,c):
  c.window.cursor_modal_restore();c.workspace.status_text_set(None)
 def modal(self,c,e):
  if e.type in {'ESC','RIGHTMOUSE','WINDOW_DEACTIVATE'}:
   self.cancel(c);return {'CANCELLED'}
  if e.type=='LEFTMOUSE' and e.value=='PRESS':
   ob=at_mouse(c,e,True)
   if not valid_obj(ob):return {'RUNNING_MODAL'}
   if ob.name not in self.names:self.names.append(ob.name)
   if e.shift:
    c.workspace.status_text_set('Project   |   '+', '.join(self.names)+'   |   Enter to finish')
    return {'RUNNING_MODAL'}
  elif e.type not in {'RET','NUMPAD_ENTER'}:return {'RUNNING_MODAL'}
  self.cancel(c)
  l=area_of(c.scene.objects.get(self.light))
  if l:add_objects(l,[c.scene.objects[n] for n in self.names if n in c.scene.objects])
  return {'FINISHED'}

@persistent
def project_refresh116(s,*args):
 if not s:return
 active=[]
 for l in s.objects:
  if l.type!='LIGHT' or l.data.type!='AREA':continue
  if l.get('_al117_ray_active') and (not l.get('_al117_ray_tree') or l['_al117_ray_tree'].get('_al117_ray_owner')!=l):ray117_sync(l)
  if l.get('_al116_active'):
   tree=l.get('_al116_tree')
   if not tree or tree.get('_al116_owner')!=l:gobo_sync(l)
   _g116_ping(l,s)
  if l.get('al112_set'):active.append(l)
 if active:
  idx=parent_index(s.objects)
  for l in active:project_sync(l,index=idx,scene=s)

def project_members116(l,s,kind):
 field=FIELDS[0 if kind=='LIGHT' else 1]
 group=getattr(l.light_linking,field)
 if group is None:return []
 return [o for o in group.objects if o.name in s.objects and valid_obj(o) and not o.get('al112_empty')]

class AL116_OT_tools(bpy.types.Operator):
 bl_idname='al116.project'
 bl_label='Project tools'
 bl_options={'UNDO'}
 action:bpy.props.StringProperty()
 @classmethod
 def description(cls,c,p):
  return {'RESTORE':'Reset Project and restore the links present before the first edit in this version','ADD':'Add selected objects, skipping duplicates','CLEAR':'Remove missing rows'}.get(p.action,'Project')
 def execute(self,c):
  l=locked(c) or area_of(c.view_layer.objects.active)
  if not l:return {'CANCELLED'}
  if self.action=='ADD':add_objects(l,c.selected_objects)
  elif self.action=='CLEAR':
   for i in reversed(range(len(l.al112_items))):
    ob=l.al112_items[i].obj
    if not ob or c.scene.objects.get(ob.name)!=ob:l.al112_items.remove(i)
   updated(l,c)
  elif self.action=='RESTORE':
   l['_al112_busy']=True
   try:
    l.al112_items.clear();l.al112_mode='EXCLUDE';l.al117_matte=True
    for field in FIELDS:
     key='_al116_prev_'+field
     coll=l.get(key)
     for ob in [l]+([l['as6_fill']]+channel_parts(l) if l.get('as6_fill') else []):
      setattr(ob.light_linking,field,coll)
     if key in l:del l[key]
    for k in ('al112_set','_al116_saved'):
     if k in l:del l[k]
    _cache.pop(l.as_pointer(),None)
   finally:del l['_al112_busy']
   if l.get('_al15_active'):_mesh_weights16(l,l['_al15_active'])
  else:return {'CANCELLED'}
  redraw();return {'FINISHED'}

def extra116(col,l):
 s=bpy.context.scene
 row=col.row(align=True)
 row.operator('al116.project',text='Add Selected',icon='ADD').action='ADD'
 if l.get('al112_set'):
  row.operator('al116.project',text='Reset',icon='LOOP_BACK').action='RESTORE'
  if any(not it.obj or s.objects.get(it.obj.name)!=it.obj for it in l.al112_items):
   col.operator('al116.project',text='Remove missing rows',icon='ERROR').action='CLEAR'
  if l.al112_mode=='INCLUDE' and not project_members116(l,s,'LIGHT'):col.label(text='No direct receivers',icon='INFO')

def project_ui(col,ob):
 l=area_of(ob)
 if not l:return
 while hasattr(col,'_l') and not isinstance(col,bpy.types.UILayout):col=col._l
 col.use_property_split=False;col.use_property_decorate=False
 row=col.split(factor=.19);row.label(text='Mode');row.prop(l,'al112_mode',text='')
 row=col.row(align=True);row.label(text='Objects')
 row.operator('al112.pick',text='',icon='EYEDROPPER')
 box=col.box().column(align=True)
 for n,item in enumerate(l.al112_items):
  line=box.row(align=True)
  line.prop(l,'al112_drop',text=item.obj.name if item.obj else 'Missing object',icon='OBJECT_DATA',toggle=True,emboss=False)
  for prop,icon in [('light','LIGHT'),('shadow','SHADING_SOLID'),('children','OUTLINER')]:
   cell=line.row(align=True);cell.alert=not getattr(item,prop)
   cell.prop(item,prop,text='',icon=icon,toggle=True)
  line.operator('al112.edit',text='',icon='X',emboss=False).index=n
 space=box.row(align=True);space.scale_y=max(2,8-len(l.al112_items))
 space.prop(l,'al112_drop',text='Drop objects here',toggle=True)

 extra116(col,l)
 if bpy.context.scene.render.engine=='CYCLES':
  external=not l.get('al112_set') and any(getattr(l.light_linking,f) for f in FIELDS)
  ctrl=col.row();ctrl.enabled=not external
  ctrl.prop(l,'al117_matte')
  if external:col.label(text='Edit Project first to manage existing links',icon='INFO')
  elif not l.al117_matte:col.label(text='Shadow Catchers excluded from direct light',icon='INFO')

def project_tick():
 global _manager
 c=bpy.context
 if not c.window or not c.scene or bpy.app.is_job_running('RENDER'):return
 m=next((m for k,m in tuple(sys.modules.items()) if k.endswith('.blenda4d.managers') and hasattr(m,'OM_DROP')),None)
 if m and m!=_manager:
  _manager=m;m.OM_DROP.insert(0,drop)
 if _watch15(c) and c.window.as_pointer() not in _watch:bpy.ops.al112.drag('INVOKE_DEFAULT')
 project_refresh116(c.scene)

classes112=(AL116_OT_tools,AL112_PG_item,AL112_OT_drag,AL112_OT_edit,AL112_OT_pick)
def register_project():
 for cls in classes112:bpy.utils.register_class(cls)
 O=bpy.types.Object
 O.al112_mode=bpy.props.EnumProperty(name='Mode',items=[('EXCLUDE','Exclude','Exclude listed objects'),('INCLUDE','Include','Include only listed objects')],update=updated,options=set())
 O.al117_matte=bpy.props.BoolProperty(name='Matte Shadow Illuminator',description='Allow direct illumination of Cycles Shadow Catcher objects within the Project selection. Switching this off excludes them from direct receivers only',default=True,update=updated,options=set())
 O.al112_items=bpy.props.CollectionProperty(type=AL112_PG_item)
 O.al112_drop=bpy.props.BoolProperty(name='Objects',description='Drag object names here from the Object Manager',get=lambda o:False,set=lambda o,v:None,options={'SKIP_SAVE'})

def unregister_project():
 global _manager
 if _manager and drop in _manager.OM_DROP:_manager.OM_DROP.remove(drop)
 _manager=None;_watch.clear();_cache.clear();_parts114.clear();_links114.clear();_owners114.clear()
 for name in ('al112_drop','al112_items','al112_mode','al117_matte'):delattr(bpy.types.Object,name)
 for cls in reversed(classes112):bpy.utils.unregister_class(cls)





def mapped_rows(rows,ob):
 return [('prop',ob,'as82_'+channels[r[2]],r[3],r[4]) if r[0]=='prop' and r[2] in channels else r for r in rows]
# Mesh capabilities are evaluated for the object being drawn (including locked panels).
# No global tab list is mutated when the user changes the active shape.
def _mesh17(ob):
 if not ob or ob.type!='LIGHT' or ob.data.type!='AREA':return False
 return bool((ob.get('as6_source') or ob).get('_al15_mode'))

def _tabs17(mod):
 manager=sys.modules.get(mod.__name__.rsplit('.',1)[0]+'.managers')
 original=getattr(manager,'_page_tabs',None)
 if not callable(original) or any(original is f for p,key,o,f in hooks):return
 def page_tabs(ob,*args,**kwargs):
  tabs=original(ob,*args,**kwargs)
  if _mesh17(ob):return [tab for tab in tabs if tab[0]!='SHADOW']
  return tabs
 hooks.append((vars(manager),'_page_tabs',original,page_tabs))
 manager._page_tabs=page_tabs

def _surface17(l,on):
 # Preserve the camera surface for the planar shape without rendering a ghost rectangle.
 ob=camera117_panel(l)
 if not ob or not ob.is_editable:return
 key='_al17_cam_state'
 if on:
  if key not in ob:ob[key]=(int(ob.visible_camera),int(ob.hide_viewport))
  ob.visible_camera=False
  ob.hide_viewport=True
 elif key in ob:
  vis,hidden=ob[key]
  ob.visible_camera=bool(vis)
  ob.hide_viewport=bool(hidden)
  del ob[key]

def _detail_end17(col,l):
 ray117_ui(col,l)
 if _mesh17(l):
  if _al116_editor(bpy.context):
   col.operator('al116.graph',text='Restore 3D Viewport').restore=True
  return
 camera117_ui(col,l)
 guides117_ui(col,l)
 extras_ui(col,l)

hooks=[]
def install_ui():
 mod=next((m for k,m in tuple(sys.modules.items()) if k.endswith('.blenda4d.lights') and hasattr(m,'kinds')),None)
 if not mod:return
 _om_hook14(mod)
 _tabs17(mod)
 spec=mod.kinds.KINDS.get('area_light')
 if not spec:return
 if 'PROJECT' not in spec['pages']:
  for key,new in [('tabs',list(spec['tabs'])+[('PROJECT','Project')]),('pages',dict(spec['pages'],PROJECT=project_ui))]:
   hooks.append((spec,key,spec[key],new));spec[key]=new
 pages=spec['pages'];orig=pages.get('SHADOW')

 if not orig or any(orig is f for p,key,o,f in hooks):return
 original_general=pages.get('OBJECT')
 def general(col,ob):
  l=ob.get('as6_source') or ob
  if l.type!='LIGHT' or l.data.type!='AREA':return original_general(col,ob)
  if bpy.context.scene.render.engine!='CYCLES' and not _mesh17(l):return original_general(col,ob)
  mesh=_mesh17(l)
  for r in mod.rows_general(l):
   if mesh and (r[0]!='prop' or r[2] not in {'color','energy','exposure'}):continue
   if r[0]=='prop' and r[2]=='energy':
    if bpy.context.scene.render.engine=='CYCLES':gobo_ui(col,l)
    if l.get('as6_fill'):
     col.prop(l,'["as6_power"]',text='Intensity (W)')
     continue
   mod.draw_rows(col,[r])
 if original_general:
  hooks.append((pages,'OBJECT',original_general,general));pages['OBJECT']=general
 original_details=pages.get('DETAILS')
 def details(col,ob):
  if ob.type!='LIGHT' or ob.data.type!='AREA':return original_details(col,ob)
  engine=bpy.context.scene.render.engine
  if engine not in {'CYCLES','BLENDER_EEVEE','BLENDER_EEVEE_NEXT'}:return original_details(col,ob)
  l=ob.get('as6_source') or ob
  if not _mesh17(l):_target_ui15(col,l)
  rows=mod.rows_details(l)
  if engine=='CYCLES':rows=mapped_rows(rows,l)
  for r in rows:
   prop=r[2] if r[0]=='prop' else ''
   if prop=='target':continue
   if _mesh17(l) and prop not in {'shape','normalize',*channels,*('as82_'+k for k in channels.values())}:continue
   if prop=='shape' and (engine=='CYCLES' or l.get('_al15_mode')):
    _shape_ui15(col,l)
    continue
   if prop.startswith('as82_'):
    col.prop(l,prop,text=r[3],slider=True)
   else:mod.draw_rows(col,[r])
  if engine!='CYCLES':
   if not _mesh17(l):guides117_ui(col,l)
   return
  if l.get('_al16_error'):col.label(text=l['_al16_error'],icon='ERROR')
  col.prop(l,'as82_group',text='Light Group')
  raw=col
  while hasattr(raw,'_l') and not isinstance(raw,bpy.types.UILayout):raw=raw._l
  _detail_end17(raw,l)
 def shadow(col,ob):
  if _mesh17(ob):return
  if ob.type=='LIGHT' and ob.data.type=='AREA':controls(col,ob)
  orig(col,ob)
 hooks.append((pages,'SHADOW',orig,shadow));pages['SHADOW']=shadow
 if original_details:
  hooks.append((pages,'DETAILS',original_details,details));pages['DETAILS']=details

class AS6_PT_panel(bpy.types.Panel):
 bl_label='Area Light Update'
 bl_space_type='PROPERTIES'
 bl_region_type='WINDOW'
 bl_context='data'
 @classmethod
 def poll(cls,c):return c.object and c.object.type=='LIGHT' and c.object.data.type=='AREA'
 def draw(self,c):
  l=c.object.get('as6_source') or c.object
  col=self.layout
  if not _mesh17(l):_target_ui15(col,l)
  if c.scene.render.engine!='CYCLES':return
  _shape_ui15(col,l)
  controls(col,l)
  for k,label in zip(channels.values(),('Diffuse','Specular','Transmission','Volume')):
   col.prop(l,'as82_'+k,text=label,slider=True)
  if l.get('_al16_error'):col.label(text=l['_al16_error'],icon='ERROR')
  col.prop(l,'as82_group',text='Light Group')
  gobo_ui(col,l)
  raw=col
  while hasattr(raw,'_l') and not isinstance(raw,bpy.types.UILayout):raw=raw._l
  _detail_end17(raw,l)
  project_ui(col,l)
  if _mesh17(l):return
  if c.scene.get('as7_layers') and l.get('as6_fill'):col.operator('as6.export',text='Export F12 groups (EXR)');return
  if not l.get('as6_fill'):return
  col.operator('as7.setup')
  col.operator('as6.export')
  col.label(text='Render Result = last reference only')
handlers=[(seq,_barrier12) for seq in (bpy.app.handlers.frame_change_pre,bpy.app.handlers.save_pre,bpy.app.handlers.load_pre,bpy.app.handlers.undo_pre,bpy.app.handlers.redo_pre)]+[(bpy.app.handlers.frame_change_pre,project_refresh116),(bpy.app.handlers.render_init,begin),(bpy.app.handlers.render_complete,end),(bpy.app.handlers.render_cancel,end)]
# Area Light / Cycles texture projection. Managed graph only touches emission color.
def _g116_driver(socket,l,field):
 d=socket.driver_add('default_value').driver
 d.type='AVERAGE'
 var=d.variables.new();var.name='gobo';var.type='SINGLE_PROP'
 var.targets[0].id=l;var.targets[0].data_path='al116_gobo.'+field

def _g116_build(l):
 tree=bpy.data.node_groups.new('Area Gobo | '+l.name,'ShaderNodeTree')
 tree['_al116_owner']=l
 tree.interface.new_socket(name='Base',in_out='INPUT',socket_type='NodeSocketColor').default_value=(1,1,1,1)
 tree.interface.new_socket(name='Color',in_out='OUTPUT',socket_type='NodeSocketColor')
 def node(kind,name,x,y):
  n=tree.nodes.new(kind);n.name=n.label=name;n.location=(x,y);return n
 def xyz(name,x,y,z):
  n=node('ShaderNodeCombineXYZ',name,x,y)
  for i,k in enumerate(['_x','_y']):_g116_driver(n.inputs[i],l,name+k)
  n.inputs[2].default_value=z
  return n.outputs[0]
 link=tree.links.new
 geo=node('ShaderNodeNewGeometry','Area UV',-1700,260)
 rot=node('ShaderNodeVectorRotate','Rotation',-1500,260);rot.rotation_type='Z_AXIS'
 rot.inputs['Center'].default_value=(.5,.5,0)
 link(geo.outputs['Parametric'],rot.inputs['Vector']);_g116_driver(rot.inputs['Angle'],l,'rotation')
 uv=rot.outputs[0]
 for i,(op,arg) in enumerate([('SUBTRACT',(.5,.5,0)),('DIVIDE',xyz('scale',-1300,-80,1)),('ADD',(.5,.5,0)),('SUBTRACT',xyz('offset',-880,-80,0))]):
  n=node('ShaderNodeVectorMath','Transform '+str(i+1),-1280+i*185,260);n.operation=op
  link(uv,n.inputs[0])
  if type(arg)==tuple:n.inputs[1].default_value=arg
  else:link(arg,n.inputs[1])
  uv=n.outputs[0]
 image=node('ShaderNodeTexImage','Image',-480,-120);image.extension='CLIP'
 link(uv,image.inputs[0])
 alpha=node('ShaderNodeMixRGB','Apply alpha',-100,-120);alpha.blend_type='MULTIPLY'
 _g116_driver(alpha.inputs[0],l,'alpha')
 link(image.outputs['Color'],alpha.inputs[1]);link(image.outputs['Alpha'],alpha.inputs[2])
 invert=node('ShaderNodeInvert','Invert',410,160)
 link(alpha.outputs[0],invert.inputs['Color']);_g116_driver(invert.inputs['Fac'],l,'invert')
 inp=node('NodeGroupInput','Existing color',400,-90)
 mul=node('ShaderNodeMixRGB','Gobo strength',625,100);mul.blend_type='MULTIPLY'
 link(inp.outputs['Base'],mul.inputs[1]);link(invert.outputs['Color'],mul.inputs[2])
 _g116_driver(mul.inputs[0],l,'amount')
 out=node('NodeGroupOutput','Output',835,100);link(mul.outputs[0],out.inputs['Color'])
 return tree

def _g116_media(tree,g):
 n=tree.nodes.get('Image');pick=tree.nodes.get('Source')
 if not n:return
 img=g.image
 if n.image!=img:n.image=img
 if pick and pick.inputs[0].default_value!=1.:pick.inputs[0].default_value=1.
 if n.extension!=g.wrap:n.extension=g.wrap
 token=str(('media3',img.as_pointer() if img else 0,img.source if img else '',g.start,g.duration,g.offset,g.playback,g.fps,g.loops))
 if tree.get('_al116_play')==token:return
 user=n.image_user
 try:user.driver_remove('frame_offset')
 except (TypeError,RuntimeError,ValueError):pass
 tree['_al116_play']=token
 if not img or img.source not in {'SEQUENCE','MOVIE'}:return
 user.use_auto_refresh=g.playback!='OFF';user.frame_start=g.start
 user.use_cyclic=g.playback=='LOOP'
 user.frame_duration=1 if g.playback=='OFF' else g.duration
 user.frame_offset=g.offset
 if g.playback=='PINGPONG' or (g.playback!='OFF' and (g.fps or g.loops)):
  user.frame_duration=1
  user.use_cyclic=False
  _g116_ping(g.id_data,bpy.context.scene)

def _g116_ping(l,s):
 if not s or not l.is_editable:return
 g=l.al116_gobo
 if g.playback=='OFF' or (g.playback!='PINGPONG' and not g.fps and not g.loops) or not g.enabled or not g.image or g.image.source not in {'SEQUENCE','MOVIE'}:return
 tree=l.get('_al116_tree')
 if not tree or not tree.is_editable:return
 node=tree.nodes.get('Image')
 if not node:return
 span=g.duration-1
 step=max(0,s.frame_current-g.start)
 if g.fps:step=int(step*g.fps*s.render.fps_base/s.render.fps)
 if g.playback=='PINGPONG':
  phase=step%(2*span) if span else 0
  if g.loops and step>=2*span*g.loops:phase=0
  frame=span-abs(phase-span)
 elif g.playback=='LOOP':
  frame=span if g.loops and step>=g.duration*g.loops else step%g.duration
 else:frame=min(step,span)
 target=g.offset+frame
 if node.image_user.frame_offset!=target:
  node.image_user.frame_offset=target
  tree.update_tag()

def _g116_apply(ob,tree):
 d=ob.data
 if not ob.is_editable:return
 if d.users>1 or not d.is_editable:ob.data=d=d.copy()
 if tree:
  if not d.use_nodes:
   d['_al116_auto']=True;d.use_nodes=True
 nt=d.node_tree
 if not nt:return
 if tree is None:
  for n in list(nt.nodes):
   if not n.get('_al116_filter'):continue
   before=n.inputs[0];prior=before.links[0].from_socket if before.is_linked else None
   for link in list(n.outputs[0].links):
    dst=link.to_socket;nt.links.remove(link)
    if prior:nt.links.new(prior,dst)
    else:dst.default_value=tuple(before.default_value)
   nt.nodes.remove(n)
  if d.get('_al116_auto'):
   del d['_al116_auto'];d.use_nodes=False
  return
 for e in list(nt.nodes):
  if e.type!='EMISSION':continue
  dst=e.inputs['Color']
  link=dst.links[0] if dst.is_linked else None
  if link and link.from_node.get('_al116_filter'):
   if link.from_node.node_tree!=tree:link.from_node.node_tree=tree
   continue
  n=nt.nodes.new('ShaderNodeGroup');n.node_tree=tree;n.label='Area Light • Gobo'
  n['_al116_filter']=True;n.location=(e.location.x-210,e.location.y+170)
  n.inputs[0].default_value=tuple(dst.default_value)
  if link:
   orig=link.from_socket;nt.links.remove(link);nt.links.new(orig,n.inputs[0])
  nt.links.new(n.outputs[0],dst)

def gobo_sync(l):
 if not l or l.type!='LIGHT' or l.data.type!='AREA' or not l.is_editable or l.get('_as82_ray') or l.get('as6_helper'):return
 g=l.al116_gobo;tree=l.get('_al116_tree')
 active=g.enabled and g.image is not None
 if not active and not l.get('_al116_active'):return
 if active:
  if not tree or tree.get('_al116_owner')!=l:
   tree=_g116_build(l);l['_al116_tree']=tree
  _g116_media(tree,g)
  if not l.get('_al116_active'):l['_al116_active']=True
 sources=[l]+([l['as6_fill']]+channel_parts(l) if l.get('as6_fill') else [])
 for ob in sources:_g116_apply(ob,tree if active else None)
 if not active:del l['_al116_active']

def _g116_changed(g,c):
 gobo_sync(g.id_data)
 _mesh_filters15(g.id_data)

def _gobo_toggle15(g,c):
 if g.enabled:g.id_data.al15_gobo_open=True
 _g116_changed(g,c)

class AL116_PG_gobo(bpy.types.PropertyGroup):
 enabled:bpy.props.BoolProperty(name='Gobo texture',default=False,update=_gobo_toggle15,options=set())
 image:bpy.props.PointerProperty(type=bpy.types.Image,name='Texture',update=_g116_changed)
 amount:bpy.props.FloatProperty(name='Amount',default=1,min=0,max=1,subtype='FACTOR')
 alpha:bpy.props.BoolProperty(name='Use Alpha',default=False)
 invert:bpy.props.BoolProperty(name='Invert',default=False)
 scale_x:bpy.props.FloatProperty(name='Scale U',default=1,min=.001,soft_max=5)
 scale_y:bpy.props.FloatProperty(name='Scale V',default=1,min=.001,soft_max=5)
 rotation:bpy.props.FloatProperty(name='Rotation',default=0,subtype='ANGLE')
 offset_x:bpy.props.FloatProperty(name='Offset U',default=0,soft_min=-1,soft_max=1)
 offset_y:bpy.props.FloatProperty(name='Offset V',default=0,soft_min=-1,soft_max=1)
 wrap:bpy.props.EnumProperty(name='Outside Image',items=[('CLIP','Black',''),('REPEAT','Repeat',''),('MIRROR','Mirror',''),('EXTEND','Extend','')],update=_g116_changed,options=set())
 playback:bpy.props.EnumProperty(name='Animation',items=[('OFF','Off',''),('SIMPLE','Simple','Play once'),('LOOP','Loop','Repeat'),('PINGPONG','Ping-Pong','Reverse after each pass')],update=_g116_changed,options=set())
 start:bpy.props.IntProperty(name='Start',default=1,update=_g116_changed,options=set())
 duration:bpy.props.IntProperty(name='Frames',default=48,min=1,update=_g116_changed,options=set())
 offset:bpy.props.IntProperty(name='Frame Offset',default=0,update=_g116_changed,options=set())
 loops:bpy.props.IntProperty(name='Loops',description='Zero repeats indefinitely',min=0,default=0,update=_g116_changed,options=set())
 fps:bpy.props.FloatProperty(name='Source FPS',description='Zero follows scene frames',min=0,soft_max=120,default=0,update=_g116_changed,options=set())

class AL116_OT_media(bpy.types.Operator):
 bl_idname='al116.media'
 bl_label='Gobo image'
 action:bpy.props.StringProperty()
 light:bpy.props.StringProperty()
 def execute(self,c):
  ob=c.scene.objects.get(self.light)
  if not ob:return {'CANCELLED'}
  g=ob.al116_gobo;img=g.image
  if not img:return {'CANCELLED'}
  if self.action=='DETECT':
   if img.source=='MOVIE':g.duration=max(1,img.frame_duration)
   elif img.source=='SEQUENCE':
    import re
    path=Path(bpy.path.abspath(img.filepath,library=img.library))
    m=re.match(r'^(.*?)([0-9]+)$',path.stem)
    if not m or not path.is_file():
     self.report({'WARNING'},'Choose the first numbered file of a sequence');return {'CANCELLED'}
    start=int(m[2]);count=1
    while count<100000 and path.with_name(m[1]+str(start+count).zfill(len(m[2]))+path.suffix).is_file():count+=1
    g.duration=count
  elif self.action=='RELOAD':
   if img.is_dirty or img.packed_file:
    self.report({'WARNING'},'Save image edits or unpack the source before reloading');return {'CANCELLED'}
   img.reload()
  gobo_sync(ob);return {'FINISHED'}

def gobo_ui(col,l):
 while hasattr(col,'_l') and not isinstance(col,bpy.types.UILayout):col=col._l
 g=l.al116_gobo
 box=col.box()
 if not _section15(box,l,'al15_gobo_open',g,'enabled','Gobo texture'):return
 box.template_ID(g,'image',open='image.open')
 if not g.image:return
 box.prop(g.image.colorspace_settings,'name',text='Color Space')
 if g.image.source in {'FILE','MOVIE','SEQUENCE'} and not g.image.packed_file:
  box.prop(g.image,'filepath',text='Path')
  op=box.operator('al116.media',text='Reload Image');op.light=l.name;op.action='RELOAD'
 box.prop(g,'wrap')
 row=box.row(align=True);row.prop(g,'alpha');row.prop(g,'invert')
 if g.image.source in {'MOVIE','SEQUENCE'}:
  for k in ('playback','start','duration','offset'):box.prop(g,k)
  op=box.operator('al116.media',text='Detect Frames');op.light=l.name;op.action='DETECT'
  if g.playback!='OFF':box.prop(g,'fps')
  if g.playback in {'LOOP','PINGPONG'}:box.prop(g,'loops')
 box.prop(g,'amount',slider=True)
 for k in ('scale_x','scale_y','rotation','offset_x','offset_y'):box.prop(g,k)

def register_gobo():
 bpy.utils.register_class(AL116_OT_media)
 bpy.utils.register_class(AL116_PG_gobo)
 bpy.types.Object.al116_gobo=bpy.props.PointerProperty(type=AL116_PG_gobo)
def unregister_gobo():
 del bpy.types.Object.al116_gobo
 bpy.utils.unregister_class(AL116_PG_gobo)
 bpy.utils.unregister_class(AL116_OT_media)

# Area Light 1.1.6. This block can be imported or embedded in area_shadow_072.
import bpy
from math import isfinite as _al116_finite
from mathutils import Vector as _AL116_Vector

_al116_editors = {}
_al116_cycles_fields = (
    ('max_bounces', 'Max Bounces'),
    ('use_multiple_importance_sampling', 'Multiple Importance'),
    ('is_caustics_light', 'Shadow Caustics'),
)


def _al116_light(c):
    if not c.scene or not c.view_layer or not c.window_manager:
        return None
    l = locked(c)
    if not l or c.scene.objects.get(l.name) != l:
        l = c.view_layer.objects.active
    if not l or l.type != 'LIGHT' or l.data.type != 'AREA':
        return None
    if _mesh17(l) or l.get('_as82_ray') or l.get('as6_helper') or not l.is_editable:
        return None
    return l


def extras_sync(l):
    """Propagate native light settings, including external edits and animation."""
    fill = l.get('as6_fill')
    settings = getattr(l.data, 'cycles', None)
    if not fill or fill.parent != l or settings is None:
        return
    lookup = globals().get('channel_parts')
    parts = lookup(l) if lookup else [
        ob for parent in (l, fill) for ob in parent.children
        if ob.get('_as82_master') == parent and ob.get('_as82_ray')]
    for ob in [fill, *parts]:
        dst = getattr(ob.data, 'cycles', None)
        if dst is None or not ob.data.is_editable:
            continue
        for key, _ in _al116_cycles_fields:
            if hasattr(settings, key) and hasattr(dst, key):
                value = False if key=='use_multiple_importance_sampling' and ob.get('_as82_ray') else getattr(settings, key)
                if value != getattr(dst, key):
                    setattr(dst, key, value)


def _al116_target(l):
    return next((k for k in l.constraints if k.type == 'TRACK_TO'), None)


def _al116_watts(flux, efficacy):
    if not (_al116_finite(flux) and _al116_finite(efficacy)) or min(flux, efficacy) <= 0:
        return None
    result = flux / efficacy
    prop = bpy.types.AreaLight.bl_rna.properties.get('energy')
    if not _al116_finite(result) or result > getattr(prop, 'hard_max', 3.4028234e38):
        return None
    return result


class _AL116_Dialog:
    @classmethod
    def poll(cls, context):
        return _al116_light(context) is not None

    def invoke(self, context, event):
        self._owner = _al116_light(context).as_pointer()
        return context.window_manager.invoke_props_dialog(self, width=365)

    def checked_light(self, context):
        light = _al116_light(context)
        if light and light.as_pointer() == getattr(self, '_owner', light.as_pointer()):
            return light
        self.report({'ERROR'}, 'The selected or locked Area light changed')
        return None


class AL116_OT_flux(_AL116_Dialog, bpy.types.Operator):
    bl_idname = 'al116.flux'
    bl_label = 'Convert Lumens to Base Power'
    bl_description = 'Set base radiant watts from luminous flux and your luminous efficacy of radiation'
    bl_options = {'UNDO'}
    lumens: bpy.props.FloatProperty(name='Luminous flux (lm)', min=0, default=0, options={'SKIP_SAVE'})
    efficacy: bpy.props.FloatProperty(
        name='Efficacy (lm/W)', min=0, default=0, precision=3, options={'SKIP_SAVE'},
        description='Lumens per radiant watt for this spectrum. Electrical lamp ratings measure a different quantity')

    def draw(self, context):
        col = self.layout.column()
        col.label(text='Enter lumens per radiant watt for this spectrum.')
        col.prop(self, 'lumens')
        col.prop(self, 'efficacy')
        watts = _al116_watts(self.lumens, self.efficacy)
        if watts is None:
            col.label(text='Enter two positive values within range.', icon='INFO')
        else:
            col.label(text=f'{self.lumens:g} lm / {self.efficacy:g} lm/W = {watts:.6g} W')
        col.label(text='Sets base power before exposure and filters.')

    def execute(self, context):
        l = self.checked_light(context)
        if not l:
            return {'CANCELLED'}
        watts = _al116_watts(self.lumens, self.efficacy)
        if watts is None:
            self.report({'ERROR'}, 'Enter positive finite flux and efficacy with a valid wattage')
            return {'CANCELLED'}
        if l.get('as6_fill') and 'as6_power' in l:
            l['as6_power'] = watts
        else:
            if not l.data.is_editable or l.data.users > 1:
                self.report({'ERROR'}, 'Make the light data local and single-user before conversion')
                return {'CANCELLED'}
            anim = l.data.animation_data
            if anim and anim.drivers.find('energy') is not None:
                self.report({'ERROR'}, 'A driver controls base power on this light')
                return {'CANCELLED'}
            l.data.energy = watts
        l.update_tag()
        self.report({'INFO'}, f'{l.name} base power set to {watts:.6g} W')
        return {'FINISHED'}


class AL116_OT_enable_nodes(bpy.types.Operator):
    bl_idname = 'al116.enable_nodes'
    bl_label = 'Enable Light Nodes'
    bl_description = 'Enable the Cycles light graph without replacing the viewport'
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls, context):
        l = _al116_light(context)
        return bool(l and context.scene.render.engine == 'CYCLES' and l.data.is_editable and not l.data.use_nodes)

    def execute(self, context):
        l = _al116_light(context)
        if not l:
            return {'CANCELLED'}
        if l.data.users > 1:
            l.data = l.data.copy()
        l.data.use_nodes = True
        return {'FINISHED'}


def _al116_editor(c):
    if not c.window:
        return None
    key = c.window.as_pointer()
    ref = _al116_editors.get(key)
    if not ref or ref[0] != c.window.screen.as_pointer():
        return None
    return next((a for a in c.window.screen.areas
                 if a.as_pointer() == ref[1] and a.type == 'NODE_EDITOR'
                 and a.ui_type == 'ShaderNodeTree'), None)


class AL116_OT_graph(bpy.types.Operator):
    bl_idname = 'al116.graph'
    bl_label = 'Light Shader Editor'
    bl_description = 'Switch the largest 3D Viewport in this window to the Shader Editor, or restore it'
    restore: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        if not context.window:
            return False
        if _al116_editor(context):
            return True
        l = _al116_light(context)
        return bool(l and context.view_layer.objects.active == l and l.data.use_nodes and
                    context.scene.render.engine == 'CYCLES' and
                    any(a.type == 'VIEW_3D' for a in context.window.screen.areas))

    def execute(self, context):
        w = context.window
        if not w:
            return {'CANCELLED'}
        previous = _al116_editor(context)
        if self.restore:
            if not previous:
                return {'CANCELLED'}
            previous.type = 'VIEW_3D'
            _al116_editors.pop(w.as_pointer(), None)
            return {'FINISHED'}
        l = _al116_light(context)
        if previous or not l or context.view_layer.objects.active != l or not l.data.use_nodes:
            self.report({'ERROR'}, 'Activate the Area light before opening its graph')
            return {'CANCELLED'}
        area = max((a for a in w.screen.areas if a.type == 'VIEW_3D'),
                   key=lambda a: a.width * a.height, default=None)
        if not area:
            return {'CANCELLED'}
        try:
            area.type = 'NODE_EDITOR'
            area.ui_type = 'ShaderNodeTree'
            space = area.spaces.active
            if space.pin:
                raise RuntimeError('The saved Shader Editor is pinned. Unpin it before opening this graph.')
            space.shader_type = 'OBJECT'
            area.tag_redraw()
        except (RuntimeError, TypeError, AttributeError) as exc:
            area.type = 'VIEW_3D'
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        _al116_editors[w.as_pointer()] = (w.screen.as_pointer(), area.as_pointer())
        return {'FINISHED'}


def extras_ui(col, l):
    while hasattr(col, '_l') and not isinstance(col, bpy.types.UILayout):
        col = col._l
    box = col.box()
    box.use_property_split = False
    box.use_property_decorate = False
    photometric_ui(box,l)
    c = bpy.context
    if _al116_editor(c):
        box.operator('al116.graph', text='Restore 3D Viewport').restore = True
    elif not l.data.use_nodes:
        box.operator('al116.enable_nodes', text='Enable Light Nodes')
    else:
        box.operator('al116.graph', text='Open Graph in 3D Viewport').restore = False
        if c.view_layer.objects.active != l:
            box.label(text='Activate this light to edit its graph.', icon='INFO')
        elif l.get('as6_fill'):
            box.label(text='Graph edits affect one source.', icon='INFO')
    cy = getattr(l.data, 'cycles', None)
    if cy and c.scene.render.engine == 'CYCLES':
        row = box.column(align=True)
        row.enabled = not getattr(cy, 'is_portal', False)
        for key, title in _al116_cycles_fields:
            if hasattr(cy, key):
                row.prop(cy, key, text=title)
        if getattr(cy, 'is_caustics_light', False):
            row.label(text='Enable caster and receiver options too.', icon='INFO')


_al116_extra_classes = (AL116_OT_flux, AL116_OT_enable_nodes, AL116_OT_graph)


def register_extras():
    for cls in _al116_extra_classes:
        bpy.utils.register_class(cls)


def unregister_extras():
    _al116_editors.clear()
    for cls in reversed(_al116_extra_classes):
        bpy.utils.unregister_class(cls)

# Area Light 1.1.15 | per-light controls and live mesh emitters.
def _section15(box,l,key,group,field,label):
 box.use_property_split=False
 box.use_property_decorate=False
 enabled=getattr(group,field)
 opened=getattr(l,key)
 row=box.row(align=True)
 arrow=row.row(align=True)
 arrow.enabled=enabled
 arrow.prop(l,key,text='',icon='TRIA_DOWN' if enabled and opened else 'TRIA_RIGHT',emboss=False)
 row.prop(group,field,text=label,toggle=0)
 return enabled and opened

def _show15(g,c):
 if g.show:g.id_data.al15_guide_open=True
 _guide117_redraw(g,c)

def _pick15(l,ob):
 if not ob or ob.get('b4d_internal') or ob.get('_al117_camera_surface'):return False
 if ob.get('as6_helper') or ob.get('_as82_ray'):return False
 p=ob
 while p:
  if p==l:return False
  p=p.parent
 return True

def _aim15(l,c):
 ob=l.al15_target
 con=_al116_target(l)
 if ob is None:
  if con and con.name=='Area Target':l.constraints.remove(con)
  elif con:con.target=None
  return
 if not _pick15(l,ob) or (c.scene and c.scene.objects.get(ob.name)!=ob):
  l.property_unset('al15_target')
  return
 if not con:
  con=l.constraints.new('TRACK_TO')
  con.name='Area Target'
  con.track_axis='TRACK_NEGATIVE_Z'
  con.up_axis='UP_Y'
 con.target=ob

def _target_ui15(col,l):
 con=_al116_target(l)
 if con and (con.name!='Area Target' or con.target!=l.al15_target):
  col.prop(con,'target',text='Target')
 else:col.prop(l,'al15_target',text='Target')

_shapes15=('SQUARE','RECTANGLE','DISK','ELLIPSE','MESH')
def _shape_get15(l):
 if l.get('_al15_mode'):return 4
 return _shapes15.index(getattr(l.data,'shape','SQUARE'))
def _mask15(l,on,scene=None):
 # The native wire, its direction line and its handles all belong to the
 # planar sources. Only touch their layer-local eye state, never overlays.
 import json
 sources=_sources15(l)
 for o in sources:
  if not o or not o.is_editable:continue
  raw=o.get('_al15_mask')
  if not on and raw is None:continue
  states=json.loads(raw) if raw else {}
  for sc in ([scene] if scene else l.users_scene):
   for vl in sc.view_layers:
    if vl.objects.get(o.name)!=o:continue
    token=repr((sc.name,vl.name))
    hidden=o.hide_get(view_layer=vl)
    if on:
     if token not in states:states[token]=[hidden,o.select_get(view_layer=vl)]
     if not hidden:o.hide_set(True,view_layer=vl)
    else:
     prev,selected=states.get(token,[False,False])
     if hidden and not prev:
      o.hide_set(False,view_layer=vl)
      if selected and vl.objects.active==o:o.select_set(True,view_layer=vl)
  if on:
   saved=json.dumps(states)
   if saved!=raw:o['_al15_mask']=saved
  elif raw is not None:del o['_al15_mask']

def _shape_set15(l,v):
 if not 0<=v<len(_shapes15) or l.type!='LIGHT' or l.data.type!='AREA':return
 if v==4:
  if any(src.data.users>1 or not src.data.is_editable for src in _sources15(l)):
   l['_al15_error']='Use single-user Area light data'
   return
  l['_al15_mode']=True
  _surface17(l,True)
  if '_al15_error' in l:del l['_al15_error']
  for src in _sources15(l):_gate15(src,True)
  _mask15(l,True)
 else:
  if l.al15_mesh or l.get('_al15_active'):l.al15_mesh=None
  if '_al15_mode' in l:
   _mask15(l,False)
   _surface17(l,False)
   del l['_al15_mode']
   for src in _sources15(l):_gate15(src,False)
  if '_al15_error' in l:del l['_al15_error']
  if l.data.shape!=_shapes15[v]:l.data.shape=_shapes15[v]
 if l.get('as6_fill'):distribute114(l)
 l.update_tag()

def _shape_ui15(col,l):
 col.prop(l,'al15_shape',text='Area Shape')
 if l.get('_al15_mode'):
  col.prop(l,'al15_mesh',text='Mesh')
 if l.get('_al15_error'):col.label(text=l['_al15_error'],icon='ERROR')

def _mesh_poll15(l,m):
 return (m.type=='MESH' and m.is_editable and _pick15(l,m) and
         (m.get('_al15_lamp') is None or m.get('_al15_lamp')==l))

def _sources15(l):
 return [l]+([l['as6_fill']]+channel_parts(l) if l.get('as6_fill') else [])

def _gate15(o,on):
 # Bypass the planar emitter while leaving its transform and all drivers intact.
 d=o.data
 if on:
  if d.users>1 or not d.is_editable:raise ValueError('Use single-user Area light data')
  if d.get('_al116_auto') or d.get('_al117_ray_auto'):
   for flag in ('_al116_auto','_al117_ray_auto'):
    if flag in d:del d[flag]
   d['_al15_auto']=True
  if not d.use_nodes:
   d.use_nodes=True
   d['_al15_auto']=True
 nt=d.node_tree
 if not nt:return
 if not on:
  for node in list(nt.nodes):
   if not node.get('_al15_gate'):continue
   src=node.inputs[1].links[0].from_socket if node.inputs[1].is_linked else None
   for w in list(node.outputs[0].links):
    dst=w.to_socket
    nt.links.remove(w)
    if src:nt.links.new(src,dst)
   nt.nodes.remove(node)
  if d.get('_al15_auto'):
   del d['_al15_auto']
   if any(n.get('_al117_ray_filter') for n in nt.nodes):d['_al117_ray_auto']=True
   elif any(n.get('_al116_filter') for n in nt.nodes):d['_al116_auto']=True
   elif not o.get('as6_fill') and not o.get('as6_helper') and not o.get('_as82_ray'):d.use_nodes=False
  return
 for out in list(nt.nodes):
  if out.type!='OUTPUT_LIGHT' or not out.inputs[0].is_linked:continue
  before=out.inputs[0].links[0].from_socket
  if before.node.get('_al15_gate'):continue
  mute=nt.nodes.new('ShaderNodeMixShader')
  mute['_al15_gate']=True
  mute.label='Mesh emitter active'
  mute.location=(out.location.x-160,out.location.y-215)
  mute.inputs[0].default_value=1.
  nt.links.new(before,mute.inputs[1])
  nt.links.new(mute.outputs[0],out.inputs[0])

def _mesh_filters15(l):
 if l.get('_al16_dual_on'):_dual_sync16(l)
 m=l.get('_al15_active')
 if not m or m.get('_al15_lamp')!=l:return
 mat=m.get('_al15_mat')
 if not mat:return
 _mesh_filter_graph16(l,mat)
 for j in range(4):
  part=m.get('_al16_layer'+str(j))
  if part:_mesh_filter_graph16(l,part['_al16_mat'])

def _mesh_filter_graph16(l,mat,dual=False):
 nt=mat.node_tree
 go=l.get('_al116_tree') if l.al116_gobo.enabled and l.al116_gobo.image else None
 if dual:go=_dual_uv16(l,go)
 ray=l.get('_al117_ray_tree') if l.al117_ray.enabled else None
 sock=nt.nodes['Area tint'].outputs[0]
 for name,tree in [('Ray controls',ray),('Gobo texture',go)]:
  n=nt.nodes.get(name)
  if not tree:
   if n:nt.nodes.remove(n)
   continue
  if not n:
   n=nt.nodes.new('ShaderNodeGroup');n.name=name
   n.location=(-570 if name=='Ray controls' else -350,320)
  if n.node_tree!=tree:n.node_tree=tree
  if not n.inputs[0].is_linked or n.inputs[0].links[0].from_socket!=sock:nt.links.new(sock,n.inputs[0])
  sock=n.outputs[0]
 dst=(nt.nodes.get('Contribution') or nt.nodes.get('Volume multiplier') or nt.nodes['Area emission']).inputs[0]
 if not dst.is_linked or dst.links[0].from_socket!=sock:nt.links.new(sock,dst)

def _material15(l,m):
 mat=bpy.data.materials.new('Area emitter | '+l.name)
 m['_al15_mat']=mat
 mat.use_nodes=True
 nt=mat.node_tree
 nt.nodes.clear()
 def node(kind,title,x,y):
  n=nt.nodes.new(kind);n.name=title;n.location=(x,y)
  return n
 rgb=node('ShaderNodeRGB','Area tint',-810,300)
 for i in range(3):_cam117_drive(rgb.outputs[0],'default_value',l,'v',{'v':'data.color['+str(i)+']'},i)
 watt=node('ShaderNodeValue','Area radiance',-820,-80)
 paths={'ev':'data.exposure','p':'data.energy','hidden':'hide_render'}
 watts='p'
 if 'as6_power' in l or bpy.types.DriverTarget.bl_rna.properties.get('use_fallback_value'):
  paths['w']='["as6_power"]'
  watts='(w if w>=0 else p)'
 _cam117_drive(watt.outputs[0],'default_value',l,watts+'*pow(2,ev)*(1-hidden)/3.14159265359',paths)
 area=node('ShaderNodeAttribute','Surface area',-815,-250)
 area.attribute_name='_al15_area'
 div=node('ShaderNodeMath','Normalize area',-460,-120);div.operation='DIVIDE'
 nt.links.new(watt.outputs[0],div.inputs[0]);nt.links.new(area.outputs['Fac'],div.inputs[1])
 em=node('ShaderNodeEmission','Area emission',-80,160)
 nt.links.new(rgb.outputs[0],em.inputs[0])
 nt.links.new(div.outputs[0] if l.data.normalize else watt.outputs[0],em.inputs[1])
 out=node('ShaderNodeOutputMaterial','Output',180,160)
 nt.links.new(em.outputs[0],out.inputs['Surface'])
 return mat

def _modifier15(l,m,mat):
 # Evaluate on the original object's live geometry without replacing its material slots.
 tr=bpy.data.node_groups.new('Area mesh | '+l.name,'GeometryNodeTree')
 m['_al15_tree']=tr
 tr.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry')
 tr.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
 def node(kind,x,y):
  n=tr.nodes.new(kind);n.location=(x,y);return n
 link=tr.links.new
 geo=node('NodeGroupInput',-950,150).outputs[0]
 transform=node('GeometryNodeTransform',-650,-80)
 link(geo,transform.inputs['Geometry'])
 # Scale only the measurement branch, never the real geometry.
 for i in range(3):
  drive(transform.inputs['Scale'],'default_value',m,'abs(s)',{'s':'scale['+str(i)+']'},i)
 stat=node('GeometryNodeAttributeStatistic',-320,-155)
 stat.data_type='FLOAT';stat.domain='FACE'
 link(transform.outputs[0],stat.inputs['Geometry'])
 link(node('GeometryNodeInputMeshFaceArea',-640,-440).outputs[0],stat.inputs['Attribute'])
 store=node('GeometryNodeStoreNamedAttribute',-30,160)
 store.data_type='FLOAT';store.domain='FACE'
 store.inputs['Name'].default_value='_al15_area'
 link(geo,store.inputs['Geometry']);link(stat.outputs['Sum'],store.inputs['Value'])
 assign=node('GeometryNodeSetMaterial',220,150);assign.inputs['Material'].default_value=mat
 link(store.outputs[0],assign.inputs['Geometry'])
 link(assign.outputs[0],node('NodeGroupOutput',500,150).inputs[0])
 mod=m.modifiers.new('B4D Area Mesh | '+l.name,'NODES')
 mod.node_group=tr
 mod.show_expanded=False

def _unlink_mesh15(m):
 if not m or not m.is_editable:return
 _unlink_weights16(m)
 tr=m.get('_al15_tree');mat=m.get('_al15_mat')
 if tr:
  for mod in list(m.modifiers):
   if mod.type=='NODES' and mod.node_group==tr:m.modifiers.remove(mod)
 if m.lightgroup==m.get('_al15_group',''):m.lightgroup=m.get('_al15_prev_group','')
 for k in ('_al15_tree','_al15_mat','_al15_lamp','_al15_prev_group','_al15_group'):
  if k in m:del m[k]
 if tr and not tr.users:bpy.data.node_groups.remove(tr)
 if mat and not mat.users:bpy.data.materials.remove(mat)

def _release15(l):
 old=l.get('_al15_active')
 if old and old.get('_al15_lamp')==l:_unlink_mesh15(old)
 if '_al15_active' in l:del l['_al15_active']
 l.update_tag()

def _mesh_sync15(l):
 m=l.get('_al15_active')
 if not m or m.get('_al15_lamp')!=l:return
 if m.lightgroup!=l.lightgroup or m.get('_al15_group')!=l.lightgroup:
  m.lightgroup=l.lightgroup;m['_al15_group']=l.lightgroup
 mat=m.get('_al15_mat')
 if mat:
  nt=mat.node_tree
  src=nt.nodes.get('Normalize area' if l.data.normalize else 'Area radiance')
  for candidate in [mat]+[o['_al16_mat'] for i in range(4) if (o:=m.get('_al16_layer'+str(i)))]:
   branch=candidate.node_tree
   em=branch.nodes.get('Area emission')
   source=branch.nodes.get(src.name) if src else None
   if em and source and (not em.inputs[1].is_linked or em.inputs[1].links[0].from_node!=source):branch.links.new(source.outputs[0],em.inputs[1])
 _mesh_weights16(l,m)
 for o in _sources15(l):_gate15(o,True)

def _mesh_changed15(l,c):
 m=l.al15_mesh
 if '_al15_error' in l:del l['_al15_error']
 if m and m==l.get('_al15_active') and m.get('_al15_lamp')==l:return
 # Validate the replacement while the previous emitter is still intact.
 if m:
  reason=''
  if not l.get('_al15_mode') or not _mesh_poll15(l,m) or not c.scene or c.scene.objects.get(m.name)!=m:reason='Choose an editable mesh in this scene'
  elif not m.data.polygons and not m.modifiers:reason='Mesh needs faces'
  elif any(o.data.users>1 or not o.data.is_editable for o in _sources15(l)):reason='Use single-user Area light data'
  if reason:
   prev=l.get('_al15_active')
   if prev and prev.get('_al15_lamp')==l:l.al15_mesh=prev
   else:l.property_unset('al15_mesh')
   l['_al15_error']=reason
   return
 old=l.get('_al15_active')
 if not m:
  if '_al15_active' in l:_release15(l)
  return
 if old and old.get('_al15_lamp')!=l:old=None
 # Keep the old emitter intact until every node and visibility mask is ready.
 try:
  m['_al15_lamp']=l;l['_al15_active']=m
  m['_al15_prev_group']=m.lightgroup
  mat=_material15(l,m)
  _modifier15(l,m,mat)
  _mesh_filters15(l)
  _mesh_sync15(l)
  l.update_tag();m.update_tag()
 except Exception as e:
  if l.get('_al15_active')==m:_release15(l)
  if old:
   l['_al15_active']=old
   l.al15_mesh=old
  else:l.property_unset('al15_mesh')
  l['_al15_error']=str(e)[:75]
  traceback.print_exc()
  return
 if old and old!=m:_unlink_mesh15(old)

def _sync15(s,lamps,objects=None):
 # Collect cleanup candidates before source updates can remove child IDs.
 if objects is None:objects=tuple(s.objects)
 orphans=[o for o in objects if o.type=='MESH' and '_al15_lamp' in o and o.is_editable and not o.get('_al15_lamp')]
 stale=[] if bpy.app.is_job_running('RENDER') else [o for o in objects if o.get('_al16_dual') and not o.get('_al16_lamp') and o.is_editable]
 for l in lamps:
  if not l.is_editable or l.get('as6_helper') or l.get('_as82_ray'):continue
  if l.data.type!='AREA':
   if l.get('_al16_dual_on'):_dual_sync16(l)
   if l.get('_al15_mode'):
    l.al15_mesh=None
    _mask15(l,False)
    _surface17(l,False)
    del l['_al15_mode']
    for src in _sources15(l):_gate15(src,False)
   continue
  if l.get('_al15_mode') and not bpy.app.is_job_running('RENDER'):
   _mask15(l,True,s)
   if l.children and (surface:=camera117_panel(l)) and '_al17_cam_state' not in surface:_surface17(l,True)
  if '_al15_active' in l:
   m=l.get('_al15_active')
   if not m or m!=l.al15_mesh or m.get('_al15_lamp')!=l or s.objects.get(m.name)!=m:_release15(l)
   else:_mesh_sync15(l)
  if l.get('_al116_active') and not l.al116_gobo.image:
   gobo_sync(l)
   _mesh_filters15(l)
  if l.get('_al15_mode') and not l.get('_al15_active'):
   for src in _sources15(l):
    if src.data.users<=1 and src.data.is_editable:_gate15(src,True)
 for m in orphans:
  if m.as_pointer() and not m.get('_al15_lamp'):_unlink_mesh15(m)
 for ob in stale:
  if ob.as_pointer() and not ob.get('_al16_lamp'):_dispose16(ob)
  for ob in [o for o in s.objects if o.get('_al16_part') and not o.get('_al16_source') and o.is_editable]:_dispose16(ob)

def register_shapes():
 ob=bpy.types.Object
 for key,label in [('al15_gobo_open','Gobo texture'),('al15_ray_open','Ray controls'),('al15_guide_open','Guide Plane')]:
  setattr(ob,key,bpy.props.BoolProperty(name=label,default=True,options={'SKIP_SAVE'}))
 ob.al15_shape=bpy.props.EnumProperty(name='Area Shape',items=[(k,k.title(),'Use an existing mesh as a live emitter' if k=='MESH' else k.title(),i) for i,k in enumerate(_shapes15)],get=_shape_get15,set=_shape_set15,options=set())
 ob.al15_target=bpy.props.PointerProperty(type=ob,name='Target',description='Aim at this object. Clear to stop tracking',poll=_pick15,update=_aim15,options=set())
 ob.al15_mesh=bpy.props.PointerProperty(type=ob,name='Mesh',description='Use this mesh as an emitter. Clear to restore its original shading',poll=_mesh_poll15,update=_mesh_changed15,options=set())

def unregister_shapes():
 for l in getattr(bpy.data,'objects',()):
  if l.type=='LIGHT' and l.get('_al15_mode') and l.get('_al15_mask'):_mask15(l,False);_surface17(l,False)
 for k in ('al15_mesh','al15_target','al15_shape','al15_guide_open','al15_ray_open','al15_gobo_open'):
  delattr(bpy.types.Object,k)


# Resolve quick Object Manager drops on the two Details links by exact RNA path.
def _details15(c,ar=None):
 if not _manager or not c.window or not c.view_layer:return None
 if ar is None:
  ar=next((a for a in c.window.screen.areas if _manager.roles.role(a)=='ATTRIBUTES'),None)
 if not ar:return None
 lock=panel_target(c,ar)
 if lock:return area_of(lock[0]) if lock[1]=='DETAILS' else None
 if getattr(c.window_manager,'b4d_am_tab',None)=='DETAILS':return area_of(c.view_layer.objects.active)

def _watch15(c):
 if not _manager or not c.window or not c.window.screen:return None
 return project_light(c) or _details15(c)

def _quick15(c,objs,e):
 if not objs or not _manager:return False
 links=sys.modules.get(_manager.__package__+'.link_drop')
 ar=links and links._over_attributes(c,e)
 lamp=ar and _details15(c,ar)
 if not lamp:return False
 ob=objs[0]
 if not _pick15(lamp,ob):return False
 path=links._hovered_path(c.window,ar) or ''
 base='bpy.data.objects["'+bpy.utils.escape_identifier(lamp.name)+'"].'
 if path==base+'al15_mesh' and lamp.get('_al15_mode') and _mesh_poll15(lamp,ob):k='al15_mesh'
 elif path==base+'al15_target':k='al15_target'
 else:return False
 if getattr(lamp,k)!=ob:setattr(lamp,k,ob)
 ar.tag_redraw()
 return getattr(lamp,k)==ob


def profiles116(l):
 extras_sync(l)
 mode=getattr(l.data,'b4d_falloff',None)
 for o in [l,l['as6_fill']]+channel_parts(l):
  d=o.data
  if not d.is_editable or not d.node_tree:continue
  if mode and d.b4d_falloff!=mode:d.b4d_falloff=mode
  nt=d.node_tree
  gain=nt.nodes.get('AL113 Strength')
  if not gain:continue
  em=next((n for n in nt.nodes if n.type=='EMISSION'),None)
  if em is None:continue
  socket=em.inputs['Strength']
  src=socket.links[0].from_socket if socket.is_linked else None
  if src and src.node==gain:continue
  if src and src.node.name not in {'B4D Falloff','B4D Profile Strength'} and src.node.type!='TEX_IES':continue
  for link in list(gain.inputs[0].links):nt.links.remove(link)
  if src:nt.links.new(src,gain.inputs[0])
  else:gain.inputs[0].default_value=socket.default_value
  nt.links.new(gain.outputs[0],socket)


# Optional emission color filter. The gobo, if present, stays last in the chain.
import bpy

def _r117_build(l):
 tree=bpy.data.node_groups.new('Area | Ray controls | '+l.name,'ShaderNodeTree')
 try:
  tree['_al117_ray_owner']=l
  tree.interface.new_socket(name='Base',in_out='INPUT',socket_type='NodeSocketColor').default_value=(1,1,1,1)
  tree.interface.new_socket(name='Color',in_out='OUTPUT',socket_type='NodeSocketColor')
  link=tree.links.new
  def node(kind,title,x,y):
   n=tree.nodes.new(kind);n.name=n.label=title;n.location=(x,y);return n
  def value(prop,x,y):
   socket=node('ShaderNodeValue',prop,x,y).outputs[0]
   socket.default_value=float(getattr(l.al117_ray,prop))
   d=socket.driver_add('default_value').driver;d.type='AVERAGE'
   var=d.variables.new();var.name='ray';var.type='SINGLE_PROP'
   var.targets[0].id=l;var.targets[0].data_path='al117_ray.'+prop
   return socket
  def mathnode(title,op,x,y,a,b,clamp=False):
   n=node('ShaderNodeMath',title,x,y);n.operation=op;n.use_clamp=clamp
   for i,arg in enumerate((a,b)):
    if isinstance(arg,(int,float)):n.inputs[i].default_value=arg
    else:link(arg,n.inputs[i])
   return n.outputs[0]
  def blend(title,x,y,fac,left,right):
   n=node('ShaderNodeMixRGB',title,x,y);n.blend_type='MIX';n.use_clamp=False
   link(fac,n.inputs[0])
   for i,arg in enumerate((left,right),1):
    if isinstance(arg,(int,float)):n.inputs[i].default_value=(arg,arg,arg,1)
    else:link(arg,n.inputs[i])
   return n.outputs[0]
  path=node('ShaderNodeLightPath','Cycles light path',-1690,340)
  depth=path.outputs['Ray Depth']
  indirect=mathnode('Beyond direct light','GREATER_THAN',-1340,505,depth,1.5)
  limit=mathnode('Last allowed bounce','ADD',-1140,295,value('gi_max_depth',-1340,265),1.5)
  beyond=mathnode('Past limit','GREATER_THAN',-935,245,depth,limit)
  reject=mathnode('Apply GI limit','MULTIPLY',-725,205,beyond,value('use_gi_limit',-930,20))
  gain=blend('Indirect factor',-700,560,indirect,1.,value('gi',-920,510))
  limited=blend('GI cutoff',-480,475,reject,gain,0.)
  camera=blend('Camera overrides GI',-235,565,path.outputs['Is Camera Ray'],limited,value('camera',-480,710))
  start=value('falloff_start',-1500,-235);stop=value('falloff_end',-1500,-395)
  delta=mathnode('Distance beyond start','SUBTRACT',-1090,-190,path.outputs['Ray Length'],start)
  span=mathnode('Fade interval','SUBTRACT',-1290,-450,stop,start)
  safe=mathnode('Safe interval','MAXIMUM',-1090,-445,span,.00001)
  t=mathnode('Linear fade','DIVIDE',-885,-205,delta,safe,True)
  enabled=mathnode('Apply distance fade','MULTIPLY',-660,-195,t,value('use_falloff',-890,-447))
  attenuation=mathnode('Remaining light','SUBTRACT',-435,-177,1.,enabled,True)
  gain=mathnode('Total weight','MULTIPLY',15,324,camera,attenuation)
  base=node('NodeGroupInput','Existing color',10,90)
  mul=node('ShaderNodeMixRGB','Preserve tint',265,190);mul.blend_type='MULTIPLY';mul.use_clamp=False
  mul.inputs[0].default_value=1.
  link(base.outputs['Base'],mul.inputs[1]);link(gain,mul.inputs[2])
  out=node('NodeGroupOutput','Output',500,165);link(mul.outputs[0],out.inputs['Color'])
  return tree
 except Exception:
  bpy.data.node_groups.remove(tree);raise

def _r117_apply(ob,tree,paired):
 if not ob or not ob.is_editable:return
 d=ob.data
 if d.users>1 or not d.is_editable:ob.data=d=d.copy()
 if tree:
  if not d.use_nodes:
   d['_al117_ray_auto']=True;d.use_nodes=True
  if d.get('_al116_auto'):
   del d['_al116_auto'];d['_al117_ray_auto']=True
 if paired and d.get('_al117_ray_auto'):del d['_al117_ray_auto']
 nt=d.node_tree
 if not nt:return
 if not tree:
  for n in list(nt.nodes):
   if not n.get('_al117_ray_filter'):continue
   socket=n.inputs[0]
   src=socket.links[0].from_socket if socket.is_linked else None
   for wire in list(n.outputs[0].links):
    dst=wire.to_socket;nt.links.remove(wire)
    if src:nt.links.new(src,dst)
    else:dst.default_value=tuple(socket.default_value)
   nt.nodes.remove(n)
  if d.get('_al117_ray_auto'):
   del d['_al117_ray_auto']
   if any(n.get('_al116_filter') for n in nt.nodes):d['_al116_auto']=True
   else:d.use_nodes=False
  return
 for emission in list(nt.nodes):
  if emission.type!='EMISSION':continue
  dst=emission.inputs['Color']
  if dst.is_linked and dst.links[0].from_node.get('_al116_filter'):
   dst=dst.links[0].from_node.inputs[0]
  wire=dst.links[0] if dst.is_linked else None
  if wire and wire.from_node.get('_al117_ray_filter'):
   if wire.from_node.node_tree!=tree:wire.from_node.node_tree=tree
   continue
  n=nt.nodes.new('ShaderNodeGroup');n.node_tree=tree;n.label='Area • Ray controls'
  n['_al117_ray_filter']=True
  n.location=(emission.location.x-445,emission.location.y+262)
  n.inputs[0].default_value=tuple(dst.default_value)
  if wire:
   prev=wire.from_socket
   nt.links.new(prev,n.inputs[0]);nt.links.remove(wire)
  nt.links.new(n.outputs[0],dst)

def ray117_sync(l):
 if not l or l.type!='LIGHT' or l.data.type!='AREA' or not l.is_editable or l.get('_as82_ray') or l.get('as6_helper'):return
 enabled=l.al117_ray.enabled
 if not enabled and not l.get('_al117_ray_active'):return
 tree=l.get('_al117_ray_tree')
 if enabled:
  if not tree or tree.get('_al117_ray_owner')!=l:
   tree=_r117_build(l);l['_al117_ray_tree']=tree
  if not l.get('_al117_ray_active'):l['_al117_ray_active']=True
 fill=l.get('as6_fill')
 sources=[l]+([fill]+channel_parts(l) if fill else [])
 for ob in sources:_r117_apply(ob,tree if enabled else None,bool(fill))
 if not enabled:
  if '_al117_ray_active' in l:del l['_al117_ray_active']
  if '_al117_ray_tree' in l:del l['_al117_ray_tree']
  if tree and tree.get('_al117_ray_owner')==l and tree.users==0:bpy.data.node_groups.remove(tree)

def _r117_changed(g,c):
 if g.enabled:g.id_data.al15_ray_open=True
 ray117_sync(g.id_data)
 _mesh_filters15(g.id_data)

class AL117_PG_ray(bpy.types.PropertyGroup):
 enabled:bpy.props.BoolProperty(name='Ray controls',default=False,update=_r117_changed,options=set(),description='Add a reversible color filter to top-level Emission nodes')
 gi:bpy.props.FloatProperty(name='GI contribution',description='Scale all paths with Ray Depth above one, including secondary reflection and refraction',min=0.,max=100.,soft_max=1.,default=1.)
 camera:bpy.props.FloatProperty(name='Camera contribution',description='Scale only rays reported as camera rays. This cannot make an invisible Area emitter visible',min=0.,max=100.,soft_max=1.,default=1.)
 use_gi_limit:bpy.props.BoolProperty(name='Limit GI depth',default=False)
 gi_max_depth:bpy.props.IntProperty(name='GI Max Depth',description='Additional path bounces after direct lighting. Zero keeps direct light only',default=4,min=0,max=1024,soft_max=16)
 use_falloff:bpy.props.BoolProperty(name='Distance fade',description='Linear attenuation on top of existing falloff, measured over the current ray segment',default=False)
 falloff_start:bpy.props.FloatProperty(name='Falloff Start',description='Full multiplier through this distance',min=0.,default=1.,subtype='DISTANCE')
 falloff_end:bpy.props.FloatProperty(name='Falloff End',description='Zero multiplier from this distance onward',min=.00001,default=10.,subtype='DISTANCE')

def ray117_ui(col,l):
 while hasattr(col,'_l') and not isinstance(col,bpy.types.UILayout):col=col._l
 g=l.al117_ray
 box=col.box()
 if not _section15(box,l,'al15_ray_open',g,'enabled','Ray controls'):return
 if not l.data.node_tree or not any(n.type=='EMISSION' for n in l.data.node_tree.nodes):
  box.label(text='Requires a top-level Emission node',icon='ERROR');return
 box.prop(g,'gi',slider=True)
 box.prop(g,'use_gi_limit')
 if g.use_gi_limit:box.prop(g,'gi_max_depth')
 if not _mesh17(l) or (l.get('_al15_active') and l['_al15_active'].visible_camera):
  box.prop(g,'camera',slider=True)
  box.label(text='Camera rays only. Visibility unchanged.',icon='INFO')
 box.prop(g,'use_falloff')
 if g.use_falloff:
  box.prop(g,'falloff_start');box.prop(g,'falloff_end')
  if g.falloff_end<=g.falloff_start:box.label(text='End must exceed Start for a gradual fade',icon='ERROR')

def register_ray117():
 bpy.utils.register_class(AL117_PG_ray)
 bpy.types.Object.al117_ray=bpy.props.PointerProperty(type=AL117_PG_ray)
def unregister_ray117():
 del bpy.types.Object.al117_ray
 bpy.utils.unregister_class(AL117_PG_ray)

# Blender Area power calculator. May be imported or embedded in the add-on.
import bpy
from math import pi as _ph117_pi, isfinite as _ph117_finite

_ph117_units = (
    ('W', 'Watts (W)', 'Total radiant power'),
    ('LM', 'Lumens (lm)', 'Total luminous flux'),
    ('NIT', 'Nits (cd/m²)', 'Uniform luminance over one diffuse face'),
    ('RADIANCE', 'Radiance (W/sr/m²)', 'Uniform radiance over one diffuse face'),
    ('CD', 'Candelas (cd) · on axis', 'Normal intensity of a one-sided Lambertian source'),
    ('EXITANCE', 'Luminous Exitance (lm/m²)', 'Luminous flux per square metre of emitting area'),
)
_ph117_luminous = {'LM', 'NIT', 'CD', 'EXITANCE'}
_ph117_surface = {'NIT', 'RADIANCE', 'EXITANCE'}
_ph117_lambert = {'NIT', 'RADIANCE', 'CD'}


def photometric117_watts(unit, value, efficacy=0.0, area_m2=None):
    """Return one face's base radiant watts. Raise ValueError for unsupported inputs."""
    if unit not in _ph117_luminous | {'W', 'RADIANCE'}:
        raise ValueError('Choose a physical unit. Image has no absolute conversion.')
    if not _ph117_finite(value) or value <= 0:
        raise ValueError('Enter a positive intensity.')
    if unit in _ph117_surface:
        if area_m2 is None or not _ph117_finite(area_m2) or area_m2 <= 0:
            raise ValueError('A positive emitting area is required.')
        value *= area_m2
    if unit in _ph117_lambert:
        value *= _ph117_pi
    if unit in _ph117_luminous:
        if not _ph117_finite(efficacy) or not 0 < efficacy <= 683.01:
            raise ValueError('Enter photopic efficacy in (0, 683.01] lm/W.')
        value /= efficacy
    if not _ph117_finite(value) or not 1.17549436e-38 <= value <= 3.4028234e38:
        raise ValueError('The calculated power is outside the supported range.')
    return value


def _ph117_scale(scene):
    units = scene.unit_settings
    # Blender hides scale_length when units are disabled.
    return 1.0 if units.system == 'NONE' else float(units.scale_length)


def photometric117_area(l, scene):
    """World area of a planar Blender Area emitter, in displayed square metres."""
    d = l.data
    if l.type != 'LIGHT' or d.type != 'AREA' or d.shape not in {'RECTANGLE', 'SQUARE', 'DISK', 'ELLIPSE'}:
        raise ValueError('Choose a planar Area light.')
    width = d.size
    height = d.size_y if d.shape in {'RECTANGLE', 'ELLIPSE'} else width
    scale = _ph117_scale(scene)
    m = l.matrix_world.to_3x3()
    x, y = m.col[0], m.col[1]
    if min(width, height, x.length, y.length, scale) <= 0:
        raise ValueError('Check light dimensions and scene scale.')
    if abs(x.dot(y)) > 1e-5 * x.length * y.length:
        raise ValueError('Remove world shear for a reliable area.')
    area = width * height * x.cross(y).length * scale ** 2
    if d.shape in {'DISK', 'ELLIPSE'}:
        area *= _ph117_pi / 4
    if not _ph117_finite(area) or area <= 0:
        raise ValueError('The world area is outside the supported range.')
    return area


def _ph117_light(context):
    if not context.scene or not context.view_layer:
        return None
    l = locked(context)
    if not l or context.scene.objects.get(l.name) != l:
        l = context.view_layer.objects.active
    if (l and l.type == 'LIGHT' and l.data.type == 'AREA' and l.is_editable
            and not _mesh17(l) and not l.get('as6_helper') and not l.get('_as82_ray')):
        return l
    return None


def _ph117_animated(owner, path):
    anim = owner.animation_data
    if not anim:
        return False
    if anim.drivers.find(path) is not None:
        return True
    # Check only the owner's slot. Other animated properties, e.g. location, are fine.
    refs = [anim]
    if anim.use_nla:
        refs.extend(s for t in anim.nla_tracks if not t.mute for s in t.strips if not s.mute)
    for ref in refs:
        if getattr(ref, 'type', '') == 'META':
            refs.extend(s for s in ref.strips if not s.mute)
            continue
        action = getattr(ref, 'action', None)
        slot = getattr(ref, 'action_slot', None)
        if not action or not slot:
            continue
        for layer in action.layers:
            for strip in layer.strips:
                bag = strip.channelbag(slot)
                if bag and any(f.data_path == path for f in bag.fcurves):
                    return True
    return False


def _ph117_power(l, scene, unit, value, efficacy):
    d = l.data
    if not d.is_editable or d.users > 1:
        raise ValueError('Use editable single-user light data.')
    if not getattr(d, 'normalize', False):
        raise ValueError('Enable Same Power at Any Size (Normalize).')
    if getattr(getattr(d, 'cycles', None), 'is_portal', False):
        raise ValueError('A portal has no independent power.')
    if unit in _ph117_lambert and abs(d.spread - _ph117_pi) > 1e-5:
        raise ValueError('Set Spread to 180° for this diffuse conversion.')
    fill = l.get('as6_fill')
    paired = 'as6_power' in l
    if paired != bool(fill) or (fill and fill.parent != l):
        raise ValueError('Repair the shadow pair before converting.')
    if _ph117_animated(l if paired else d, '["as6_power"]' if paired else 'energy'):
        raise ValueError('Base power has a driver or keyframes.')
    area = photometric117_area(l, scene) if unit in _ph117_surface else None
    watts = photometric117_watts(unit, value, efficacy, area)
    if watts > d.bl_rna.properties['energy'].hard_max:
        raise ValueError('Power exceeds Blender’s limit.')
    return watts


class AL117_OT_photometric(bpy.types.Operator):
    bl_idname = 'al117.photometric'
    bl_label = 'Convert Intensity to Base Power'
    bl_description = 'Calculate and apply radiant watts once, before exposure and filters'
    bl_options = {'UNDO'}

    unit: bpy.props.EnumProperty(name='Units', items=_ph117_units, default='LM', options={'SKIP_SAVE'})
    value: bpy.props.FloatProperty(name='Intensity', min=0, precision=5, options={'SKIP_SAVE'})
    efficacy: bpy.props.FloatProperty(
        name='Luminous Efficacy (lm/W)', min=0, precision=4, options={'SKIP_SAVE'},
        description='Photopic lumens per radiant watt for this spectrum. Electrical lamp efficiency differs')

    @classmethod
    def poll(cls, context):
        return _ph117_light(context) is not None

    def invoke(self, context, event):
        self._owner = _ph117_light(context).as_pointer()
        return context.window_manager.invoke_props_dialog(self, width=420)

    def _light(self, context):
        l = _ph117_light(context)
        if not l or l.as_pointer() != getattr(self, '_owner', l.as_pointer()):
            raise ValueError('The selected or locked Area light changed.')
        return l

    def draw(self, context):
        col = self.layout.column()
        try:
            l = self._light(context)
            col.label(text=l.name, icon='LIGHT_AREA')
            col.prop(self, 'unit')
            col.prop(self, 'value')
            if self.unit in _ph117_luminous:
                col.prop(self, 'efficacy')
                col.label(text='Use lumens per radiant watt for this spectrum.')
            if self.unit in _ph117_lambert:
                col.label(text='One uniform Lambertian face, spread 180°.')
            if self.unit in _ph117_surface:
                area = photometric117_area(l, context.scene)
                scale = _ph117_scale(context.scene)
                col.label(text=f'World area {area:.6g} m² · 1 BU = {scale:.6g} m')
                col.label(text='Convert again after changing dimensions.')
            watts = _ph117_power(l, context.scene, self.unit, self.value, self.efficacy)
            col.label(text=f'Base power {watts:.7g} W before exposure and filters.', icon='INFO')
        except ValueError as exc:
            col.label(text=str(exc), icon='INFO')

    def execute(self, context):
        try:
            l = self._light(context)
            watts = _ph117_power(l, context.scene, self.unit, self.value, self.efficacy)
            if 'as6_power' in l:
                l['as6_power'] = watts
            else:
                l.data.energy = watts
            l.update_tag()
        except (ValueError, TypeError, RuntimeError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, f'{l.name} base power set to {watts:.7g} W')
        return {'FINISHED'}


def photometric_ui(col, l):
    row = col.row()
    row.enabled = _ph117_light(bpy.context) == l
    row.operator('al117.photometric', text='Convert Intensity Units')
    if not getattr(l.data, 'normalize', False):
        col.label(text='Conversion requires Normalize.', icon='INFO')


def register_photometric():
    bpy.utils.register_class(AL117_OT_photometric)


def unregister_photometric():
    bpy.utils.unregister_class(AL117_OT_photometric)

# Optional viewport only. No callbacks write to scene data during draw.
_guides117_handle=None
_guides117_error=''
_guides117_draws=0
def _toggle13(s,c):
 _clear13()
 _guide117_redraw(s,c)

def _guide117_redraw(g,c):
 if c and c.screen:
  for ar in c.screen.areas:
   if ar.type=='VIEW_3D':ar.tag_redraw()

class AL117_PG_guides(bpy.types.PropertyGroup):
 wire:bpy.props.BoolProperty(name='Wireframe',description='Show beam, direction and the preview plane for the active Area',options=set(),update=_guide117_redraw)
 blend:bpy.props.BoolProperty(name='Blend Object Color',description='Use the object display color for the guides. Render tint is unchanged',options=set(),update=_guide117_redraw)
 illumination:bpy.props.BoolProperty(name='Illumination',description='Preview direct Area lighting on meshes in Solid Studio perspective. Object Mode only. For shadows, materials and Gobo use Rendered',default=True,options=set(),update=_toggle13)
 show:bpy.props.BoolProperty(name='Guide Plane',description='Approximate falloff on a virtual plane normal to the selected Area. Viewport only',options=set(),update=_show15)
 intensity:bpy.props.FloatProperty(name='Illumination Adjustment',description='Viewport brightness only. Does not change Cycles energy or passes',default=1,min=0,soft_max=10,step=1,precision=3,update=_guide117_redraw)
 distance:bpy.props.FloatProperty(name='Preview Distance',subtype='DISTANCE',default=3,min=.001,soft_max=20,update=_guide117_redraw)

def _guide117_geometry(l):
 import math
 from mathutils import Vector
 d=l.data;g=l.al117_guides;m=l.matrix_world
 cx,cy,cz=m.to_3x3().col
 size=d.size_y if d.shape in ('RECTANGLE','ELLIPSE') else d.size
 a,b=.5*cx.length*d.size,.5*cy.length*size
 dx=cx.normalized();dy=cy.normalized();z=cz.normalized()
 p=m.translation;q=p-z*g.distance
 # An unbounded hemisphere has no finite footprint. Limit this drawing to +/-60 deg.
 spread=min(math.pi/3,.5*d.spread)
 extent=math.tan(spread)*g.distance
 radii=(a+extent,b+extent)
 disk=d.shape in {'ELLIPSE','DISK'}
 def ring(center,w,h):
  if not disk:return [center+dx*(x*w)+dy*(y*h) for x,y in ((-1,-1),(1,-1),(1,1),(-1,1))]
  return [center+dx*(w*math.cos(i*math.pi/20))+dy*(h*math.sin(i*math.pi/20)) for i in range(40)]
 lines=[]
 if g.wire:
  A=ring(p,a,b);B=ring(q,*radii)
  for row in [A,B]:
   for i in range(len(row)):lines.extend((row[i-1],row[i]))
  for i in range(0,len(A),len(A)//4):lines.extend((A[i],B[i]))
  lines.extend((p,q))
 energy=l.get('as6_power',d.energy)
 face=max(.00001,4*a*b*(math.pi*.25 if disk else 1))
 lum=energy*(2.**max(-32,min(32,d.exposure)))*g.intensity/(face+g.distance**2*6.)
 if not d.normalize:lum*=face
 if getattr(l,'al117_ray',None) and l.al117_ray.enabled and l.al117_ray.use_falloff:
  ctrl=l.al117_ray
  lum*=max(0,min(1,1-(g.distance-ctrl.falloff_start)/max(.00001,ctrl.falloff_end-ctrl.falloff_start)))
 amount=.72*lum/(lum+4.)
 return lines,q,ring(q,*radii),amount
def _guide117_draw():
 global _guides117_error,_guides117_draws
 c=bpy.context
 if not c.area or c.area.type!='VIEW_3D' or not c.space_data.overlay.show_overlays:return
 l=area_of(c.view_layer.objects.active)
 if not l or not l.visible_get() or l.get('_as82_ray'):return
 g=l.al117_guides
 if l.get('_al15_mode') or not(g.wire or g.show):return
 try:
  import gpu
  from gpu_extras.batch import batch_for_shader
  lines,center,ring,alpha=_guide117_geometry(l)
  tint=tuple(l.data.color)
  color=tuple(l.color[:3]) if g.blend else tint
  state=gpu.state
  old=state.blend_get(),state.depth_test_get(),state.depth_mask_get()
  try:
   state.depth_mask_set(False);state.depth_test_set('LESS_EQUAL');state.blend_set('ALPHA')
   if g.show and alpha>0:
    shader=gpu.shader.from_builtin('SMOOTH_COLOR')
    pos=[center]+ring
    cols=[(*tint,alpha)]+[(*tint,alpha*.12)]*len(ring)
    mesh=batch_for_shader(shader,'TRIS',{'pos':pos,'color':cols},indices=[(0,i+1,1+(i+1)%len(ring)) for i in range(len(ring))])
    shader.bind();mesh.draw(shader)
   if lines:
    shader=gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
    batch=batch_for_shader(shader,'LINES',{'pos':lines})
    shader.bind();shader.uniform_float('viewportSize',state.viewport_get()[2:])
    shader.uniform_float('lineWidth',1.45);shader.uniform_float('color',(*color,.87))
    batch.draw(shader)
   _guides117_draws+=1
  finally:
   state.blend_set(old[0]);state.depth_test_set(old[1]);state.depth_mask_set(old[2])
 except Exception as exc:
  if _guides117_error!=str(exc):
   _guides117_error=str(exc);traceback.print_exc()

def guides117_ui(col,l):
 while hasattr(col,'_l') and not isinstance(col,bpy.types.UILayout):col=col._l
 box=col.box();box.use_property_split=False
 box.label(text='Viewport Preview',icon='HIDE_OFF')
 g=l.al117_guides
 row=box.row(align=True)
 row.prop(g,'wire',toggle=True);row.prop(g,'illumination',toggle=True)
 if g.illumination or g.show:box.prop(g,'intensity',slider=True)
 if g.illumination and _pv13_warning:box.label(text=_pv13_warning,icon='INFO')
 if g.wire:
  box.prop(g,'blend')
  if g.blend:box.prop(l,'color',text='Guide Color')
 opened=_section15(box,l,'al15_guide_open',g,'show','Guide Plane')
 if not opened:
  if g.wire and not g.show:box.prop(g,'distance')
  return
 box.prop(g,'distance')
 box.label(text='Guides need selection and Overlays',icon='INFO')
 if l.data.spread>2.0944:box.label(text='Guide angle capped at 120°')
 if _guides117_error:box.label(text='Preview unavailable',icon='ERROR')

def register_guides117():
 global _guides117_handle
 bpy.utils.register_class(AL117_PG_guides)
 bpy.types.Object.al117_guides=bpy.props.PointerProperty(type=AL117_PG_guides)
 if not bpy.app.background:_guides117_handle=bpy.types.SpaceView3D.draw_handler_add(_guide117_draw,(),'WINDOW','POST_VIEW')
def unregister_guides117():
 global _guides117_handle
 if _guides117_handle is not None:
  bpy.types.SpaceView3D.draw_handler_remove(_guides117_handle,'WINDOW')
  _guides117_handle=None
 del bpy.types.Object.al117_guides
 bpy.utils.unregister_class(AL117_PG_guides)


# Opt-in display surface for otherwise invisible Cycles Area emitters.
import bpy

def camera117_panel(l):
 return next((x for x in l.children if x.get('_al117_camera_surface') and x.type=='MESH'),None)

def _cam117_drive(dst,path,l,expr,paths,index=-1):
 d=dst.driver_add(path,index).driver;d.type='SCRIPTED'
 for name,key in paths.items():
  v=d.variables.new();v.name=name;v.type='SINGLE_PROP'
  t=v.targets[0];t.id=l;t.data_path=key
  if key=='["as6_power"]' and hasattr(t,'use_fallback_value'):
   t.use_fallback_value=True;t.fallback_value=-1.
 d.expression=expr

def _cam117_material(m,l,height,disc):
 m.use_nodes=True
 if hasattr(m,'cycles') and hasattr(m.cycles,'emission_sampling'):m.cycles.emission_sampling='NONE'
 nt=m.node_tree;nt.nodes.clear()
 def new(kind,x,y):
  n=nt.nodes.new(kind);n.location=(x,y);return n
 link=nt.links.new
 emit=new('ShaderNodeEmission',-265,10)
 for i in range(3):
  _cam117_drive(emit.inputs['Color'],'default_value',l,'v',{'v':'data.color['+str(i)+']'},i)
 power=new('ShaderNodeValue',-735,150);power.label='Camera radiance'
 args={'p':'data.energy','ev':'data.exposure','x':'data.size','y':height,'norm':'data.normalize','cam':'al117_ray.camera'}
 watts='p'
 if 'as6_power' in l or bpy.types.DriverTarget.bl_rna.properties.get('use_fallback_value'):
  args['w']='["as6_power"]';watts='(w if w>=0 else p)'
 area='x*y*0.7853981634' if disc else 'x*y'
 expr=watts+'*cam*pow(2,ev)/(3.141592654*(max(0.000001,'+area+') if norm else 1))'
 _cam117_drive(power.outputs[0],'default_value',l,expr,args)
 link(power.outputs[0],emit.inputs['Strength'])
 geo=new('ShaderNodeNewGeometry',-950,585)
 path=new('ShaderNodeLightPath',-950,970)
 def fn(op,x,y,left,right):
  n=new('ShaderNodeMath',x,y);n.operation=op
  link(left,n.inputs[0]);link(right,n.inputs[1]);return n.outputs[0]
 isfront=fn('GREATER_THAN',-595,756,path.outputs['Is Camera Ray'],geo.outputs['Backfacing'])
 positive=new('ShaderNodeMath',-481,385);positive.operation='GREATER_THAN';positive.inputs[1].default_value=0.
 link(power.outputs[0],positive.inputs[0])
 mask=fn('MULTIPLY',-245,574,isfront,positive.outputs[0])
 trans=new('ShaderNodeBsdfTransparent',-258,224)
 mix=new('ShaderNodeMixShader',20,290);out=new('ShaderNodeOutputMaterial',277,291)
 link(mask,mix.inputs[0]);link(trans.outputs[0],mix.inputs[1]);link(emit.outputs[0],mix.inputs[2])
 link(mix.outputs[0],out.inputs['Surface'])

class AL117_OT_camera_surface(bpy.types.Operator):
 bl_idname='al117.camera_surface'
 bl_label='Create Camera Surface'
 bl_description='Add a camera-only front face following this Area light. The shape is captured now. Width, height, RGB, camera gain and power follow the light'
 bl_options={'UNDO'}
 source_name:bpy.props.StringProperty(options={'HIDDEN','SKIP_SAVE'})
 def execute(self,c):
  import math
  l=c.scene.objects.get(self.source_name) if self.source_name else (locked(c) if 'locked' in globals() else None) or c.active_object
  if l and l.get('as6_source'):l=l['as6_source']
  if c.scene.render.engine!='CYCLES' or not l or l.type!='LIGHT' or l.data.type!='AREA' or l.get('_as82_ray'):
   self.report({'WARNING'},'Choose a Cycles Area light');return {'CANCELLED'}
  if _mesh17(l):return {'CANCELLED'}
  shape=l.data.shape
  if shape not in {'SQUARE','DISK','RECTANGLE','ELLIPSE'}:
   self.report({'WARNING'},'Unsupported Area shape');return {'CANCELLED'}
  if camera117_panel(l):
   self.report({'INFO'},'This Area already has a camera surface');return {'CANCELLED'}
  disc=shape in {'DISK','ELLIPSE'}
  height='data.size_y' if shape in {'RECTANGLE','ELLIPSE'} else 'data.size'
  points=[(.5*math.cos(i*math.pi/32),-.5*math.sin(i*math.pi/32),0.) for i in range(64)] if disc else [(-.5,-.5,0),(-.5,.5,0),(.5,.5,0),(.5,-.5,0)]
  if not l.is_editable or l.is_property_readonly('visible_camera'):
   self.report({'WARNING'},'Camera control requires an editable Area light');return {'CANCELLED'}
  ob=mesh=mat=None
  try:
   name='Camera surface | '+l.name
   mesh=bpy.data.meshes.new(name);mesh.from_pydata(points,[],[tuple(range(len(points)))]);mesh.update()
   ob=bpy.data.objects.new(name,mesh);ob.parent=l;ob['_al117_camera_surface']=shape
   for prop in ('visible_diffuse','visible_glossy','visible_shadow','visible_transmission','visible_volume_scatter'):setattr(ob,prop,False)
   ob.visible_camera=True;ob.lightgroup=l.lightgroup
   ob.display_type='WIRE'
   for i,key in enumerate(('data.size',height)):_cam117_drive(ob,'scale',l,'v',{'v':key},i)
   _cam117_drive(ob,'hide_render',l,'v',{'v':'hide_render'})
   mat=bpy.data.materials.new(name);mat['_al117_generated']=True;_cam117_material(mat,l,height,disc);mesh.materials.append(mat)
   local={c.scene.collection,*c.scene.collection.children_recursive}
   coll=next((x for x in l.users_collection if x.is_editable and x in local),c.scene.collection)
   coll.objects.link(ob)
   ob['_al117_restore_camera']=bool(l.visible_camera)
   l.visible_camera=False
   if l.get('as6_fill'):l['as6_fill'].visible_camera=False
  except Exception as exc:
   if ob is not None:bpy.data.objects.remove(ob,do_unlink=True)
   if mesh is not None and not mesh.users:bpy.data.meshes.remove(mesh)
   if mat is not None and not mat.users:bpy.data.materials.remove(mat)
   self.report({'ERROR'},str(exc));return {'CANCELLED'}
  return {'FINISHED'}

class AL117_OT_camera_restore(bpy.types.Operator):
 bl_idname='al117.camera_restore'
 bl_label='Remove Camera Surface'
 bl_description='Remove the generated camera face and return the light to its original camera visibility'
 bl_options={'UNDO'}
 source_name:bpy.props.StringProperty(options={'HIDDEN','SKIP_SAVE'})
 def execute(self,c):
  l=c.scene.objects.get(self.source_name)
  panel=camera117_panel(l) if l else None
  if not panel or not l.is_editable or not panel.is_editable:return {'CANCELLED'}
  if panel.children:
   self.report({'WARNING'},'Detach children before removing this surface');return {'CANCELLED'}
  state=panel.get('_al117_restore_camera',False)
  mesh=panel.data;mat=panel.active_material
  bpy.data.objects.remove(panel,do_unlink=True)
  if not mesh.users:bpy.data.meshes.remove(mesh)
  if mat and not mat.users and mat.get('_al117_generated'):bpy.data.materials.remove(mat)
  l.visible_camera=state
  if l.get('as6_fill'):l['as6_fill'].visible_camera=state
  return {'FINISHED'}

def camera117_ui(col,l):
 while hasattr(col,'_l') and not isinstance(col,bpy.types.UILayout):col=col._l
 if bpy.context.scene.render.engine!='CYCLES':return
 ob=camera117_panel(l)
 if ob:
  col.prop(ob,'visible_camera',text='Camera Surface')
  if l.visible_camera:
   col.prop(l,'visible_camera',text='Hide overlapping native light',invert_checkbox=True)
  if not l.al117_ray.enabled:col.prop(l.al117_ray,'camera',text='Camera contribution',slider=True)
  if ob['_al117_camera_surface']!=l.data.shape:col.label(text='Recreate surface after shape change',icon='INFO')
  col.operator('al117.camera_restore',icon='X').source_name=l.name
 else:col.operator('al117.camera_surface',text='Create Camera Surface',icon='CAMERA_DATA').source_name=l.name

def register_camera117():
 bpy.utils.register_class(AL117_OT_camera_surface)
 bpy.utils.register_class(AL117_OT_camera_restore)
def unregister_camera117():
 bpy.utils.unregister_class(AL117_OT_camera_restore)
 bpy.utils.unregister_class(AL117_OT_camera_surface)

# Perspective lighting is display-only. Never modify real lights, materials,
# the view's shading mode, or the scene renderer from a draw callback.
_pv13_shader = _pv13_handle = None
_pv13_cache = {}
_pv13_warning = _pv13_error = ''
_pv13_max_lights = 24
_pv13_max_corners = 1800000
_pv13_max_objects = 2500

def _shader13():
    import gpu
    info = gpu.types.GPUShaderCreateInfo()
    link = gpu.types.GPUStageInterfaceInfo('al13_surface')
    link.smooth('VEC3','vPosition')
    link.smooth('VEC3','vNormal')
    link.smooth('VEC3','vColor')
    info.typedef_source('struct PreviewLightSet { mat4 vp; vec4 meta; vec4 lights[%d]; };' % (5*_pv13_max_lights))
    info.uniform_buf(0,'PreviewLightSet','lighting')
    info.push_constant('MAT4','objectMatrix')
    info.push_constant('VEC4','tint')
    info.vertex_in(0,'VEC3','pos')
    info.vertex_in(1,'VEC3','normalIn')
    info.vertex_in(2,'VEC3','surface')
    info.vertex_out(link)
    info.fragment_out(0,'VEC4','fragColor')
    info.vertex_source("""
    void main(){
        vec4 p = objectMatrix * vec4(pos,1.0);
        vPosition = p.xyz;
        vNormal = transpose(inverse(mat3(objectMatrix))) * normalIn;
        vColor = mix(surface, tint.rgb, tint.a);
        gl_Position = lighting.vp * p;
        gl_Position.z -= 0.0000008 * gl_Position.w;
    }""")
    info.fragment_source("""
    void main(){
        vec3 N = normalize(vNormal);
        vec3 E = vec3(0.0);
        for (int i=0; i<int(lighting.meta.x); ++i) {
            int k = 5*i;
            vec4 P = lighting.lights[k];
            vec4 X = lighting.lights[k+1];
            vec4 Y = lighting.lights[k+2];
            vec4 Z = lighting.lights[k+3];
            vec4 C = lighting.lights[k+4];
            vec3 delta = P.xyz - vPosition;
            float h = dot(delta,Z.xyz);
            if (h <= 0.0) continue;
            float dist = length(delta);
            float fade = Y.w>0.0 ? clamp((Y.w-dist)/max(Y.w-X.w,0.00001),0.0,1.0) : 1.0;
            if (fade<=0.0) continue;
            // Four symmetric surface samples, normalized for a one-sided emitter.
            vec3 ux = X.xyz * 0.5;
            vec3 uy = Y.xyz * 0.5;
            float f = 0.0;
            for(int j=0;j<4;++j) {
                vec3 L = delta + ((j==0||j==1) ? ux : -ux) + ((j==0||j==2) ? uy : -uy);
                float r2 = max(dot(L,L),0.000001);
                float cosOut = clamp(h*inversesqrt(r2),0.0,1.0);
                float cosIn = max(dot(N,L)*inversesqrt(r2),0.0);
                float beam = clamp((cosOut-Z.w)/max(1.0-Z.w,0.00001),0.0,1.0);
                float fall = C.w < 0.5 ? 1.0/(r2+P.w) : (C.w<1.5 ? inversesqrt(r2+P.w) : 1.0);
                f += beam*cosIn*fall;
            }
            E += C.rgb * (0.25 * f * fade);
        }
        // Bounded display response for the Workbench color target.
        vec3 c = max(vColor,vec3(0.0)) * (E + vec3(0.000008));
        vec3 mapped = sqrt(c/(1.0+c));
        fragColor = vec4(mapped,lighting.meta.y);
    }""")
    return gpu.shader.create_from_info(info)

def _data13(l):
    import math
    d = l.data
    if not l.al117_guides.illumination or l.get('_al15_mode'):return None
    world = l.matrix_world
    x,y,z = world.to_3x3().col
    disc = d.shape in {'ELLIPSE','DISK'}
    a = max(1e-6,0.5*d.size*x.length)
    b = max(1e-6,0.5*(d.size_y if d.shape in {'RECTANGLE','ELLIPSE'} else d.size)*y.length)
    face = a*b*(math.pi if disc else 4.)
    area_scale = 1.0 if d.normalize else face
    # Paired lights use a single master, independent of its helper split.
    paired = l.get('as6_fill') is not None
    watts = float(l.get('as6_power',d.energy)) if paired else d.energy
    diffuse = float(l.get('_as82_visible_diffuse',1.0)) if paired else float(l.visible_diffuse)
    gain = watts * l.al117_guides.intensity * area_scale * diffuse * (2.**max(-32.,min(32.,d.exposure))) / (math.pi**2)
    if not math.isfinite(gain) or min(x.length,y.length,z.length)<1e-9:return None
    rgb = np.array(d.color,dtype=np.float32)
    if getattr(d,'use_temperature',False) and hasattr(d,'temperature_color'):
        rgb *= np.asarray(d.temperature_color,dtype=np.float32)
    start = stop = 0.
    ray = getattr(l,'al117_ray',None)
    if ray and ray.enabled and ray.use_falloff:
        start,stop=ray.falloff_start,ray.falloff_end
    mode = {'LINEAR':1.,'CONSTANT':2.}.get(getattr(d,'b4d_falloff',''),0.)
    factor = .82 if disc else 1.
    return ((*world.translation,face*.065),
            (*(x.normalized()*(a*factor)),start),
            (*(y.normalized()*(b*factor)),stop),
            (*z.normalized(),max(0.,math.cos(d.spread*.5))),
            (*(rgb*max(0.,gain)),mode))

def _receiver13(l):
    # Use the Project receiver list already expanded by the add-on.
    col = l.light_linking.receiver_collection
    if not col:return None
    yes,no=set(),set()
    for ob,row in zip(col.objects,col.collection_objects):
        (yes if row.light_linking.link_state=='INCLUDE' else no).add(ob.original.as_pointer())
    for child,row in zip(col.children,col.collection_children):
        target = yes if row.light_linking.link_state=='INCLUDE' else no
        target.update(o.original.as_pointer() for o in child.all_objects)
    return yes,no

def _accept13(rule,key):
    return rule is None or ((not rule[0] or key in rule[0]) and key not in rule[1])

def _colors13(mesh):
    return tuple(tuple(mat.diffuse_color[:3]) if mat else (.8,.8,.8) for mat in mesh.materials)

def _batch13(shader,mesh,palette):
    from gpu_extras.batch import batch_for_shader
    # Corner normals preserve flat faces, smoothing, split edges and custom normals.
    count=len(mesh.loops)
    vertices=np.empty((len(mesh.vertices),3),dtype='f')
    mesh.vertices.foreach_get('co',vertices.ravel())
    indices=np.empty(count,dtype=np.int32)
    mesh.loops.foreach_get('vertex_index',indices)
    normals=np.empty((count,3),dtype='f')
    mesh.corner_normals.foreach_get('vector',normals.ravel())
    colors=np.full((count,3),palette[0] if palette else (.8,.8,.8),dtype='f')
    if len(palette)>1:
        slots=np.empty(len(mesh.polygons),dtype=np.int32)
        lengths=np.empty_like(slots)
        mesh.polygons.foreach_get('material_index',slots)
        mesh.polygons.foreach_get('loop_total',lengths)
        colors[:]=np.asarray(palette,dtype='f')[np.clip(slots,0,len(palette)-1)].repeat(lengths,axis=0)
    faces=np.empty((len(mesh.loop_triangles),3),dtype=np.int32)
    mesh.loop_triangles.foreach_get('loops',faces.ravel())
    return batch_for_shader(shader,'TRIS',{'pos':vertices[indices],'normalIn':normals,'surface':colors},indices=faces)


def _active13(c):
    sp,rv=c.space_data,c.region_data
    if not sp or sp.type!='VIEW_3D' or not rv or rv.view_perspective!='PERSP':return False
    if c.scene.render.engine not in {'CYCLES','BLENDER_EEVEE','BLENDER_EEVEE_NEXT'}:return False
    sh=sp.shading
    return (sh.type=='SOLID' and sh.light=='STUDIO' and sh.show_specular_highlight and
            not sh.show_xray and not getattr(rv,'use_clip_planes',False) and not getattr(rv,'use_box_clip',False) and
            sh.color_type in {'MATERIAL','OBJECT','SINGLE'} and c.mode=='OBJECT' and
            not bpy.app.is_job_running('RENDER'))

def _draw13_impl(c):
    global _pv13_shader,_pv13_warning
    import gpu
    _pv13_warning=''
    sp,rv=c.space_data,c.region_data
    sh=sp.shading
    if len(c.view_layer.objects)>_pv13_max_objects:
        _pv13_warning='Large scene: use Rendered'
        return
    items=c.visible_objects
    lights=[]
    for l in items:
        if l.type!='LIGHT' or l.data.type!='AREA' or l.get('as6_helper') or l.get('_as82_ray'):continue
        if l.get('b4d_type','area_light')!='area_light':continue
        light=_data13(l)
        if light is not None:
            lights.append((light,_receiver13(l)))
            if len(lights)>_pv13_max_lights:break
    if not lights:
        _pv13_cache.clear()
        return
    if len(lights)>_pv13_max_lights:
        _pv13_warning='Many lights: use Rendered'
        return
    dg=c.evaluated_depsgraph_get()
    parts=[]
    corners=0
    keys=set()
    for ob in items:
        if ob.type!='MESH' or ob.display_type in {'BOUNDS','WIRE'} or ob.show_in_front or ob.get('_al117_camera_surface'):continue
        obj=ob.evaluated_get(dg)
        mesh=obj.data
        count=len(mesh.loops)
        if not count:continue
        corners+=count
        if corners>_pv13_max_corners:
            _pv13_warning='Dense mesh: use Rendered'
            return
        key=ob.original.as_pointer()
        keys.add(key)
        parts.append((key,obj,mesh,count))
    if not parts:return
    for key in _pv13_cache.keys()-keys:del _pv13_cache[key]
    if _pv13_shader is None:_pv13_shader=_shader13()
    shader=_pv13_shader
    blocks={}
    state=gpu.state
    old=state.blend_get(),state.depth_test_get(),state.depth_mask_get()
    try:
        state.depth_mask_set(False)
        state.depth_test_set('LESS_EQUAL')
        state.blend_set('ALPHA')
        shader.bind()
        for key,obj,mesh,count in parts:
            chosen=tuple(i for i,(_,rule) in enumerate(lights) if _accept13(rule,key))
            if chosen not in blocks:
                buf=np.zeros((5+5*_pv13_max_lights,4),dtype='f')
                buf[:4]=np.asarray(rv.perspective_matrix).T
                buf[4,0]=len(chosen)
                buf[4,1]=.975
                for j,index in enumerate(chosen):buf[5+j*5:10+j*5]=lights[index][0]
                blocks[chosen]=gpu.types.GPUUniformBuf(buf)
            palette=_colors13(mesh)
            stamp=(mesh.as_pointer(),count,palette)
            hit=_pv13_cache.get(key)
            if hit is None or hit[0]!=stamp:
                hit=(stamp,_batch13(shader,mesh,palette))
                _pv13_cache[key]=hit
            tint=(0.,0.,0.,0.)
            if sh.color_type=='OBJECT':tint=(*obj.color[:3],1.)
            elif sh.color_type=='SINGLE':tint=(*sh.single_color,1.)
            shader.uniform_block('lighting',blocks[chosen])
            shader.uniform_float('objectMatrix',obj.matrix_world)
            shader.uniform_float('tint',tint)
            hit[1].draw(shader)
    finally:
        state.blend_set(old[0])
        state.depth_test_set(old[1])
        state.depth_mask_set(old[2])

def _draw13():
    global _pv13_warning,_pv13_error
    try:
        if _pv13_error or not _active13(bpy.context):return
        _draw13_impl(bpy.context)
    except Exception:
        _pv13_error=traceback.format_exc()
        _pv13_warning='Preview unavailable. Toggle to retry'
        print(_pv13_error)

@bpy.app.handlers.persistent
def _clear13(*unused):
    global _pv13_warning,_pv13_error
    _pv13_cache.clear()
    _pv13_warning=_pv13_error=''

@bpy.app.handlers.persistent
def _changes13(scene,dg):
    if not _pv13_cache or dg.mode!='VIEWPORT':return
    for update in dg.updates:
        obj=update.id
        if isinstance(obj,bpy.types.Object) and obj.type=='MESH' and update.is_updated_geometry:
            _pv13_cache.pop(obj.original.as_pointer(),None)
        elif isinstance(obj,bpy.types.Mesh) and update.is_updated_geometry:
            _pv13_cache.clear()
            return


def _register13():
    global _pv13_handle
    if bpy.app.background:return
    for lst in (bpy.app.handlers.load_pre,bpy.app.handlers.undo_pre,bpy.app.handlers.redo_pre):lst.append(_clear13)
    bpy.app.handlers.depsgraph_update_post.append(_changes13)
    _pv13_handle=bpy.types.SpaceView3D.draw_handler_add(_draw13,(),'WINDOW','POST_VIEW')

def _unregister13():
    global _pv13_shader,_pv13_handle
    if _pv13_handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_pv13_handle,'WINDOW')
        _pv13_handle=None
    for lst in (bpy.app.handlers.load_pre,bpy.app.handlers.undo_pre,bpy.app.handlers.redo_pre):
        if _clear13 in lst:lst.remove(_clear13)
    if _changes13 in bpy.app.handlers.depsgraph_update_post:bpy.app.handlers.depsgraph_update_post.remove(_changes13)
    _clear13()
    _pv13_shader=None

def register():
 _install_view12()
 register_guides117();register_camera117()
 register_ray117();register_photometric()
 register_shapes();register_extras()
 register_gobo()
 register_project()
 register_fields()
 bpy.utils.register_class(AS8_OT_group)
 for seq,fn in handlers:seq.append(fn)
 bpy.utils.register_class(AS7_OT_setup)
 bpy.app.timers.register(tick,persistent=True)
 for x in (AS6_OT_export,AS6_OT_pair,AS6_PT_panel):bpy.utils.register_class(x)
 _register13()
def unregister():
 _om_unhook14()
 _unregister13()
 _restore_view12();_end12()
 unregister_camera117();unregister_guides117()
 unregister_photometric();unregister_ray117()
 unregister_extras();unregister_shapes()
 unregister_gobo()
 unregister_project()
 unregister_fields()
 for p,key,o,f in reversed(hooks):
  if p.get(key) is f:p[key]=o
 hooks.clear()
 bpy.utils.unregister_class(AS8_OT_group)
 for seq,fn in handlers:
  if fn in seq:seq.remove(fn)
 bpy.utils.unregister_class(AS7_OT_setup)
 if bpy.app.timers.is_registered(tick):bpy.app.timers.unregister(tick)
 for x in (AS6_PT_panel,AS6_OT_pair,AS6_OT_export):bpy.utils.unregister_class(x)









