from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
import os
D='/root/.fonts/'
jobs=[(f'Golos-{w}.ttf',f'MkGolos{w}',None) for w in (400,500,600,700,800,900)]
jobs+=[('Evolventa-Regular.ttf','MkEvo400',None),('Evolventa-Bold.ttf','MkEvo700',None)]
jobs+=[('JetBrainsMono-Variable.ttf',f'MkMono{w}',w) for w in (400,500,700)]
for src,fam,w in jobs:
    f=TTFont(D+src)
    if w and 'fvar' in f:
        f=instancer.instantiateVariableFont(f,{'wght':w})
    n=f['name']
    for rec in list(n.names):
        if rec.nameID in (1,4,6,16,17,21,22):
            n.removeNames(nameID=rec.nameID)
    n.setName(fam,1,3,1,0x409); n.setName('Regular',2,3,1,0x409); n.setName(fam,4,3,1,0x409); n.setName(fam,6,3,1,0x409)
    n.setName(fam,1,1,0,0); n.setName('Regular',2,1,0,0); n.setName(fam,4,1,0,0)
    f['OS/2'].usWeightClass=400
    f['OS/2'].fsSelection = (f['OS/2'].fsSelection & ~0b1100001) | 0b1000000
    f['head'].macStyle=0
    f.save(D+'mk/'+fam+'.ttf')
print('done')
