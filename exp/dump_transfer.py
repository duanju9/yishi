import re
import sys

sys.path.insert(0, "app")
import store

rows = store.knowledge_all()


def show(pred, label):
    print("==", label)
    for r in rows:
        if pred(r):
            print("  ", r["level"][:4], r["resource_id"][-4:], r["statement"][:62],
                  "| tags=", ",".join(r.get("scene_tags") or []))


show(lambda r: "雪山" in (r.get("scene_tags") or []), "雪山")
show(lambda r: "咖啡店" in (r.get("scene_tags") or []), "咖啡店")
show(lambda r: re.search(r"(两倍|三倍|2倍|3倍|放大|焦距|倍镜)", r["statement"]), "含倍镜/焦距")
