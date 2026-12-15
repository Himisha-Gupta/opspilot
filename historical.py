"""Build an aggregate-only historical report locally from Olist CSV files."""
import csv, json, sys
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

def read(folder,name):
    with (folder/f'olist_{name}_dataset.csv').open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f)

def cents(s):
    return int(Decimal(s)*100)

def load(folder):
    orders={r['order_id']:(r['order_purchase_timestamp'][:7],r['order_delivered_customer_date'][:10],
        r['order_estimated_delivery_date'][:10]) for r in read(folder,'orders') if r['order_status']=='delivered'}
    sellers={r['seller_id']:(r['seller_city'],r['seller_state'],r['seller_zip_code_prefix'].zfill(5))
             for r in read(folder,'sellers')}
    wanted={s[2] for s in sellers.values()}
    geo=defaultdict(lambda:[0.,0.,0])
    for r in read(folder,'geolocation'):
        key=r['geolocation_zip_code_prefix'].zfill(5)
        if key not in wanted: continue
        x,y=float(r['geolocation_lat']),float(r['geolocation_lng'])
        if -34<=x<=6 and -74<=y<=-34:
            sums=geo[key]
            sums[0]+=x
            sums[1]+=y
            sums[2]+=1
    locations={}
    for sid,(city,state,key) in sellers.items():
        x,y,n=geo[key]
        locations[sid]=[city,state, f'{x/n:.3f}, {y/n:.3f}' if n else 'Unavailable']
    categories={r['product_id']:r['product_category_name'] or 'unknown' for r in read(folder,'products')}
    data=defaultdict(list)
    for r in read(folder,'order_items'):
        oid=r['order_id']
        if oid not in orders: continue
        m,actual,estimate=orders[oid]
        late=(actual>estimate) if actual and estimate else None
        data[m].append((r['seller_id'],r['product_id'],cents(r['price']),cents(r['freight_value']),oid,late))
    return data,locations,categories

def replay(data,locations,categories,month):
    # Select sellers and products using prior months only. Target rows score the estimates.
    y,m=map(int,month.split('-'))
    prior=[f'{y}-{i:02d}' for i in range(m-3,m)]
    if not all(data.get(k) for k in prior+[month]):
        raise ValueError('Missing monthly data for '+month)
    train=[row for k in prior for row in data[k]]
    counts=Counter((s,p) for s,p,*_ in train)
    recent=Counter((s,p) for s,p,*_ in data[prior[-1]])
    vendors=defaultdict(set)
    for s,p in counts: vendors[p].add(s)
    top=[s for s,n in Counter(r[0] for r in train).most_common(25)]
    history=defaultdict(list)
    actual=defaultdict(list)
    for s,p in counts:
        if s in top: history[s].append(p)
    for row in data[month]: actual[row[0]].append(row)
    results=[]
    for s in top:
        rows=actual[s]
        units=Counter(r[1] for r in rows)
        products=sorted(set(history[s])|set(units))
        e1=e3=0
        details=[]
        for p in products:
            n=units[p]
            last=recent[s,p]
            mean=counts[s,p]/3
            e1+=abs(last-n)
            e3+=abs(mean-n)
            details.append([p,categories.get(p,'unknown'),last,round(mean,2),n,len(vendors[p]-{s})])
        orders={r[4]:r[5] for r in rows if r[5] is not None}
        cover=[r for r in rows if vendors[r[1]]-{s}]
        results.append(dict(seller=s,location=locations.get(s,['Unknown','—','—']),items=len(rows),
            value=sum(r[2] for r in rows)/100,freight=sum(r[3] for r in rows)/100,
            matched=len(cover),matched_value=sum(r[2] for r in cover)/100,
            orders=len(orders),late=sum(orders.values()),last_error=e1,mean_error=e3,
            products=sorted(details,key=lambda r:(-r[4],-r[3]))))
    return results

if __name__=='__main__':
    folder=Path(sys.argv[1])
    if not (folder/'olist_orders_dataset.csv').exists():
        print('Historical report skipped. No Olist folder.')
        sys.exit()
    print('Reading Olist and computing monthly seller results...')
    data,loc,cats=load(folder)
    report={month:replay(data,loc,cats,month) for month in [f'2018-{i:02d}' for i in range(4,8)]}
    dest=Path('historical.json')
    dest.with_suffix('.tmp').write_text(json.dumps(report))
    dest.with_suffix('.tmp').replace(dest)
    print('Historical report ready ·',sum(map(len,report.values())),'seller-months')
