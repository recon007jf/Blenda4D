import sys, os, importlib, bpy
sys.path.insert(0, "/Users/josephlf/Documents/AI_Experiemnts/Blenda4D_release")
var = importlib.import_module("blenda4d.variations"); var.register()
sc = bpy.context.scene
uid = next(v.uid for v in sc.b4d_variations if v.name == "A")
print("REPLICA has b4d_enabled prop:", hasattr(bpy.types.Object, "b4d_enabled"), "has b4d_rsets:", hasattr(sc, "b4d_rsets"))
print("REPLICA write b4d_enabled ->", var.write(bpy.data.objects["Box"], "b4d_enabled", False))
var.activate(sc, uid)
for n in ("Box", "NewPrim"):
    o = bpy.data.objects[n]
    print("REPLICA after activate(A)", n, "_b4d_enabled =", o.get("_b4d_enabled"), "hide_render =", o.hide_render)
print("REPLICA resolution_x", sc.render.resolution_x, "camera", sc.camera.name)
