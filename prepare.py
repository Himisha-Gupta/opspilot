import csv,sys,json,sqlite3
from pathlib import Path
from collections import Counter
from contextlib import closing
from importlib.util import find_spec
import subprocess

def aggregate(folder):
    def read(name):
        with (folder/f'olist_{name}_dataset.csv').open(encoding='utf-8-sig') as f:
            yield from csv.DictReader(f)
    orders={r['order_id']:r['order_purchase_timestamp'][:7] for r in read('orders')
            if r['order_status']=='delivered' and r['order_purchase_timestamp'].startswith('2017-')}
    products={r['product_id']:r['product_category_name'] or 'unknown' for r in read('products')}
    totals=Counter()
    categories=Counter()
    skus=Counter()
    for r in read('order_items'):
        month=orders.get(r['order_id'])
        if month:
            totals[month]+=1
            if month=='2017-11':
                categories[products.get(r['product_id'],'unknown')]+=1
                skus[r['product_id']]+=1
    monthly=[totals[f'2017-{m:02d}'] for m in range(1,13)]
    if not min(monthly):
        raise ValueError('Missing 2017 monthly data')
    return dict(monthly=monthly,categories=categories.most_common(5),products=len(skus),
                top=[[k[:10],n] for k,n in skus.most_common(5)])

if __name__=='__main__':
    folder,old=map(Path,sys.argv[1:])
    stats=aggregate(folder) if (folder/'olist_orders_dataset.csv').exists() else None
    if stats: print('November line items:',stats['monthly'][10])
    db=Path('planner.db')
    if not db.exists():
        previous=Path.home()/'Downloads/OpsPilotV2/planner.db'
        newest=Path.home()/'Downloads/OpsPilotV3/planner.db'
        if newest.exists(): previous=newest
        final=Path.home()/'Downloads/OpsPilot-Final/planner.db'
        if final.exists(): previous=final
        source=previous if old==Path.home()/'Downloads/OpsPilot' and previous.is_file() else old/'november.db'
        if source.is_file():
            with closing(sqlite3.connect(source.resolve().as_uri()+'?mode=ro',uri=True)) as src, closing(sqlite3.connect('snapshot.tmp')) as dst:
                assert src.execute('select count(*) from inventory').fetchone()[0]==15
                src.backup(dst)
            Path('snapshot.tmp').replace(db)
            print('Copied inventory and history from',source,'')
        elif stats:
            subprocess.run([sys.executable,'import_olist.py',str(folder),'2017-11'],check=True)
            import os
            os.environ.update(DB_PATH='planner.db',SEED_CSV='olist_seed.csv')
            import app
    if stats: Path('demand.json').write_text(json.dumps(stats))
