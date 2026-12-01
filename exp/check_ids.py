import re

js = open("app/web/app.js", encoding="utf-8").read()
html = open("app/web/index.html", encoding="utf-8").read()
ids = set(re.findall(r"\$\('#([A-Za-z0-9_\-]+)'\)", js))
missing = sorted(i for i in ids if f'id="{i}"' not in html)
print("referenced ids:", len(ids))
print("missing in index.html:", missing)
