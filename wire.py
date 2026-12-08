import json
class Reader:
    def __init__(self,accept):self.accept=accept;self.data=bytearray()
    def feed(self,data):self.data.extend(data)
    def finish(self):
        rows=json.loads(self.data,object_pairs_hook=lambda p:p)
        if not isinstance(rows,list):raise ValueError('array')
        for r in rows:
            if not isinstance(r,list):raise ValueError('object')
            self.accept(r)
