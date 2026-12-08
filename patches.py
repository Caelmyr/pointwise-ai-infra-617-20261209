"""Ordinary sequential editor; caller decides when to publish."""
from pointer import locate
class Session:
    def __init__(self,routes): self.routes=routes; self.failed=None; self.count=0
    def apply(self,pairs):
        idx=self.count;self.count+=1
        if self.failed is not None:return
        try:
            d=dict(pairs);op=d.get('op'); path=d.get('path')
            required={'op','path'}|({'from'} if op=='move' else {'value'} if op in ('add','replace','test') else set())
            if len(d)!=len(pairs) or set(d)-{'trace'}!=required or op not in ('add','remove','replace','test','move'): raise ValueError('operation')
            if 'trace' in d and not isinstance(d['trace'],str):raise ValueError('trace')
            if 'value' in d and (type(d['value']) is not int or not -2147483648<=d['value']<=2147483647):raise ValueError('value')
            if op=='move':
                sk,si=locate(self.routes,d['from']);dk,di=locate(self.routes,path,True)
                if dk==sk and di>si:di-=1
                v=self.routes[sk].pop(si);self.routes[dk].insert(di,v)
            else:
                k,i=locate(self.routes,path,op=='add');a=self.routes[k]
                if op=='add':a.insert(i,d['value'])
                elif op=='remove':a.pop(i)
                elif op=='replace':a[i]=d['value']
                elif a[i]!=d['value']:raise ValueError('test')
            if sum(map(len,self.routes.values()))>262144: raise ValueError('capacity')
        except (ValueError,KeyError,TypeError):self.failed=idx
    def finish(self,valid):return self.routes
