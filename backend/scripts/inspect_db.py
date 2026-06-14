import sqlite3
import sys

db = sqlite3.connect(sys.argv[1])
cur = db.cursor()
tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
print('tables:', tables)
for t in tables:
    n = cur.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
    print(f'{t}: {n}')
if 'post' in tables:
    print('--- posts ---')
    for row in cur.execute('SELECT user_id, substr(content,1,150) FROM post LIMIT 10'):
        print(row)
if 'comment' in tables:
    print('--- comments ---')
    for row in cur.execute('SELECT user_id, substr(content,1,150) FROM comment LIMIT 10'):
        print(row)
