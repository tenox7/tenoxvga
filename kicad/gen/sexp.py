import re
class Sym(str): pass
def parse(text):
    tok=re.compile(r'\s*(\(|\)|"(?:\\.|[^"\\])*"|[^\s()"]+)')
    pos=0; stack=[[]]
    while True:
        m=tok.match(text,pos)
        if not m: break
        t=m.group(1); pos=m.end()
        if t=='(': stack.append([])
        elif t==')':
            x=stack.pop(); stack[-1].append(x)
        elif t.startswith('"'): stack[-1].append(bytes(t[1:-1],'utf-8').decode('unicode_escape') if '\\' in t else t[1:-1])
        else: stack[-1].append(Sym(t))
    return stack[0]
def q(s): return '"'+str(s).replace('\\','\\\\').replace('"','\\"').replace('\n','\\n')+'"'
def dump(x,ind=0):
    if isinstance(x,list):
        if not x: return '()'
        simple=all(not isinstance(e,list) for e in x)
        if simple: return '('+' '.join(dump(e) for e in x)+')'
        out='('+dump(x[0])
        for e in x[1:]:
            out+='\n'+'\t'*(ind+1)+dump(e,ind+1)
        return out+'\n'+'\t'*ind+')'
    if isinstance(x,Sym): return str(x)
    if isinstance(x,(int,float)): return fmt(x)
    return q(x)
def fmt(v):
    if isinstance(v,int): return str(v)
    s=f"{v:.4f}".rstrip('0').rstrip('.')
    return '0' if s in('-0','') else s
def find(x,key): return [e for e in x if isinstance(e,list) and e and e[0]==key]
def find1(x,key):
    r=find(x,key); return r[0] if r else None
