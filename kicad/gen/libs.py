import os,copy,sys
sys.path.insert(0,os.path.dirname(__file__))
from sexp import *
LIBDIR=os.path.expanduser('~/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols')
_cache={}
def lib(name):
    if name not in _cache:
        _cache[name]=parse(open(f'{LIBDIR}/{name}.kicad_sym').read())[0]
    return _cache[name]
def raw(libname,sym):
    for s in find(lib(libname),'symbol'):
        if s[1]==sym: return s
    raise KeyError(f'{libname}:{sym}')
def flat(libname,sym):
    s=copy.deepcopy(raw(libname,sym))
    ext=find1(s,'extends')
    if ext:
        parent=copy.deepcopy(flat(libname,ext[1]))
        pname=ext[1]
        props={p[1]:p for p in find(s,'property')}
        out=[parent[0],sym]
        for e in parent[2:]:
            if isinstance(e,list) and e[0]=='property' and e[1] in props: out.append(props.pop(e[1]))
            elif isinstance(e,list) and e[0]=='symbol':
                e[1]=e[1].replace(pname,sym,1); out.append(e)
            else: out.append(e)
        for p in props.values(): out.insert(-1 if False else len(out),p)
        s=out
    return s
def pins(s):
    res=[]
    def walk(x,unit):
        for e in x:
            if isinstance(e,list) and e and e[0]=='symbol':
                u=int(e[1].rsplit('_',2)[-2]); walk(e,u)
            elif isinstance(e,list) and e and e[0]=='pin':
                at=find1(e,'at'); ln=find1(e,'length')
                nm=find1(e,'name')[1]; num=find1(e,'number')[1]
                hidden=any(isinstance(z,list) and z[0]=='hide' for z in e) or 'hide' in e
                res.append(dict(unit=unit,type=str(e[1]),name=nm,num=num,x=float(at[1]),y=float(at[2]),a=float(at[3]),len=float(ln[1]),hidden=hidden))
    walk(s,0); return res
def prop(s,name):
    for p in find(s,'property'):
        if p[1]==name: return p[2]
