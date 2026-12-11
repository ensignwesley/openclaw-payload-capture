"""Raw per-system-block comparison; indices are 1-based, no normalization."""
import difflib,hashlib,json
from pathlib import Path

def compare(left,right):
    a,b=[json.loads(Path(p).read_bytes()).get('system',[]) for p in (left,right)]
    if isinstance(a,str): a=[{'type':'text','text':a}]
    if isinstance(b,str): b=[{'type':'text','text':b}]
    out=[]
    for i in range(max(len(a),len(b))):
        x=a[i] if i<len(a) else None;y=b[i] if i<len(b) else None
        def info(v):
            raw=json.dumps(v,ensure_ascii=False,separators=(',',':')).encode()
            return {'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),
                    'cache_control':v.get('cache_control') if isinstance(v,dict) else None}
        xt=x.get('text','') if isinstance(x,dict) else '';yt=y.get('text','') if isinstance(y,dict) else ''
        xl,yl=xt.splitlines(keepends=True),yt.splitlines(keepends=True)
        first=next(({'line':k+1,'left':xl[k] if k<len(xl) else None,'right':yl[k] if k<len(yl) else None}
                    for k in range(max(len(xl),len(yl))) if (xl[k] if k<len(xl) else None)!=(yl[k] if k<len(yl) else None)),None)
        out.append({'block':i+1,'equal':x==y,'textEqual':xt==yt,'left':info(x),'right':info(y),'firstDifferingLine':first,
                    'diff':list(difflib.unified_diff(xl,yl,fromfile='left',tofile='right',lineterm=''))})
    return out


def cache_paths(value, path='$'):
    """All breakpoints, including later messages that cover preceding system text."""
    found=[]
    if isinstance(value,dict):
        if 'cache_control' in value:found.append({'path':path,'value':value['cache_control']})
        for key,item in value.items():found.extend(cache_paths(item,path+'.'+key))
    elif isinstance(value,list):
        for index,item in enumerate(value):found.extend(cache_paths(item,path+f'[{index}]'))
    return found
