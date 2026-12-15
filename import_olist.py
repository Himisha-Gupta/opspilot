"""Scale demo demand using monthly Olist order-item volume. No personal data exported."""
from pathlib import Path
from collections import Counter
import csv,sys,statistics
folder=Path(sys.argv[1])
month=sys.argv[2]
def read(name):
    with (folder/('olist_'+name+'_dataset.csv')).open(encoding='utf-8-sig') as f:
        yield from csv.DictReader(f)
orders={r['order_id']:r['order_purchase_timestamp'][:7] for r in read('orders')
        if r['order_status']=='delivered'}
months=Counter(orders.get(r['order_id'],'') for r in read('order_items'))
period=[f'2017-{i:02d}' for i in range(1,13)]
if not all(months[m] for m in period) or month not in period:
    raise SystemExit('Use full orders and order_items files and a month in 2017, e.g. 2017-11')
factor=months[month]/statistics.mean(months[m] for m in period)
with open('inventory.csv') as f,open('olist_seed.csv','w') as out:
    rows=csv.DictReader(f)
    w=csv.DictWriter(out,fieldnames=rows.fieldnames)
    w.writeheader()
    for r in rows:
        r['daily']=max(1,round(int(r['daily'])*factor))
        w.writerow(r)
print('Delivered order IDs:',len(orders),'monthly items:',months[month],'demand multiplier:',factor)
