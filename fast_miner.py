"""Faster start-up file for the SameRows reference Blue miner.

Put this file in the root of the samerows clone and run:
    uvicorn fast_miner:app --host 0.0.0.0 --port $PORT

It does not edit the SameRows code or change which rewrite is chosen. The
stock blue_search starts a new Python + DuckDB process for every query, one
after another, and reruns the original query for every candidate. This file:
  1. runs each distinct (database, query) pair once per task,
  2. runs those pairs a few at a time,
  3. remembers finished answers, so a repeated task returns at once.
A failed or timed-out query is never remembered. It is run again.

Settings: FAST_WORKERS (default 4), FAST_WARM_DEMO=0 to skip the warm-up.
"""
import copy
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import neurons.miner as miner
import samerows.sandbox as sandbox

log = logging.getLogger("uvicorn.error")
WORKERS = max(1, int(os.environ.get("FAST_WORKERS", "4")))
_run_query = sandbox.run_query
_blue_search = miner.blue_search
_local = threading.local()
_answers = {}
_locks = {}
_guard = threading.Lock()


def _key(setup, sql):
    return (tuple(setup), sql)


def _cached_run_query(setup, sql, timeout_s=2.0, rows_by_table=None,
                      allowed_tables=None):
    cache = getattr(_local, "cache", None)
    if cache is not None and not rows_by_table:
        hit = cache.get(_key(setup, sql))
        if hit is not None:
            return hit
    result = _run_query(setup, sql, timeout_s, rows_by_table=rows_by_table,
                        allowed_tables=allowed_tables)
    if cache is not None and not rows_by_table and "error" not in result:
        cache[_key(setup, sql)] = result
    return result


def _prefill(task):
    allowed = {t.lower() for t in task.allowed_tables}
    queries = [task.original_sql]
    for cand in miner.candidates(task.original_sql, task.ddl):
        if sandbox.validate_sql(cand["rewrite_sql"], allowed)[0]:
            queries.append(cand["rewrite_sql"])
    jobs = {_key(db, sql): (db, sql)
            for db in miner._edge_databases(task.ddl) for sql in queries}
    with ThreadPoolExecutor(WORKERS) as pool:
        results = pool.map(lambda job: _run_query(*job), jobs.values())
        return {k: r for k, r in zip(jobs, results) if "error" not in r}


def _is_clean(result):
    """Only remember a full search that had no timeout or worker crash."""
    evaluated = result.get("candidates_evaluated")
    return evaluated is not None and not any(
        "timeout" in str(e.get("reason")) or "worker_failed" in
        str(e.get("reason")) for e in evaluated)


def fast_blue_search(task):
    if not task.ddl or not task.allowed_tables or miner.llm_enabled():
        return _blue_search(task)
    key = (task.original_sql, tuple(task.ddl), tuple(task.allowed_tables))
    with _guard:
        lock = _locks.setdefault(key, threading.Lock())
    with lock:
        if key in _answers:
            return copy.deepcopy(_answers[key])
        started = time.monotonic()
        try:
            _local.cache = _prefill(task)
        except Exception as exc:
            log.warning("fast_miner prefill failed, using stock path: %s", exc)
            _local.cache = {}
        try:
            result = _blue_search(task)
        finally:
            _local.cache = None
        log.info("blue_search took %.1fs, rewrite=%s",
                 time.monotonic() - started, result.get("transform_applied"))
        if _is_clean(result):
            if len(_answers) >= 64:
                _answers.clear()
            _answers[key] = copy.deepcopy(result)
        return result


sandbox.run_query = _cached_run_query
miner.blue_search = fast_blue_search
app = miner.app


def _warm_demo():
    from samerows.tasks import ALLOWED_TABLES, DDL, ORIGINAL_SQL
    fast_blue_search(miner.BlueTask(
        original_sql=ORIGINAL_SQL, ddl=list(DDL),
        allowed_tables=sorted(ALLOWED_TABLES)))


if os.environ.get("FAST_WARM_DEMO", "1") != "0":
    threading.Thread(target=_warm_demo, daemon=True).start()
