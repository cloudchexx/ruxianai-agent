import sqlite3
db = sqlite3.connect('/root/autodl-tmp/work/data/mammocopilot.db')
cur = db.cursor()
cur.execute('SELECT COUNT(*) FROM diagnoses')
print('diagnoses count:', cur.fetchone()[0])
cur.execute('SELECT COUNT(*) FROM studies')
print('studies count:', cur.fetchone()[0])
cur.execute('SELECT id,status,birads_overall FROM studies LIMIT 3')
for r in cur.fetchall():
    print(f'  study: {r[0][:16]} status={r[1]} birads={r[2]}')
cur.execute('SELECT id,study_id,status FROM diagnoses LIMIT 3')
rows = cur.fetchall()
if rows:
    for r in rows:
        print(f'  diagnosis: {r[0][:16]} study={r[1][:16]} status={r[2]}')
else:
    print('  *** NO DIAGNOSIS RECORDS ***')
db.close()
