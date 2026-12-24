"""Contact sheet frames from any side. blender -b file.blend -P contact_sheet.py -- outdir CLIP [CLIP ...]
env CAM="(x,y,z)" camera offset from the body (default three-quarter side), N=frames per clip. Writes outdir/CLIP-k.png; tile them with PIL and LOOK at the result."""
import bpy, sys, os, math, numpy as np
from mathutils import Vector
A = sys.argv[sys.argv.index('--') + 1:]; out, clips = A[0], A[1:]; N = int(os.environ.get('N', 8)); CAM = Vector(eval(os.environ.get('CAM', '(3.3,-1.6,.5)'))); s = bpy.context.scene; D = bpy.data
arm = next(o for o in D.objects if o.type == 'ARMATURE'); me = max((o for o in D.objects if o.type == 'MESH' and o.vertex_groups), key=lambda o: len(o.data.vertices)); arm.animation_data_create()
s.render.engine = 'BLENDER_EEVEE'; s.eevee.taa_render_samples = 8; s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = 480, 440, 100; s.view_settings.view_transform = 'Standard'
w = D.worlds.new('w'); s.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs[0].default_value = (.30, .13, .09, 1)
l = D.objects.new('s', D.lights.new('s', 'SUN')); l.data.energy = 3; l.rotation_euler = (math.radians(50), 0, math.radians(60)); s.collection.objects.link(l); bpy.ops.mesh.primitive_plane_add(size=30); G = bpy.context.object
c = D.objects.new('c', D.cameras.new('c')); s.collection.objects.link(c); s.camera = c; c.data.lens = 55
def verts():
    ev = me.evaluated_get(bpy.context.evaluated_depsgraph_get()); t = ev.to_mesh(); q = np.empty(len(t.vertices) * 3); t.vertices.foreach_get('co', q); M = np.array(ev.matrix_world); ev.to_mesh_clear(); return q.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
for n in clips:
    a = D.actions[n]; arm.animation_data.action = a; arm.animation_data.action_slot = a.slots[0]; f0, f1 = a.frame_range; F = [int(f0 + (f1 - f0) * k / (N - 1)) for k in range(N)]; Z = []
    for f in F: s.frame_set(f); Z.append(verts()[:, 2].min())
    G.location.z = min(Z); G.hide_render = 'swim' in n.lower()
    for k, f in enumerate(F):
        s.frame_set(f); q = verts(); t = Vector(((q.min(0) + q.max(0)) / 2).tolist()); c.location = t + CAM; c.rotation_euler = (t - c.location).to_track_quat('-Z', 'Y').to_euler(); s.render.filepath = f'{out}/{n}-{k}.png'; bpy.ops.render.render(write_still=True)
print('SHEET', len(clips), 'clips')
