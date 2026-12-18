import json

PROM = {"type": "prometheus", "uid": "prometheus"}
LOKI = {"type": "loki", "uid": "loki"}
panels = []
pid = 0


def add(panel, x, y, w, h):
    global pid
    pid += 1
    panel["id"] = pid
    panel["gridPos"] = {"x": x, "y": y, "w": w, "h": h}
    panels.append(panel)


def row(title, y):
    add({"type": "row", "title": title, "collapsed": False, "panels": []}, 0, y, 24, 1)


def stat(title, expr, legend, x, y, w=4, h=4, mapping=None, unit=None):
    p = {
        "type": "stat",
        "title": title,
        "datasource": PROM,
        "targets": [{"refId": "A", "expr": expr, "legendFormat": legend, "datasource": PROM}],
        "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}, "colorMode": "background", "graphMode": "none", "textMode": "value_and_name", "justifyMode": "center"},
        "fieldConfig": {"defaults": {"thresholds": {"mode": "absolute", "steps": [{"color": "red", "value": None}, {"color": "green", "value": 1}]}}, "overrides": []},
    }
    if mapping:
        p["fieldConfig"]["defaults"]["mappings"] = [{"type": "value", "options": mapping}]
    if unit:
        p["fieldConfig"]["defaults"]["unit"] = unit
    add(p, x, y, w, h)


def timeseries(title, targets, x, y, w=8, h=7, unit=None, maxv=None):
    p = {
        "type": "timeseries",
        "title": title,
        "datasource": PROM,
        "targets": [{"refId": chr(65 + i), "expr": e, "legendFormat": l, "datasource": PROM} for i, (e, l) in enumerate(targets)],
        "options": {"legend": {"displayMode": "list", "placement": "bottom"}, "tooltip": {"mode": "multi"}},
        "fieldConfig": {"defaults": {"custom": {"lineWidth": 2, "fillOpacity": 10}}, "overrides": []},
    }
    if unit:
        p["fieldConfig"]["defaults"]["unit"] = unit
    if maxv is not None:
        p["fieldConfig"]["defaults"]["min"] = 0
        p["fieldConfig"]["defaults"]["max"] = maxv
    add(p, x, y, w, h)


def logs(title, expr, x, y, w=12, h=10):
    add({
        "type": "logs",
        "title": title,
        "datasource": LOKI,
        "targets": [{"refId": "A", "expr": expr, "datasource": LOKI}],
        "options": {"showTime": False, "wrapLogMessage": True, "sortOrder": "Descending", "dedupStrategy": "none", "enableLogDetails": True},
    }, x, y, w, h)


updown = {"0": {"text": "DOWN", "color": "red"}, "1": {"text": "UP", "color": "green"}}

row("Stack de production", 0)
stat("products /health", 'probe_success{job="blackbox-health",service="products"}', "products", 0, 1, mapping=updown)
stat("orders /health", 'probe_success{job="blackbox-health",service="orders"}', "orders", 4, 1, mapping=updown)
stat("nginx /products", 'probe_success{job="blackbox-health",service="nginx"}', "nginx", 8, 1, mapping=updown)
stat("MySQL", "mysql_up", "mysql", 12, 1, mapping=updown)
stat("Connexions MySQL", "mysql_global_status_threads_connected", "connexions", 16, 1)
stat("Alertes actives", 'sum(ALERTS{alertstate="firing"}) or vector(0)', "alertes", 20, 1)
panels[-1]["fieldConfig"]["defaults"]["thresholds"]["steps"] = [{"color": "green", "value": None}, {"color": "red", "value": 1}]
panels[-2]["fieldConfig"]["defaults"]["thresholds"]["steps"] = [{"color": "green", "value": None}]

timeseries("Disponibilité des sondes (1 = ok)", [('probe_success{job="blackbox-health"}', "{{service}}")], 0, 5, maxv=1)
timeseries("Temps de réponse des sondes", [('probe_duration_seconds{job="blackbox-health"}', "{{service}}")], 8, 5, unit="s")
timeseries("Requêtes MySQL par seconde", [("rate(mysql_global_status_queries[1m])", "queries/s"), ("rate(mysql_global_status_commands_total{command=~'insert|select'}[1m])", "{{command}}/s")], 16, 5)

row("Hôte", 12)
timeseries("CPU (%)", [('100 - (avg by (instance) (rate(node_cpu_seconds_total{mode="idle"}[2m])) * 100)', "cpu")], 0, 13, unit="percent", maxv=100)
timeseries("Mémoire utilisée (%)", [("(1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes) * 100", "mémoire")], 8, 13, unit="percent", maxv=100)
timeseries("Disque / utilisé (%)", [('(1 - node_filesystem_avail_bytes{mountpoint="/",fstype!~"tmpfs|overlay"} / node_filesystem_size_bytes{mountpoint="/",fstype!~"tmpfs|overlay"}) * 100', "disque /")], 16, 13, unit="percent", maxv=100)

row("Logs", 20)
logs("Tous les logs de la stack (project=$project)", '{project="$project"}', 0, 21)
logs("WARN et ERROR seulement", '{project="$project"} |~ " (WARN|ERROR) "', 12, 21)
logs("Suivre une requête (id=$request_id)", '{project="$project"} |= "id=$request_id"', 0, 31, 24, 8)

dashboard = {
    "uid": "devops-m1-production",
    "title": "DevOps M1 : stack de production",
    "tags": ["devops-m1"],
    "timezone": "browser",
    "schemaVersion": 39,
    "version": 1,
    "refresh": "10s",
    "time": {"from": "now-30m", "to": "now"},
    "templating": {"list": [
        {"name": "project", "label": "Projet Compose", "type": "textbox", "query": "demo", "current": {"text": "demo", "value": "demo"}},
        {"name": "request_id", "label": "Identifiant de requête", "type": "textbox", "query": "", "current": {"text": "", "value": ""}},
    ]},
    "panels": panels,
}

with open("dashboards/production.json", "w", encoding="utf-8") as f:
    json.dump(dashboard, f, ensure_ascii=False, indent=2)
print("dashboards/production.json", len(panels), "panels")
