# Renders each particle Look's small picture for the Look menu (blenda4d/icons/looks/<look>.png): the look on a
# particle setup staged for it, square. One look per run (Blender is restarted for each, so no look leaks into another).
#   for k in SPARKS EMBERS ...: BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup \
#       --python tools/tests/particles_look_icons.py -- <out folder> <LOOK>
import bpy, sys, os, math
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from blenda4d import menus, bars, managers, kinds, particles as P, particles_lookbook as LB
menus.register(); bars.register(); managers.register(); bpy.utils.register_class(kinds.BLENDA4D_OT_add_kind); P.register()
OUT, KEY = sys.argv[-2], sys.argv[-1]
sc = bpy.context.scene
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
sc.frame_start = 0
w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.004, 0.005, 0.008, 1) if KEY in ("SNOW", "RAIN", "DUST", "HAIL", "ASH", "POLLEN") else (0, 0, 0, 1)
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam")); sc.collection.objects.link(cam); sc.camera = cam
from mathutils import Vector
def look_at(ob, at):
    d = Vector(at) - ob.location; ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
def add(k):
    bpy.ops.blenda4d.add_kind(kind=k); return bpy.context.view_layer.objects.active
def em_set(em, **kw):
    for k, v in kw.items(): setattr(em, "b4d_pe_" + k, v)
em = add(P.EMITTER)
if KEY == "WELDING":
    em.location = (0, 0, 1.0); em.rotation_euler = (0, math.radians(100), 0)
    em_set(em, shape="POINT", rate=2500.0, speed=500.0, speed_var=300.0, spread=0.7, life=25.0, life_var=15.0, pradius=0.5, pradius_var=0.3)
    add("pt_gravity"); cam.location = (0.4, -3.0, 0.9); look_at(cam, (0.5, 0, 0.7)); FR = 30
elif KEY == "FIRE":
    em_set(em, shape="CIRCLE", radius=35.0, rate=250.0, speed=120.0, speed_var=60.0, spread=0.4, life=70.0, life_var=30.0, pradius=0.7, pradius_var=0.5)
    t = add("pt_turbulence"); t.b4d_pf_strength = 250.0; t.b4d_pf_scale = 50.0
    cam.location = (0, -3.4, 0.9); look_at(cam, (0, 0, 0.9)); FR = 90
elif KEY == "FIREWORKS":
    em.location = (0, 0, 2.0)
    em_set(em, mode="SHOT", count=500, start=1, shape="POINT", direction="RANDOM", speed=600.0, speed_var=150.0, life=60.0, life_var=20.0, pradius=0.8, pradius_var=0.3)
    g = add("pt_gravity"); g.b4d_pf_accel = 300.0
    f = add("pt_friction"); f.b4d_pf_friction = 30.0
    cam.location = (0, -9.0, 1.8); look_at(cam, (0, 0, 1.7)); FR = 24
elif KEY == "PLASMA":
    em.location = (0, 0, 1.0)
    em_set(em, shape="SPHERE", radius=10.0, direction="RANDOM", rate=1200.0, speed=300.0, speed_var=150.0, life=20.0, life_var=10.0, pradius=0.6, pradius_var=0.3)
    t = add("pt_turbulence"); t.b4d_pf_strength = 1500.0; t.b4d_pf_scale = 30.0
    cam.location = (0, -3.2, 1.0); look_at(cam, (0, 0, 1.0)); FR = 30
elif KEY == "MAGIC":
    em.location = (-1.2, 0, 0.6); em.rotation_euler = (0, math.radians(60), 0)
    em_set(em, shape="SPHERE", radius=8.0, rate=200.0, speed=50.0, speed_var=40.0, spread=0.8, life=80.0, life_var=30.0, pradius=0.6, pradius_var=0.4)
    g = add("pt_gravity"); g.b4d_pf_accel = 25.0
    t = add("pt_turbulence"); t.b4d_pf_strength = 40.0; t.b4d_pf_scale = 40.0
    cam.location = (-0.6, -3.0, 0.8); look_at(cam, (-0.6, 0, 0.8)); FR = 90
elif KEY == "BOKEH":
    em.location = (0, 3.0, 1.0)
    em_set(em, mode="SHOT", count=45, start=1, shape="CUBE", size=(500.0, 40.0, 280.0), speed=1.0, life=200.0, life_var=200.0, pradius=4.0, pradius_var=2.5)
    cam.location = (0, -3.0, 1.0); look_at(cam, (0, 3.0, 1.0)); FR = 5
elif KEY == "DUST":
    em.location = (0, 0, 1.0)
    em_set(em, mode="SHOT", count=900, start=1, shape="CUBE", size=(70.0, 70.0, 200.0), speed=1.0, life=0.0, pradius=0.25, pradius_var=0.15)
    t = add("pt_turbulence"); t.b4d_pf_strength = 5.0; t.b4d_pf_scale = 50.0
    cam.location = (0, -2.6, 1.0); look_at(cam, (0, 0, 1.0)); FR = 30
elif KEY == "SNOW":
    em.location = (0, 1.0, 3.2); em.rotation_euler = (math.radians(180), 0, 0)
    em_set(em, shape="RECTANGLE", size=(600.0, 600.0, 1.0), rate=600.0, speed=60.0, speed_var=20.0, life=0.0, pradius=0.9, pradius_var=0.5)
    t = add("pt_turbulence"); t.b4d_pf_strength = 60.0; t.b4d_pf_scale = 80.0
    cam.location = (0, -3.0, 1.2); look_at(cam, (0, 1.0, 1.2)); FR = 120
elif KEY == "RAIN":
    em.location = (0, 5.0, 5.0); em.rotation_euler = (math.radians(180), 0, 0)
    em_set(em, shape="RECTANGLE", size=(900.0, 600.0, 1.0), rate=5000.0, speed=900.0, speed_var=100.0, life=0.0, pradius=0.4, pradius_var=0.1)
    add("pt_gravity")
    cam.location = (0, -3.0, 1.2); look_at(cam, (0, 5.0, 1.6)); FR = 40
elif KEY == "SPARKS":
    em.location = (0, 0, 0.3); em.rotation_euler = (math.radians(90), 0, 0)
    em_set(em, shape="POINT", rate=600.0, speed=650.0, speed_var=350.0, spread=1.0, life=30.0, life_var=20.0, pradius=0.5, pradius_var=0.3)
    add("pt_gravity"); cam.location = (0, -3.2, 1.0); look_at(cam, (0, 0, 0.9)); FR = 30
elif KEY == "EMBERS":
    em_set(em, shape="CIRCLE", radius=35.0, rate=120.0, speed=130.0, speed_var=80.0, spread=0.5, life=80.0, life_var=40.0, pradius=0.5, pradius_var=0.3)
    em.rotation_euler = (math.radians(90), 0, 0)
    t = add("pt_turbulence"); t.b4d_pf_strength = 150.0; t.b4d_pf_scale = 60.0
    cam.location = (0, -3.0, 1.0); look_at(cam, (0, 0, 1.0)); FR = 90
elif KEY == "POLLEN":
    em.location = (0, 0, 1.0)
    em_set(em, mode="SHOT", count=350, start=1, shape="CUBE", size=(200.0, 100.0, 200.0), speed=1.0, life=0.0, pradius=0.45, pradius_var=0.3)
    t = add("pt_turbulence"); t.b4d_pf_strength = 8.0; t.b4d_pf_scale = 50.0
    cam.location = (0, -2.4, 1.0); look_at(cam, (0, 0, 1.0)); FR = 20
elif KEY in ("HAIL", "ASH", "LEAVES"):
    em.location = (0, 1.0, 3.2); em.rotation_euler = (math.radians(180), 0, 0)
    em_set(em, shape="RECTANGLE", size=(500.0, 500.0, 1.0), rate={"HAIL": 900.0, "ASH": 400.0, "LEAVES": 120.0}[KEY],
           speed={"HAIL": 900.0, "ASH": 50.0, "LEAVES": 70.0}[KEY], speed_var=20.0, life=0.0,
           pradius={"HAIL": 0.7, "ASH": 1.2, "LEAVES": 2.2}[KEY], pradius_var={"HAIL": 0.3, "ASH": 0.6, "LEAVES": 0.8}[KEY])
    if KEY == "HAIL":
        add("pt_gravity")
    else:
        t = add("pt_turbulence"); t.b4d_pf_strength = 60.0; t.b4d_pf_scale = 80.0
    cam.location = (0, -3.0, 1.2); look_at(cam, (0, 1.0, 1.2)); FR = {"HAIL": 30, "ASH": 120, "LEAVES": 120}[KEY]
elif KEY == "GLITTER":
    em.location = (0, 0, 1.0)
    em_set(em, mode="SHOT", count=500, start=1, shape="SPHERE", radius=35.0, direction="RANDOM", speed=20.0, speed_var=15.0, life=200.0, life_var=150.0, pradius=0.5, pradius_var=0.3)
    cam.location = (0, -1.8, 1.0); look_at(cam, (0, 0, 1.0)); FR = 20
elif KEY == "CONFETTI":
    em.rotation_euler = (math.radians(90), 0, 0)
    em_set(em, mode="SHOT", count=300, start=1, shape="POINT", speed=700.0, speed_var=300.0, spread=0.8, life=200.0, life_var=150.0, pradius=2.0, pradius_var=0.8)
    g = add("pt_gravity"); g.b4d_pf_accel = 300.0
    f = add("pt_friction"); f.b4d_pf_friction = 70.0
    t = add("pt_turbulence"); t.b4d_pf_strength = 200.0; t.b4d_pf_scale = 60.0
    cam.location = (0, -4.0, 1.6); look_at(cam, (0, 0, 1.6)); FR = 30
elif KEY == "GALAXY":
    em_set(em, mode="SHOT", count=2500, start=1, shape="SPHERE", radius=150.0, speed=0.0, life=200.0, life_var=200.0, pradius=1.5, pradius_var=1.2)
    cam.location = (0, -4.0, 0.0); look_at(cam, (0, 0, 0)); FR = 5
elif KEY == "TOON":
    em.location = (0, 0, 1.0)
    em_set(em, mode="SHOT", count=110, start=1, shape="CUBE", size=(260.0, 260.0, 10.0), speed=0.0, life=200.0, life_var=200.0, pradius=4.0, pradius_var=2.0)
    cam.location = (0, -3.0, 1.0); look_at(cam, (0, 0, 1.0)); FR = 5
elif KEY == "HOLO":
    em.location = (0, 0, 1.0)
    em_set(em, mode="SHOT", count=700, start=1, shape="CUBE", size=(150.0, 150.0, 180.0), speed=3.0, life=200.0, life_var=150.0, pradius=0.6, pradius_var=0.3)
    cam.location = (0, -2.4, 1.0); look_at(cam, (0, 0, 1.0)); FR = 10
elif KEY == "STARS":
    em.location = (0, 0, 0)
    em_set(em, mode="SHOT", count=6000, start=1, shape="SPHERE", radius=900.0, speed=0.0, life=200.0, life_var=200.0, pradius=0.5, pradius_var=0.45)
    cam.location = (0, 0, 0); cam.rotation_euler = (math.radians(90), 0, 0); FR = 5
grp = next(o for o in bpy.data.objects if P.kind(o) == P.GROUP)
grp.b4d_pg_look = KEY
grp.b4d_pg_cine = True; grp.b4d_pg_cine_focus = "OFF"
sc.render.resolution_x = sc.render.resolution_y = 128
sc.render.resolution_percentage = 100
sc.render.engine = "BLENDER_EEVEE"
for f in range(0, FR + 1): sc.frame_set(f)
print("COUNT", KEY, P.count(grp), grp.b4d_pg_render, grp.active_material.name if grp.active_material else None)
sc.render.filepath = os.path.join(OUT, KEY.lower() + ".png")
bpy.ops.render.render(write_still=True)
