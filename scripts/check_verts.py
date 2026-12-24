"""Skin report before any animation is trusted. blender -b --factory-startup -P check_verts.py -- model.glb   (or: blender -b file.blend -P check_verts.py --)
PASS needs: every vertex bound, no leg carrying the opposite leg's weights, no cracks at seams, few edges stretched past 3x."""
import bpy,sys,os,numpy as np
from collections import Counter
A=sys.argv[sys.argv.index('--')+1:]
if A: bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=A[0])
D=bpy.data; s=bpy.context.scene; arm=[o for o in D.objects if o.type=='ARMATURE'][0]
print('OBJ',[(o.name,o.type,len(o.data.vertices) if o.type=='MESH' else '') for o in D.objects])
me=max((o for o in D.objects if o.type=='MESH' and o.vertex_groups),key=lambda o:len(o.data.vertices)); m=me.data; n=len(m.vertices)
P=np.empty(n*3); m.vertices.foreach_get('co',P); P=P.reshape(-1,3); M=np.array(me.matrix_world); W0=P@M[:3,:3].T+M[:3,3]
g=[v.name for v in me.vertex_groups]; W=np.zeros((n,len(g)),np.float32); bone=np.array([x in arm.data.bones for x in g])
for v in m.vertices:
    for e in v.groups: W[v.index,e.group]=e.weight
W[:,~bone]=0; sm=W.sum(1); print('VERT',n,'faces',len(m.polygons),'UNBOUND',int((sm<1e-4).sum()),'sum_not_1',int((abs(sm-1)>.01).sum()),'max_bones',int((W>0).sum(1).max()))
key=np.round(W0,5); u,inv=np.unique(key,axis=0,return_inverse=True); inv=inv.ravel(); mean=np.zeros((len(u),len(g))); np.add.at(mean,inv,W); c=np.bincount(inv); mean/=c[:,None]
d=abs(W-mean[inv]).max(1); print('coincident',int((c[inv]>1).sum()),'seam_weight_mismatch',int((d>.02).sum()),'max_diff',round(float(d.max()),3))
# connected pieces after welding
E=np.empty(len(m.edges)*2,int); m.edges.foreach_get('vertices',E); E=E.reshape(-1,2); e=inv[E]
par=np.arange(len(u))
while True:
    a,b=par[e[:,0]],par[e[:,1]]; q=np.minimum(a,b); p2=par.copy(); np.minimum.at(p2,a,q); np.minimum.at(p2,b,q); p2=p2[p2]
    if (p2==par).all(): break
    par=p2
cc=Counter(par.tolist()); print('pieces',len(cc),'largest',[x for _,x in cc.most_common(6)])
side=np.sign(W0-np.median(W0,0)); L=[i for i,x in enumerate(g) if '.L' in x and ('front' in x or 'rear' in x)]; R=[i for i,x in enumerate(g) if '.R' in x and ('front' in x or 'rear' in x)]
wl,wr=W[:,L].sum(1),W[:,R].sum(1); hl=arm.matrix_world@arm.data.bones['frontToe.L'].head_local; hr=arm.matrix_world@arm.data.bones['frontToe.R'].head_local; ax=int(np.argmax([abs(hl[i]-hr[i]) for i in range(3)])); mid=(hl[ax]+hr[ax])/2; sg=np.sign(hl[ax]-mid); xs=(W0[:,ax]-mid)*sg
print('lateral_axis',ax,'right_verts_on_left_leg',int(((xs<-.02)&(wl>.05)).sum()),'left_verts_on_right_leg',int(((xs>.02)&(wr>.05)).sum()))
fr=[i for i,x in enumerate(g) if x.startswith('front')]; re=[i for i,x in enumerate(g) if x.startswith('rear')]; print('both_fore_and_hind',int(((W[:,fr].sum(1)>.05)&(W[:,re].sum(1)>.05)).sum()))
hd=[i for i,x in enumerate(g) if x.startswith(('head','ear'))]; top=W0[:,2]>np.quantile(W0[:,2],.93); print('head_antler_verts',int(top.sum()),'not_head_or_ear',int((W[top][:,hd].sum(1)<.9).sum()), 'antler_verts_on_ear', int((W[top][:,[i for i,x in enumerate(g) if x.startswith('ear')]].sum(1)>.1).sum()))
print('size',W0.min(0).round(3),W0.max(0).round(3))
el0=np.linalg.norm(W0[E[:,0]]-W0[E[:,1]],axis=1); ok=el0>1e-4
for a in D.actions:
    arm.animation_data.action=a
    if a.slots: arm.animation_data.action_slot=a.slots[0]
    f0,f1=a.frame_range; mx=np.zeros(len(E)); crack=0; lo=9
    for f in np.linspace(f0,f1,10):
        s.frame_set(int(f)); ev=me.evaluated_get(bpy.context.evaluated_depsgraph_get()); t=ev.to_mesh(); Q=np.empty(n*3); t.vertices.foreach_get('co',Q); Q=Q.reshape(-1,3)@np.array(ev.matrix_world)[:3,:3].T+np.array(ev.matrix_world)[:3,3]; ev.to_mesh_clear()
        r=np.linalg.norm(Q[E[:,0]]-Q[E[:,1]],axis=1)/np.maximum(el0,1e-6); mx=np.maximum(mx,np.where(ok,r,0)); mn=np.zeros((len(u),3)); np.add.at(mn,inv,Q); mn/=c[:,None]; crack=max(crack,float(np.linalg.norm(Q-mn[inv],axis=1).max())); lo=min(lo,Q[:,2].min())
    bad=np.unique(E[mx>2]); dom=Counter(g[i] for i in W[bad].argmax(1)) if len(bad) else {}
    print('ACT',a.name,int(f1-f0),'frames, edges stretched 2x',int((mx>2).sum()),'3x',int((mx>3).sum()),'widest_crack',round(crack*1000,2),'mm, lowest',round(float(lo),3),dict(Counter(dom).most_common(5)))
