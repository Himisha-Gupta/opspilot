import tempfile,unittest,shutil,subprocess,sys,sqlite3,os
from pathlib import Path
from contextlib import closing
from prepare import aggregate
class Upgrade(unittest.TestCase):
    def test_copy_and_history(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for f in ('app.py','engine.py','prepare.py','inventory.csv','import_olist.py'):
                shutil.copy(f,root)
            (root/'olist_orders_dataset.csv').write_text('order_id,order_status,order_purchase_timestamp\n'+''.join(f'{m},delivered,2017-{m:02d}-01\n' for m in range(1,13))+'13,canceled,2017-11-01\n')
            (root/'olist_order_items_dataset.csv').write_text('order_id,product_id\n'+''.join(f'{m},a\n' for m in range(1,14))+'11,b\n')
            (root/'olist_products_dataset.csv').write_text('product_id,product_category_name\na,books\nb,toys\n')
            self.assertEqual(aggregate(root)['monthly'][10],2)
            def run(*args):
                subprocess.run([sys.executable,*args],cwd=root,check=True,
                    env=dict(os.environ,DB_PATH='november.db',SEED_CSV='inventory.csv',APPROVAL_KEY='test'))
            run('-c','import app')
            old=root/'november.db'
            original=old.read_bytes()
            run('prepare.py','.','.')
            run('-c',"""import app
app.DB='planner.db'
s=app.Scenario()
p=app.simulate(s)
assert app.approve(s,p['token'],'test')['history']
assert app.demand()['products']==2""")
            run('prepare.py','.','.')
            self.assertEqual(original,old.read_bytes())
            with closing(sqlite3.connect(root/'planner.db')) as db:
                self.assertEqual(db.execute('select count(*) from audit').fetchone()[0],1)
            old.unlink()
            (root/'planner.db').unlink()
            run('prepare.py','.','.')
            self.assertTrue((root/'planner.db').exists())
