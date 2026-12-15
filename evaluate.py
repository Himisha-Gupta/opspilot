import csv,random,statistics
from engine import plan

def evaluate():
    with open('inventory.csv') as f:
        rows=[{k:int(v) if k in ('stock','daily','price') else v for k,v in r.items()} for r in csv.DictReader(f)]
    rng=random.Random(2027)
    results=[]
    for i in range(100):
        args=(rng.choice(['Atlas','Orion']),rng.randint(3,20),rng.randint(0,50))
        sample=[dict(r,stock=rng.randint(r['stock']//2,r['stock']*2)) for r in rows]
        base,opt=[plan(sample,*args,greedy=g) for g in (True,False)]
        assert opt['net']>=base['net']
        results.append([i,*args,opt['before'],base['after'],opt['after'],base['freight'],opt['freight'],opt['net']-base['net']])
    with open('results.csv','w') as f:
        w=csv.writer(f)
        w.writerow('id supplier days surge exposure greedy_residual optimized_residual greedy_cost optimized_cost net_gain'.split())
        w.writerows(results)
    print('Mean gain USD',statistics.mean(r[-1] for r in results),'wins',sum(r[-1]>0 for r in results))
if __name__=='__main__': evaluate()
