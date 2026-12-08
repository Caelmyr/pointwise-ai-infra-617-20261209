"""Route-array pointer resolution."""
def locate(routes,path,insertion=False):
    if not isinstance(path,str) or not path.startswith('/'): raise ValueError('pointer')
    parts=path[1:].split('/')
    if len(parts)!=2: raise ValueError('pointer')
    key=parts[0].replace('~0','~').replace('~1','/')
    if key not in routes: raise ValueError('route')
    s=parts[1]; arr=routes[key]
    if s=='-' and insertion: return key,len(arr)
    if not s.isascii() or not s.isdecimal() or (len(s)>1 and s[0]=='0'): raise ValueError('index')
    n=int(s)
    if not 0<=n<len(arr)+(1 if insertion else 0): raise ValueError('index')
    return key,n
