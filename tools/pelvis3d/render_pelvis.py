"""3D-таз в трёх наклонах (Blender, Cycles CPU). Модели: BodyParts3D (CC BY-SA 2.1 JP).

Запуск: blender -b -P render_pelvis.py -- <папка с STL> <landmarks.json> <выходная папка> [углы через запятую] [samples]
Таз (две тазовые кости и крестец) поворачивается в сагиттальной плоскости вокруг оси через центры
головок бедренных костей; бёдра неподвижны. Угол = наклон линии от задней к передней верхней
подвздошной ости к горизонтали, плюс = передний наклон (передняя ость ниже задней).
Вид слева, передняя сторона таза смотрит влево кадра (как на схемах карусели c8).
На выходе tilt_<угол>.png (прозрачный фон) и tilt_<угол>.json с 2D-координатами ориентиров.
"""
import bpy, sys, json, math, struct
import numpy as np
from mathutils import Vector, Matrix
from bpy_extras.object_utils import world_to_camera_view

argv = sys.argv[sys.argv.index('--') + 1:]
MD, LM, OUT = argv[0], argv[1], argv[2]
ANGLES = [float(a) for a in argv[3].split(',')] if len(argv) > 3 else [20, 7, -6]
SAMPLES = int(argv[4]) if len(argv) > 4 else 96
S = 0.01  # мм -> единицы Blender

lm = json.load(open(LM))
head = (np.array(lm['L']['head']) + np.array(lm['R']['head'])) / 2  # ось вращения через обе головки


def cur_tilt(side):
    a, p = np.array(lm[side]['asis']), np.array(lm[side]['psis'])
    return math.degrees(math.atan2(p[2] - a[2], p[1] - a[1]))  # передняя сторона = -Y


BASE = cur_tilt('L')  # ближняя к камере кость, по ней и подписи


def load_stl(p):
    b = open(p, 'rb').read(); n = struct.unpack('<I', b[80:84])[0]
    a = np.frombuffer(b[84:84 + n * 50], dtype=np.dtype([('n', '<3f4'), ('v', '<9f4'), ('a', '<u2')]))
    v = a['v'].reshape(-1, 3).astype(np.float64)
    uv, inv = np.unique(np.round(v, 4), axis=0, return_inverse=True)
    return uv, inv.reshape(-1, 3)


def mesh_obj(name, path, mat, z_min=None):
    v, f = load_stl(path)
    if z_min is not None:  # бедро обрезаем снизу, в кадре только проксимальная часть
        keep = (v[f][:, :, 2] > z_min).all(1); f = f[keep]
    v = (v - head) * S
    me = bpy.data.meshes.new(name); me.from_pydata(v.tolist(), [], f.tolist()); me.update()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob)
    ob.data.materials.append(mat)
    return ob


def material(name, rgb, rough=0.55, sss=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*rgb, 1)
    b.inputs['Roughness'].default_value = rough
    if 'Subsurface Weight' in b.inputs:
        b.inputs['Subsurface Weight'].default_value = sss
    return m


# --- сцена
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = False  # сборка Ubuntu без OpenImageDenoise: берём больше сэмплов
sc.render.film_transparent = True
sc.render.resolution_x = sc.render.resolution_y = 1080
sc.view_settings.view_transform = 'Standard'
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
w.node_tree.nodes['Background'].inputs['Color'].default_value = (0.03, 0.05, 0.08, 1)
w.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.35

bone = material('bone', (0.86, 0.80, 0.70), 0.5, 0.05)
femur_m = material('femur', (0.42, 0.48, 0.56), 0.6)

pivot = bpy.data.objects.new('pivot', None); bpy.context.collection.objects.link(pivot)
pelvis = [mesh_obj(n, f'{MD}/{n}.stl', bone) for n in ('FMA16586', 'FMA16587', 'FMA16202')]
for ob in pelvis:
    ob.parent = pivot
fem = [mesh_obj(n, f'{MD}/{n}.stl', femur_m, z_min=520) for n in ('FMA24474', 'FMA24475')]

# ориентиры левой (ближней к камере) тазовой кости, в системе pivot
marks = {k: Vector(((np.array(lm['L'][k]) - head) * S).tolist()) for k in ('asis', 'psis')}
marks_r = {k: Vector(((np.array(lm['R'][k]) - head) * S).tolist()) for k in ('asis', 'psis')}

# камера: слева (+X), развёрнута на 25 градусов к передней стороне, чуть сверху
import os
target = Vector((0, float(os.environ.get('TY', '0.12')), float(os.environ.get('TZ_', '0.2'))))
az, el, dist = math.radians(float(os.environ.get('AZ', '12'))), math.radians(float(os.environ.get('EL', '6'))), float(os.environ.get('DIST', '8.5'))
cam_pos = target + Vector((math.cos(az) * math.cos(el), -math.sin(az) * math.cos(el), math.sin(el))) * dist
cd = bpy.data.cameras.new('cam'); cd.lens = 85
if os.environ.get('ORTHO'):  # строго боковая проекция без перспективы: угол на картинке = угол на модели
    cd.type = 'ORTHO'; cd.ortho_scale = float(os.environ.get('OSCALE', '3.6'))
cam = bpy.data.objects.new('cam', cd)
bpy.context.collection.objects.link(cam); sc.camera = cam
cam.location = cam_pos
cam.rotation_euler = (target - cam_pos).to_track_quat('-Z', 'Y').to_euler()


def area(name, loc, energy, size, rgb=(1, 1, 1)):
    ld = bpy.data.lights.new(name, 'AREA'); ld.energy = energy; ld.size = size; ld.color = rgb
    lo = bpy.data.objects.new(name, ld); bpy.context.collection.objects.link(lo); lo.location = loc
    lo.rotation_euler = (target - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()


area('key', (6, -5, 6), 900, 4)
area('fill', (7, 4, 1), 250, 5, (0.85, 0.9, 1.0))
area('rim', (-5, 3, 5), 700, 3, (1.0, 0.85, 0.7))

for ang in ANGLES:
    d = math.radians(ang - BASE)  # плюс к углу = передняя ость опускается
    pivot.rotation_euler = (d, 0, 0)
    bpy.context.view_layer.update()
    mw = pivot.matrix_world
    pts = {}
    for side, mk in (('L', marks), ('R', marks_r)):
        for k, v in mk.items():
            co = world_to_camera_view(sc, cam, mw @ v)
            pts[f'{side}_{k}'] = [co.x, 1 - co.y, co.z]
    a, p = mw @ marks['asis'], mw @ marks['psis']
    extra = {'hip_axis': Vector((0, 0, 0)),
             'L_head': Vector(((np.array(lm['L']['head']) - head) * S).tolist()),  # центр левой головки бедра (неподвижна)
             'L_psis_h': p + Vector((0, -1.8, 0))}  # горизонталь от задней ости вперёд, для отсчёта угла
    for k, wv in extra.items():
        co = world_to_camera_view(sc, cam, wv)
        pts[k] = [co.x, 1 - co.y, co.z]
    # проверка: реальный угол линии задняя-передняя ость после поворота
    real = math.degrees(math.atan2(p.z - a.z, p.y - a.y))
    tag = f'{ang:+.0f}'.replace('+', 'p').replace('-', 'm')
    sc.render.filepath = f'{OUT}/tilt_{tag}.png'
    if not os.environ.get('NORENDER'):
        bpy.ops.render.render(write_still=True)
    json.dump({'angle': ang, 'real': round(real, 2), 'base': round(BASE, 2), 'pts': pts}, open(f'{OUT}/tilt_{tag}.json', 'w'), indent=1)
    print('rendered', ang, 'real', round(real, 2))
