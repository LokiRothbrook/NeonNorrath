"""Parse every Ui2DAnimation in a skin folder -> {name: {file, frames:[{tex,x,y,w,h}]}}."""
import glob
import json
import os
import re
import sys

_ANIM = re.compile(r'<Ui2DAnimation item\s*=\s*"([^"]+)"\s*>(.*?)</Ui2DAnimation>', re.S)
_FRAME = re.compile(r'<Frames>(.*?)</Frames>', re.S)
_TEX = re.compile(r'<Texture>\s*(.*?)\s*</Texture>', re.S)
_LOC = re.compile(r'<Location>\s*<X>(-?\d+)</X>\s*<Y>(-?\d+)</Y>', re.S)
_SIZE = re.compile(r'<Size>\s*<CX>(\d+)</CX>\s*<CY>(\d+)</CY>', re.S)


def parse(folder):
    anims = {}
    for f in sorted(glob.glob(os.path.join(folder, '*.xml'))):
        t = open(f, encoding='latin-1').read()
        t = re.sub(r'<!--.*?-->', '', t, flags=re.S)
        for m in _ANIM.finditer(t):
            name, body = m.groups()
            frames = []
            for fr in _FRAME.finditer(body):
                b = fr.group(1)
                tex, loc, sz = _TEX.search(b), _LOC.search(b), _SIZE.search(b)
                frames.append(dict(
                    tex=tex.group(1) if tex else None,
                    x=int(loc[1]) if loc else 0, y=int(loc[2]) if loc else 0,
                    w=int(sz[1]) if sz else 0, h=int(sz[2]) if sz else 0))
            anims[name] = dict(file=os.path.basename(f), frames=frames)
    return anims


if __name__ == '__main__':
    a = parse(sys.argv[1])
    json.dump(a, open(sys.argv[2], 'w'), indent=0)
    print(len(a))
