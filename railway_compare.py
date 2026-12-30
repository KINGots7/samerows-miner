# One-off timing: stock blue_search vs fast_miner on demo, seed 2, seed 3.
import hashlib, sys, time
sys.path.insert(0, '/app')
import neurons.miner as miner
stock = miner.blue_search
from neurons.miner import BlueTask
from samerows.tasks import ORIGINAL_SQL, DDL, ALLOWED_TABLES
from samerows.task_bank import rotate_task
tasks = [('demo', ORIGINAL_SQL, list(DDL), sorted(ALLOWED_TABLES))]
for s in (2, 3):
    t = rotate_task(s)
    tasks.append((f'seed{s}:{t.name}', t.original_sql, list(t.ddl), sorted(t.allowed_tables)))
stock_out = {}
for name, sql, ddl, allowed in tasks:
    t0 = time.time()
    res = stock(BlueTask(original_sql=sql, ddl=ddl, allowed_tables=allowed))
    stock_out[name] = res['rewrite_sql']
    print('RAILWAYCMP stock', name, round(time.time() - t0, 3), 's', hashlib.sha256(res['rewrite_sql'].encode()).hexdigest()[:12], flush=True)
import fast_miner
for name, sql, ddl, allowed in tasks:
    t0 = time.time()
    res = fast_miner.fast_blue_search(BlueTask(original_sql=sql, ddl=ddl, allowed_tables=allowed))
    same = res['rewrite_sql'] == stock_out[name]
    print('RAILWAYCMP fast', name, round(time.time() - t0, 3), 's', hashlib.sha256(res['rewrite_sql'].encode()).hexdigest()[:12], 'MATCH' if same else 'DIFF', flush=True)
print('RAILWAYCMP done', flush=True)
