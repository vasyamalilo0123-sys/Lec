import sys
sys.path.insert(0, "/home/user/Lec/promo/doctrina/blender")
import bpy
import human, rigtools as rt
bpy.ops.wm.read_factory_settings(use_empty=True)
h = human.build_human(subsurf=0)
rig = h["rig"]; body = h["body"]
O, d, r, n = rt.hand_frame(rig, "R")
B = rig.data.bones
def c(v):
    v = v - O
    return "r%+5.1f d%+5.1f n%+5.1f" % (v.dot(r)*100, v.dot(d)*100, v.dot(n)*100)
print("wrist head", c(B["wrist.R"].head_local), "tail", c(B["wrist.R"].tail_local))
for f in (1,2,3,4,5):
    for k in (1,2,3):
        b = B["finger%d-%d.R" % (f,k)]
        print("f%d-%d head %s  len %.1f" % (f,k,c(b.head_local), b.length*100))
    print("f%d tip  %s" % (f, c(b.tail_local)))
for nm in ("metacarpal1.R","metacarpal2.R","lowerarm02.R"):
    b = B[nm]; print(nm, c(b.head_local), c(b.tail_local))
# товщина кисті: розкид вершин кисті вздовж n поблизу центру долоні
vg = body.vertex_groups
import collections
ext = collections.defaultdict(lambda: [9,-9])
for v in body.data.vertices:
    p = v.co - O
    rr, dd, nn = p.dot(r), p.dot(d), p.dot(n)
    if abs(rr) < 0.05 and -0.06 < dd < 0.12 and abs(nn) < 0.05:
        key = round(dd/0.02)*2
        e = ext[key]; e[0] = min(e[0], nn); e[1] = max(e[1], nn)
for k in sorted(ext): print("d=%+d cm: n from %.1f to %.1f cm" % (k, ext[k][0]*100, ext[k][1]*100))
