import sys
from PIL import Image
names = sys.argv[2:]
ims = [Image.open('/home/user/Lec/promo/doctrina/out/%s.png' % n) for n in names]
w, h = ims[0].size
cols = 2 if len(ims) > 1 else 1
rows = (len(ims) + cols - 1) // cols
W = Image.new('RGB', (cols * w, rows * h))
for i, im in enumerate(ims):
    W.paste(im, ((i % cols) * w, (i // cols) * h))
W.save('/home/user/Lec/promo/doctrina/out/%s.png' % sys.argv[1])
