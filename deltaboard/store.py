"""History in SQLite: one sample per minute, one row per day."""
import json
import sqlite3
import threading

RETENTION_SECONDS = 30 * 86400
BUCKET_SECONDS = 300
HISTORY_BUCKETS = 432  # 36 h in 5-minute buckets


class Store:
    def __init__(self, path):
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        with self._db:
            self._db.execute("create table if not exists samples (t integer primary key, soc real, input real, output real, pv real)")
            self._db.execute("create table if not exists days (date text primary key, data text not null)")

    def add(self, t, soc, power_in, power_out, pv, day):
        with self._lock, self._db:
            self._db.execute("insert or replace into samples values (?,?,?,?,?)", (int(t), soc, power_in, power_out, pv))
            self._db.execute("insert or replace into days values (?,?)", (day["date"], json.dumps(day)))
            self._db.execute("delete from samples where t < ?", (int(t) - RETENTION_SECONDS,))

    def last_day(self):
        with self._lock:
            row = self._db.execute("select data from days order by date desc limit 1").fetchone()
        return json.loads(row[0]) if row else None

    def history(self, now):
        """Mean values per bucket; buckets without data only carry their time."""
        last = int(now) // BUCKET_SECONDS * BUCKET_SECONDS
        first = last - (HISTORY_BUCKETS - 1) * BUCKET_SECONDS
        with self._lock:
            rows = self._db.execute(
                "select t / ? * ?, avg(soc), avg(input), avg(output), avg(pv) from samples"
                " where t >= ? and t <= ? group by 1", (BUCKET_SECONDS, BUCKET_SECONDS, first, int(now))).fetchall()
        found = {r[0]: {k: round(v, 1) for k, v in zip(("soc", "in", "out", "pv"), r[1:]) if v is not None} for r in rows}
        return [{"t": t, **found.get(t, {})} for t in range(first, last + 1, BUCKET_SECONDS)]
