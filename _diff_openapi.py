import json,sys
sys.path.insert(0,'.')
from app.main import app
c=json.load(open('docs/openapi.json',encoding='utf-8'))
a=json.loads(json.dumps(app.openapi()))
def walk(x,y,p=''):
    if type(x)!=type(y): print('TYPE',p,type(x),type(y)); return
    if isinstance(x,dict):
        for k in set(x)|set(y):
            if k not in x: print('ONLY_APP',p+'/'+k)
            elif k not in y: print('ONLY_FILE',p+'/'+k)
            else: walk(x[k],y[k],p+'/'+k)
    elif isinstance(x,list):
        if len(x)!=len(y): print('LEN',p,len(x),len(y))
        for i,(u,v) in enumerate(zip(x,y)): walk(u,v,p+'/'+str(i))
    elif x!=y: print('DIFF',p,repr(x)[:80],'!=',repr(y)[:80])
walk(a,c,'')