import sqlite3
for a in "AB":
    c=sqlite3.connect(f"file:{a}/vault.db?mode=ro",uri=True); print(a,[r[0] for r in c.execute("select name from sqlite_master where name like 'sqlite_stat%' or name like 'ix_picture_file_path%'")],c.execute("select count(*),sum(deleted) from picture").fetchone())
