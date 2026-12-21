# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Local-only live dashboard with SSE updates and safe text rendering."""
from __future__ import annotations
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time
from contextlib import contextmanager
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import urlparse


class DashboardServer:
    """Serve a small local dashboard; model execution remains outside the HTTP server."""

    def __init__(self, state: dict[str, Any] | None = None, *, host: str = "127.0.0.1", port: int = 0,
                 controller: Any | None = None, event_limit: int = 500) -> None:
        """Create a dashboard server bound to loopback by default.
        
        Args:
            state: state value used by this operation. Optional; defaults to the configured value.
            host: host value used by this operation.
            port: port value used by this operation.
            controller: controller value used by this operation.
            event_limit: event limit value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        if host not in {"127.0.0.1", "localhost"}:
            raise ValueError("dashboard server must bind to loopback by default")
        if event_limit < 1: raise ValueError("event_limit must be positive")
        self.host, self.port, self.controller = host, port, controller
        self.state = dict(state or {})
        self.events: list[dict[str, Any]] = []
        self.event_limit = event_limit
        self._condition = threading.Condition()
        self._state_revision = 0
        self._event_revision = 0
        self._httpd = None
        self._thread = None
        self._tracking_thread = None
        self._tracking_stop = threading.Event()
        self._resource_monitor = None
        self._metrics_provider = None
        self.url = None

    @contextmanager
    def run(self, *, metrics: Callable[[], Mapping[str, Any]] | None = None, interval: float = 1.0):
        """Start the dashboard and automatic resource sampling for a training block.
        
                The server and monitor are stopped even if training raises. To display custom
                training metrics live, pass a zero-argument ``metrics`` callback returning a
                mapping such as ``{"loss": loss, "accuracy": accuracy}``.
        
        Args:
            metrics: metrics value used by this operation.
            interval: interval value used by this operation.
        
        Returns:
            The result produced by this operation: start the dashboard and automatic resource sampling for a training block..
        """
        if interval <= 0:
            raise ValueError("interval must be positive")
        from remgu.visualization.resource_monitor import ResourceMonitor
        self._resource_monitor = ResourceMonitor()
        self._metrics_provider = metrics
        self._tracking_stop.clear()
        self.update_state({"status": "running"})
        self.url = self.start()
        self._tracking_thread = threading.Thread(target=self._sample_loop, args=(interval,), name="remgu-resource-monitor", daemon=True)
        self._tracking_thread.start()
        try:
            yield self.url
        except BaseException:
            self.update_state({"status": "failed"})
            raise
        else:
            self.update_state({"status": "completed"})
        finally:
            self._tracking_stop.set()
            if self._tracking_thread is not None:
                self._tracking_thread.join(timeout=max(2.0, interval + 1.0))
            self.stop()

    def _sample_loop(self, interval: float) -> None:
        """Collect resource and user metrics until dashboard tracking is stopped.

        Args:
            interval: Number of seconds between consecutive resource samples.

        Returns:
            None: The method updates dashboard state until the stop event is set.
        """
        while not self._tracking_stop.wait(interval):
            values: dict[str, Any] = {"live_resources": self._resource_monitor.sample()}
            if self._metrics_provider is not None:
                try:
                    metric_values = dict(self._metrics_provider())
                    values["metrics"] = metric_values
                    history = dict(self.state.get("metric_history", {}))
                    for name, value in metric_values.items():
                        if isinstance(value, (int, float)):
                            history.setdefault(name, []).append(value)
                    values["metric_history"] = history
                    if metric_values:
                        values["main_metric_value"] = next(reversed(metric_values.values()))
                except Exception as exc:
                    self.publish_event({"type": "log", "message": f"Metrics callback failed: {exc}"})
            self.update_state(values)
        if self._resource_monitor is not None:
            self.update_state({"resource_summary": self._resource_monitor.summary()})

    def track(self, *, metrics: Callable[[], Mapping[str, Any]] | None = None, interval: float = 1.0):
        """Create a decorator that runs a function inside a dashboard session.

        Args:
            metrics: Optional callback returning the metrics to publish while the function runs.
            interval: Number of seconds between resource samples.

        Returns:
            DashboardTrackedCallable: Decorator object that wraps the supplied training function.
        """
        from remgu.dashboard.dashboard_tracked_callable import DashboardTrackedCallable
        return DashboardTrackedCallable(self, metrics=metrics, interval=interval)

    def log_metrics(self, **metrics: Any) -> None:
        """Publish a small metric snapshot without constructing a full dashboard state.
        
        Args:
            **metrics: **metrics value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        current = dict(self.state.get("metrics", {}))
        current.update(metrics)
        history = dict(self.state.get("metric_history", {}))
        for name, value in metrics.items():
            if isinstance(value, (int, float)):
                history.setdefault(name, []).append(value)
        self.update_state({"metrics": current, "metric_history": history,
                           "main_metric_value": next(reversed(metrics.values())) if metrics else self.state.get("main_metric_value")})

    def update_state(self, values: dict[str, Any]) -> None:
        """Merge a new state snapshot and publish it to connected browsers.
        
        Args:
            values: values value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        with self._condition:
            self.state.update(values)
            self._state_revision += 1
            self._condition.notify_all()

    def publish_event(self, event: dict[str, Any]) -> None:
        """Append a structured event, keeping Probe diagnostics available separately.
        
        Args:
            event: event value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        record = dict(event)
        record.setdefault("timestamp", time.time())
        record.setdefault("type", "log")
        with self._condition:
            self.events.append(record)
            self.events = self.events[-self.event_limit:]
            self._event_revision += 1
            self._condition.notify_all()

    def snapshot(self) -> dict[str, Any]:
        """Return a copy of state, bounded SVG previews and recent diagnostic events.
        
        Returns:
            dict[str, Any]: A copy of state, bounded SVG previews and recent diagnostic events.
        """
        with self._condition:
            state = dict(self.state)
            events = [dict(event) for event in self.events]
        config = state.get("config") if isinstance(state.get("config"), dict) else state
        param_types = config.get("param_types", {}) if isinstance(config.get("param_types", {}), dict) else {}
        parameter_specs = {name: dict(spec) for name, spec in
                           getattr(self.controller, "parameter_specs", {}).items()} if self.controller is not None else {}
        for name, category in param_types.items():
            if category not in {"hot", "structural", "view"}:
                continue
            if name in parameter_specs:
                parameter_specs[name]["category"] = category
            elif category in {"structural", "view"}:
                value = config.get(name)
                value_type = "int" if isinstance(value, int) and not isinstance(value, bool) else (
                    "float" if isinstance(value, float) else "bool" if isinstance(value, bool) else "str")
                parameter_specs[name] = {"category": category, "type": value_type,
                                          "value": value, "description": name}
        if self.controller is not None or parameter_specs:
            state["control_parameters"] = {name: {key: value for key, value in spec.items()
                                                   if key in {"type", "min", "max", "description", "category", "value", "step"}}
                                           for name, spec in parameter_specs.items()}
            state["control_commands"] = sorted(getattr(self.controller, "commands", {}).keys()) if self.controller is not None else []
        world_data = state.get("world")
        if isinstance(world_data, dict) and world_data.get("adjacency"):
            try:
                from remgu.simulation import GraphWorld
                from remgu.visualization import GraphRenderer
                world = GraphWorld({int(k): v for k, v in world_data["adjacency"].items()},
                                   {int(k): v for k, v in world_data["features"].items()},
                                   {int(k): v for k, v in world_data["communities"].items()},
                                   tuple(world_data["critical_bridge"]) if world_data.get("critical_bridge") else None)
                state["graph_svg"] = GraphRenderer().to_svg(world)
            except (KeyError, TypeError, ValueError):
                state["graph_preview_status"] = "unavailable"
        examples_key = "examples" if "examples" in state else "selected_examples"
        if isinstance(state.get(examples_key), list):
            from remgu.example.example_report_selector import ExampleReportSelector
            state[examples_key] = ExampleReportSelector(limit=100).select(state[examples_key])
            state["examples_page_size"] = 10
        # The SVG preview is enough for the browser; do not send a full graph adjacency back to the DOM.
        state.pop("world", None)
        if isinstance(state.get("metric_history"), dict):
            try:
                from remgu.visualization import MetricRenderer
                state["metric_history_svg"] = MetricRenderer().render(state["metric_history"])
            except (TypeError, ValueError):
                state["metric_history_svg"] = None
        if isinstance(state.get("graph_dot"), str): state["graph_dot"] = state["graph_dot"][:10000]
        dot = state.get("architecture_dot")
        if isinstance(dot, str):
            state["architecture_dot"] = dot[:10000]
            try:
                from remgu.visualization import DotSvgRenderer
                state["architecture_svg"] = DotSvgRenderer().render(dot)
            except ValueError:
                state["architecture_preview_status"] = "unsupported DOT subset"
        return {"state": state, "events": events}

    def start(self) -> str:
        """Start serving in a background thread and return the local URL.
        
        Returns:
            str: The str produced by this operation: start serving in a background thread and return the local URL.
        """
        if self._httpd is not None: raise RuntimeError("dashboard server is already running")

        from remgu.dashboard.request_handler import RequestHandler
        self._httpd = ThreadingHTTPServer((self.host, self.port), RequestHandler)
        self._httpd.owner = self
        self._httpd.daemon_threads = True
        self.port = self._httpd.server_address[1]
        self._thread = threading.Thread(target=self._httpd.serve_forever, name="remgu-dashboard", daemon=True)
        self._thread.start()
        return f"http://{self.host}:{self.port}/"

    def stop(self) -> None:
        """Stop the server and release its socket without affecting model execution.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        if self._httpd is None: return
        self._httpd.shutdown(); self._httpd.server_close()
        if self._thread is not None: self._thread.join(timeout=3)
        self._httpd = None; self._thread = None

    def _page(self) -> str:
        """Return the HTML shell; dynamic text is assigned through textContent.
        
        Returns:
            str: The HTML shell; dynamic text is assigned through textContent.
        """
        return r'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ReMgu live dashboard</title>
<style>
body{font:16px/1.5 system-ui,sans-serif;max-width:1100px;margin:1rem auto;padding:0 1rem;color:#172033}header{position:sticky;top:0;background:white;border:1px solid #d6dbe4;border-radius:8px;padding:.8rem;z-index:2}nav{display:flex;gap:.5rem;flex-wrap:wrap;margin:1rem 0}button{padding:.45rem .7rem;margin:.15rem}section{margin:1rem 0;padding:1rem;border:1px solid #d6dbe4;border-radius:8px}pre{white-space:pre-wrap;overflow-wrap:anywhere} .hidden{display:none}table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.4rem;border-bottom:1px solid #ddd}svg,img{max-width:100%;height:auto}.resource-strip{display:flex;gap:1rem;flex-wrap:wrap}.resource{border:1px solid #ddd;padding:.4rem .7rem;border-radius:6px}details{margin:.6rem 0}label{display:inline-flex;gap:.4rem;align-items:center;margin:.3rem}input[type=range]{min-width:180px}
</style></head><body><header><strong>ReMgu Live View</strong><span id="status" style="margin-left:1rem">Connecting…</span><div class="resource-strip"><span class="resource">Main metric: <b id="main-metric">—</b></span><span class="resource">RAM: <b id="ram">—</b></span><span class="resource">CPU: <b id="cpu">—</b></span><span class="resource">GPU: <b id="gpu">—</b></span><span class="resource">VRAM: <b id="vram">—</b></span></div></header>
<nav><button data-tab="charts">Графики</button><button data-tab="model">Модель / данные</button><button data-tab="parameters">Параметры</button><button data-tab="logs">Логи</button></nav>
<section id="charts"><h2>Графики</h2><img id="metric-chart" alt="Live metric history" hidden><details><summary>Дополнительная диагностика</summary><pre id="state"></pre></details></section>
<section id="model" class="hidden"><h2>Модель и данные</h2><details open><summary>Граф</summary><img id="graph-image" alt="Graph preview"><pre id="graph-text"></pre></details><details><summary>Архитектура модели</summary><img id="architecture-image" alt="Model architecture preview"><pre id="architecture-text"></pre></details><h3>Отобранные примеры</h3><label>Фильтр <input id="example-filter" type="search" placeholder="Фильтр по тексту"></label><div id="examples-table"></div><button id="examples-prev">Назад</button><span id="examples-page-status"></span><button id="examples-next">Вперёд</button></section>
<section id="parameters" class="hidden"><h2>Параметры</h2><div id="controls"></div><p id="parameter-status" aria-live="polite"></p></section><section id="logs" class="hidden"><h2>Логи и события</h2><details open><summary>События</summary><div id="events"></div></details><details><summary>Probe and model health / диагностика</summary><div id="probe-events"></div></details></section>
<script>
const stateNode=document.getElementById('state'),probeNode=document.getElementById('probe-events'),eventsNode=document.getElementById('events'),controlsNode=document.getElementById('controls');let exampleRows=[],examplePage=0;const pageSize=10;
async function sendControl(payload){const response=await fetch('/api/command',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const result=await response.json();if(!response.ok)throw new Error(result.error||'control rejected');return result}
function setText(id,value){document.getElementById(id).textContent=value===null||value===undefined?'—':String(value)}
function renderExamples(){const target=document.getElementById('examples-table');target.replaceChildren();const query=document.getElementById('example-filter').value.toLowerCase();const filtered=exampleRows.filter(row=>JSON.stringify(row).toLowerCase().includes(query));const pages=Math.max(1,Math.ceil(filtered.length/pageSize));examplePage=Math.min(examplePage,pages-1);const table=document.createElement('table'),head=document.createElement('thead'),hr=document.createElement('tr');const cols=Array.from(new Set(filtered.slice(0,1).flatMap(row=>Object.keys(row))));for(const col of cols){const th=document.createElement('th');th.textContent=col;hr.appendChild(th)}head.appendChild(hr);table.appendChild(head);const body=document.createElement('tbody');for(const row of filtered.slice(examplePage*pageSize,(examplePage+1)*pageSize)){const tr=document.createElement('tr');for(const col of cols){const td=document.createElement('td');const value=row[col];td.textContent=typeof value==='object'&&value!==null?JSON.stringify(value):String(value??'');tr.appendChild(td)}body.appendChild(tr)}table.appendChild(body);target.appendChild(table);setText('examples-page-status',`Page ${examplePage+1} / ${pages} (${filtered.length} examples)`);document.getElementById('examples-prev').disabled=examplePage===0;document.getElementById('examples-next').disabled=examplePage+1>=pages}
function buildControls(state){controlsNode.replaceChildren();const params=state.control_parameters||{},commands=state.control_commands||[];for(const [name,spec] of Object.entries(params)){const category=spec.category||'hot';const wrapper=document.createElement('div');const label=document.createElement('label');label.textContent=(spec.description||name)+' ';let input;
if(category==='hot'){input=document.createElement('input');input.type='range';input.name=name;input.min=spec.min??0;input.max=spec.max??1;input.step=spec.step??(spec.type==='int'?1:'any');input.value=spec.value??spec.min??0;const valueLabel=document.createElement('output');valueLabel.textContent=input.value;input.addEventListener('input',()=>valueLabel.textContent=input.value);label.append(input,valueLabel);const button=document.createElement('button');button.textContent='Apply';button.addEventListener('click',async()=>{const value=spec.type==='int'?Number.parseInt(input.value,10):Number(input.value);try{await sendControl({action:'parameter',name,value});setText('parameter-status','Параметр применён: '+name)}catch(error){setText('parameter-status',error.message)}});wrapper.append(label,button)}else if(category==='structural'){input=document.createElement('input');input.type=spec.type==='int'||spec.type==='float'?'number':'text';input.value=spec.value??'';label.appendChild(input);const warning=document.createElement('span');warning.textContent='Требуется перезапуск; изменение здесь не применяется.';wrapper.append(label,warning)}else{input=document.createElement('input');input.type='text';input.value=spec.value??'';label.appendChild(input);input.addEventListener('input',()=>{document.getElementById('example-filter').value=input.value;examplePage=0;renderExamples()});wrapper.appendChild(label)}controlsNode.appendChild(wrapper)}for(const command of commands){if(!['pause','resume','stop','checkpoint'].includes(command))continue;const button=document.createElement('button');button.textContent=command;button.addEventListener('click',async()=>{try{await sendControl({action:command});setText('parameter-status','Command accepted: '+command)}catch(error){setText('parameter-status',error.message)}});controlsNode.appendChild(button)}}
function setImage(id,svg){const node=document.getElementById(id);if(svg){node.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg);node.hidden=false}else{node.removeAttribute('src');node.hidden=true}}
function render(data){const s=data.state||{};setText('status','Connected; state refreshed');stateNode.textContent=JSON.stringify(s,null,2);const resources=s.live_resources||s.resource_usage||{};setText('main-metric',s.main_metric_value??(s.metrics?JSON.stringify(s.metrics):null));setText('ram',resources.ram_bytes_process==null?null:(resources.ram_bytes_process/1048576).toFixed(1)+' MB');setText('cpu',resources.cpu_percent_process==null?null:resources.cpu_percent_process+'%');setText('gpu',resources.gpu_utilization_percent==null?null:resources.gpu_utilization_percent+'%');setText('vram',resources.vram_bytes_device_used==null?null:(resources.vram_bytes_device_used/1048576).toFixed(1)+' MB');buildControls(s);setImage('metric-chart',s.metric_history_svg);setImage('graph-image',s.graph_svg);setImage('architecture-image',s.architecture_svg);document.getElementById('graph-text').textContent=s.graph_dot||s.graph_preview_status||'Graph data unavailable';document.getElementById('architecture-text').textContent=s.architecture_dot||s.architecture_preview_status||'Architecture data unavailable';exampleRows=s.examples||s.selected_examples||[];examplePage=0;renderExamples();probeNode.replaceChildren();eventsNode.replaceChildren();for(const item of (data.events||[])){const row=document.createElement('pre');row.textContent=JSON.stringify(item,null,2);(String(item.type||'').toLowerCase().includes('probe')||String(item.category||'').toLowerCase()==='probe'?probeNode:eventsNode).appendChild(row)}}
document.getElementById('example-filter').addEventListener('input',()=>{examplePage=0;renderExamples()});document.getElementById('examples-prev').addEventListener('click',()=>{examplePage=Math.max(0,examplePage-1);renderExamples()});document.getElementById('examples-next').addEventListener('click',()=>{examplePage++;renderExamples()});for(const button of document.querySelectorAll('[data-tab]'))button.addEventListener('click',()=>{for(const section of document.querySelectorAll('body>section'))section.classList.toggle('hidden',section.id!==button.dataset.tab)});fetch('/api/state').then(r=>r.json()).then(render).catch(()=>setText('status','State unavailable'));const source=new EventSource('/events');source.onmessage=e=>{try{render(JSON.parse(e.data))}catch(_){}};source.onerror=()=>setText('status','Connection interrupted; retrying…');
</script></body></html>'''
