from scipy.optimize import linprog

# Synthetic per-unit lane cost in USD, symmetric.
SITES = ['Boston','Miami','Denver','Dallas','Seattle']
COST = [[0,7,8,9,12],[7,0,10,5,14],[8,10,0,4,6],
        [9,5,4,0,9],[12,14,6,9,0]]

def plan(rows, supplier, days, surge=0, greedy=False):
    items, moves = [], []
    for row in rows:
        r = dict(row)
        horizon = days if r['supplier'] == supplier else 2
        need = (r['daily'] * horizon * (100+surge)+99)//100
        balance = r['stock'] - need
        r.update(need=need, spare=max(0,balance), gap=max(0,-balance),
                 remaining=max(0,-balance))
        items.append(r)
    for sku in sorted({r['sku'] for r in items}):
        group = [r for r in items if r['sku']==sku]
        edges = [(a,b,COST[SITES.index(a['site'])][SITES.index(b['site'])])
                 for b in group if b['gap'] for a in group if a['spare']]
        if not edges:
            continue
        if greedy:
            left = {r['site']:r['spare'] for r in group}
            amounts = []
            for a,b,_ in edges:
                q = min(left[a['site']],b['remaining'])
                left[a['site']] -= q
                b['remaining'] -= q
                amounts.append(q)
        else:
            # Maximize recovered sales less freight subject to local reserves.
            result = linprog([cost-b['price'] for a,b,cost in edges],
                A_ub=[[int(r is a or r is b) for a,b,_ in edges] for r in group],
                b_ub=[r['spare']+r['gap'] for r in group],
                integrality=1, method='highs')
            if not result.success:
                raise RuntimeError(result.message)
            amounts = [round(float(x)) for x in result.x]
        for (a,b,cost),q in zip(edges,amounts):
            if q:
                if not greedy:
                    b['remaining'] -= q
                moves.append(dict(sku=sku,src=a['site'],dst=b['site'],qty=q,cost=q*cost))
    before = sum(r['gap']*r['price'] for r in items)
    after = sum(r['remaining']*r['price'] for r in items)
    freight = sum(m['cost'] for m in moves)
    return dict(items=items,moves=moves,before=before,after=after,
                freight=freight,net=before-after-freight)
