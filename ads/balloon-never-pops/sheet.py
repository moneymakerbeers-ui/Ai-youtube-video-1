import sys
from PIL import Image
ts=sys.argv[2:]; out=sys.argv[1]
ims=[Image.open(f'out/still_{float(t):.2f}.png').resize((360,640)) for t in ts]
cols=min(4,len(ims)); rows=(len(ims)+cols-1)//cols
s=Image.new('RGB',(370*cols-10,650*rows-10),(128,128,128))
for i,im in enumerate(ims): s.paste(im,((i%cols)*370,(i//cols)*650))
s.save(out)
