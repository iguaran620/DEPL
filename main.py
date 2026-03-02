from __future__ import annotations

import asyncio
import os
import json
import html
import random
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

import db

app = FastAPI(title="Pulse Receiver Simulation", version="1.0.0")


class PulseIn(BaseModel):
    node_id: str = Field(min_length=1, max_length=64)
    reference: str = Field(min_length=1, max_length=128)
    person_id: Optional[str] = Field(default=None, min_length=1, max_length=64)
    station_id: Optional[str] = Field(default=None, min_length=1, max_length=64)
    payload: Optional[Dict[str, Any]] = None


class PulseOut(BaseModel):
    id: str
    node_id: str
    reference: str
    server_time_iso: str
    person_id: Optional[str] = None
    station_id: Optional[str] = None
    work_date: Optional[str] = None
    pulse_count: Optional[int] = None
    first_pulse_time_iso: Optional[str] = None
    elapsed_seconds: Optional[int] = None


API_KEY = "changeme"  # optional simple protection

SIMULATE_RANDOM_PULSES = True
SIM_PEOPLE = [f"P{i:03d}" for i in range(1, 21)]
SIM_STATIONS = ["MESA-01", "MESA-02", "MESA-03", "MESA-04"]
_sim_task: Optional[asyncio.Task[None]] = None


@app.on_event("startup")
def _startup() -> None:
    if os.environ.get("MONGODB_URI"):
        db.init_db()

    global _sim_task
    if SIMULATE_RANDOM_PULSES and _sim_task is None:
        _sim_task = asyncio.create_task(_simulate_pulses())


@app.on_event("shutdown")
async def _shutdown() -> None:
    global _sim_task
    if _sim_task is not None:
        _sim_task.cancel()
        try:
            await _sim_task
        except asyncio.CancelledError:
            pass
        _sim_task = None


def _record_pulse(
    *,
    node_id: str,
    reference: str,
    person_id: Optional[str],
    station_id: Optional[str],
    payload: Optional[Dict[str, Any]],
) -> PulseOut:
    now = datetime.now(timezone.utc)
    server_time_iso = now.isoformat()
    payload_json = json.dumps(payload) if payload is not None else None

    work_date = None
    pulse_count = None
    first_pulse_time_iso = None
    elapsed_seconds = None

    if person_id:
        work_date = now.date().isoformat()
        last = db.get_last_pulse_for_day(person_id=person_id, work_date=work_date)
        if last is None:
            pulse_count = 1
            first_pulse_time_iso = server_time_iso
            elapsed_seconds = 0
        else:
            pulse_count = int(last["pulse_count"]) + 1
            first_pulse_time_iso = str(last["first_pulse_time_iso"])
            try:
                first_dt = datetime.fromisoformat(first_pulse_time_iso)
                elapsed_seconds = int((now - first_dt).total_seconds())
            except ValueError:
                elapsed_seconds = None

    new_id = db.insert_pulse(
        node_id=node_id,
        reference=reference,
        server_time_iso=server_time_iso,
        payload_json=payload_json,
        person_id=person_id,
        station_id=station_id,
        work_date=work_date,
        pulse_count=pulse_count,
        first_pulse_time_iso=first_pulse_time_iso,
        elapsed_seconds=elapsed_seconds,
    )

    return PulseOut(
        id=new_id,
        node_id=node_id,
        reference=reference,
        server_time_iso=server_time_iso,
        person_id=person_id,
        station_id=station_id,
        work_date=work_date,
        pulse_count=pulse_count,
        first_pulse_time_iso=first_pulse_time_iso,
        elapsed_seconds=elapsed_seconds,
    )


async def _simulate_pulses() -> None:
    while True:
        await asyncio.sleep(random.uniform(0.4, 2.0))
        person_id = random.choice(SIM_PEOPLE)
        station_id = random.choice(SIM_STATIONS)
        reference = f"SIM-{uuid.uuid4().hex[:8]}"
        _record_pulse(
            node_id="sim-node",
            reference=reference,
            person_id=person_id,
            station_id=station_id,
            payload=None,
        )


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.post("/pulses", response_model=PulseOut)
def receive_pulse(pulse: PulseIn, x_api_key: Optional[str] = Header(default=None)) -> PulseOut:
    if x_api_key is not None and x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API key")

    return _record_pulse(
        node_id=pulse.node_id,
        reference=pulse.reference,
        person_id=pulse.person_id,
        station_id=pulse.station_id,
        payload=pulse.payload,
    )


@app.get("/pulses")
def get_pulses(
    limit: int = 100,
    node_id: Optional[str] = None,
    person_id: Optional[str] = None,
    station_id: Optional[str] = None,
    work_date: Optional[str] = None,
) -> Dict[str, Any]:
    items = db.list_pulses(
        limit=limit,
        node_id=node_id,
        person_id=person_id,
        station_id=station_id,
        work_date=work_date,
    )
    return {"count": len(items), "items": items}


@app.get("/pulses/table", response_class=HTMLResponse)
def pulses_table(
    limit: int = 200,
    node_id: Optional[str] = None,
    person_id: Optional[str] = None,
    station_id: Optional[str] = None,
    work_date: Optional[str] = None,
) -> HTMLResponse:
    items = db.list_pulses(
        limit=limit,
        node_id=node_id,
        person_id=person_id,
        station_id=station_id,
        work_date=work_date,
    )

    headers = ["server_time_iso", "person_id", "pulse_count", "elapsed_seconds"]

    def td(v: Any) -> str:
        if v is None:
            return ""
        return html.escape(str(v))

    rows_html = "".join(
        "<tr>" + "".join(f"<td>{td(it.get(h))}</td>" for h in headers) + "</tr>"
        for it in items
    )
    head_html = "".join(f"<th>{html.escape(h)}</th>" for h in headers)

    css = """
      :root {
        --bg: #f6f8ff;
        --card: #ffffff;
        --text: #172036;
        --muted: #5a688a;
        --line: rgba(23, 32, 54, 0.12);
        --primary: #3b82f6;
        --primary2: #22c55e;
        --warn: #f59e0b;
        --shadow: 0 12px 30px rgba(22, 35, 70, 0.10);
      }
      body {
        margin: 0;
        font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif;
        background: linear-gradient(180deg, #ffffff, var(--bg));
        color: var(--text);
        padding: 22px;
      }
      .wrap { max-width: 1100px; margin: 0 auto; }
      .card {
        background: var(--card);
        border: 1px solid var(--line);
        border-radius: 16px;
        padding: 16px;
        box-shadow: var(--shadow);
      }
      h2 { margin: 0 0 10px; font-size: 20px; letter-spacing: 0.2px; }
      .meta { margin-bottom: 12px; color: var(--muted); font-size: 14px; display:flex; gap:10px; flex-wrap:wrap; }
      .pill { border: 1px solid var(--line); padding: 6px 10px; border-radius: 999px; background: #f8fafc; }
      table { border-collapse: separate; border-spacing: 0; width: 100%; overflow: hidden; border-radius: 12px; border: 1px solid var(--line); }
      thead th {
        text-align: left;
        font-size: 12px;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        color: var(--muted);
        background: #f1f5ff;
        border-bottom: 1px solid var(--line);
        padding: 12px;
        position: sticky;
        top: 0;
      }
      tbody td { padding: 12px; border-bottom: 1px solid var(--line); }
      tbody tr:nth-child(even) td { background: #fbfcff; }
      tbody tr:hover td { background: #eef5ff; }
      .hint { margin-top: 12px; color: var(--muted); font-size: 13px; }
      code { background: #eef2ff; border: 1px solid rgba(59,130,246,0.25); padding: 2px 6px; border-radius: 8px; color: #1d4ed8; }
    """

    page = (
        "<!doctype html>\n"
        "<html lang=\"es\">\n"
        "  <head>\n"
        "    <meta charset=\"utf-8\" />\n"
        "    <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />\n"
        "    <title>Pulsos</title>\n"
        "    <style>\n"
        + css
        + "\n    </style>\n"
        "  </head>\n"
        "  <body>\n"
        "    <div class=\"wrap\">\n"
        "      <div class=\"card\">\n"
        "        <h2>Registro de pulsos</h2>\n"
        f"        <div class=\"meta\"><span class=\"pill\">Mostrando {len(items)} filas</span><span class=\"pill\">limit={int(limit)}</span></div>\n"
        "        <table>\n"
        f"          <thead><tr>{head_html}</tr></thead>\n"
        f"          <tbody>{rows_html}</tbody>\n"
        "        </table>\n"
        "        <div class=\"hint\">Filtra con: <code>?person_id=P001</code> <code>&amp;work_date=YYYY-MM-DD</code></div>\n"
        "      </div>\n"
        "    </div>\n"
        "  </body>\n"
        "</html>"
    )

    return HTMLResponse(content=page)


@app.get("/people/status")
def people_status(work_date: Optional[str] = None) -> Dict[str, Any]:
    if work_date is None:
        work_date = datetime.now(timezone.utc).date().isoformat()

    statuses = []
    for pid in SIM_PEOPLE:
        st = db.get_person_day_status(person_id=pid, work_date=work_date)
        if st is None:
            statuses.append(
                {
                    "person_id": pid,
                    "server_time_iso": None,
                    "pulse_count": 0,
                    "elapsed_seconds": 0,
                }
            )
        else:
            statuses.append(
                {
                    "person_id": pid,
                    "server_time_iso": st.get("server_time_iso"),
                    "pulse_count": int(st.get("pulse_count") or 0),
                    "elapsed_seconds": int(st.get("elapsed_seconds") or 0),
                }
            )

    return {"work_date": work_date, "people": statuses}


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard() -> HTMLResponse:
    people_js = json.dumps(SIM_PEOPLE)

    css = """
      :root {
        --bg: #f6f8ff;
        --card: #ffffff;
        --text: #172036;
        --muted: #5a688a;
        --line: rgba(23, 32, 54, 0.12);
        --primary: #3b82f6;
        --success: #22c55e;
        --warning: #f59e0b;
        --shadow: 0 12px 30px rgba(22, 35, 70, 0.10);
      }
      body {
        margin: 0;
        font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif;
        background: linear-gradient(180deg, #ffffff, var(--bg));
        color: var(--text);
        padding: 22px;
      }
      .wrap { max-width: 1100px; margin: 0 auto; }
      .card {
        background: var(--card);
        border: 1px solid var(--line);
        border-radius: 16px;
        padding: 16px;
        box-shadow: var(--shadow);
      }
      h2 { margin: 0; font-size: 20px; letter-spacing: 0.2px; }
      table { border-collapse: separate; border-spacing: 0; width: 100%; overflow: hidden; border-radius: 12px; border: 1px solid var(--line); }
      thead th {
        text-align: left;
        font-size: 12px;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        color: var(--muted);
        background: #f1f5ff;
        border-bottom: 1px solid var(--line);
        padding: 12px;
        position: sticky;
        top: 0;
      }
      tbody td { padding: 12px; border-bottom: 1px solid var(--line); }
      tbody tr:nth-child(even) td { background: #fbfcff; }
      tbody tr:hover td { background: #eef5ff; }
      .top { display:flex; gap:12px; align-items:center; flex-wrap:wrap; margin: 8px 0 14px; }
      .badge { background:#eef2ff; color:#1d4ed8; padding:4px 10px; border-radius:999px; font-size:12px; border:1px solid rgba(59,130,246,0.25); }
      .right { margin-left:auto; display:flex; gap:10px; align-items:center; flex-wrap:wrap; }
      .hint { color: var(--muted); font-size: 13px; }
      button {
        padding: 9px 12px;
        cursor:pointer;
        border-radius: 12px;
        border: 1px solid rgba(59,130,246,0.35);
        background: linear-gradient(180deg, #60a5fa, #3b82f6);
        color: white;
        font-weight: 600;
        box-shadow: 0 10px 18px rgba(59,130,246,0.22);
      }
      button:active { transform: translateY(1px); }
      .subbtn {
        border: 1px solid var(--line);
        background: #f8fafc;
        color: var(--text);
        box-shadow: none;
      }
    """

    script = """
      const PEOPLE = __PEOPLE__;
      let lastCounts = {};

      function clearHighlight() {
        for (const tr of document.querySelectorAll('tbody tr')) {
          tr.style.outline = '';
          tr.style.boxShadow = '';
        }
      }

      function ensureRows() {
        const tbody = document.getElementById('rows');
        if (tbody.children.length === PEOPLE.length) return;
        tbody.innerHTML = '';

        for (const pid of PEOPLE) {
          const tr = document.createElement('tr');
          tr.setAttribute('data-person', pid);

          const c1 = document.createElement('td');
          c1.textContent = pid;
          c1.style.fontWeight = '700';

          const c2 = document.createElement('td');
          c2.textContent = '';

          const c3 = document.createElement('td');
          c3.textContent = '0';

          const c4 = document.createElement('td');
          c4.textContent = '0';

          tr.appendChild(c1);
          tr.appendChild(c2);
          tr.appendChild(c3);
          tr.appendChild(c4);
          tbody.appendChild(tr);
        }
      }

      async function loadOnce() {
        ensureRows();
        const badge = document.getElementById('status');
        badge.textContent = 'cargando...';

        try {
          const url = new URL('/people/status', window.location.origin);
          const r = await fetch(url.toString());
          const data = await r.json();

          for (const p of data.people) {
            const tr = document.querySelector(`tr[data-person="${p.person_id}"]`);
            if (!tr) continue;

            const tds = tr.querySelectorAll('td');
            const lastTime = p.server_time_iso || '';
            const count = (p.pulse_count ?? 0);
            const elapsed = (p.elapsed_seconds ?? 0);

            tds[1].textContent = lastTime;
            tds[2].textContent = String(count);
            tds[3].textContent = String(elapsed);

            const prev = lastCounts[p.person_id] ?? 0;
            if (count > prev) {
              tr.style.outline = '2px solid rgba(34,197,94,0.55)';
              tr.style.boxShadow = '0 0 0 4px rgba(34,197,94,0.10)';
            }
            lastCounts[p.person_id] = count;
          }

          badge.textContent = 'actualizado';
        } catch (e) {
          badge.textContent = 'sin conexión';
        }
      }

      ensureRows();
    """.replace("__PEOPLE__", people_js)

    page = (
        "<!doctype html>\n"
        "<html lang=\"es\">\n"
        "  <head>\n"
        "    <meta charset=\"utf-8\" />\n"
        "    <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />\n"
        "    <title>Dashboard de Pulsos</title>\n"
        "    <style>\n"
        + css
        + "\n    </style>\n"
        "  </head>\n"
        "  <body>\n"
        "    <div class=\"wrap\">\n"
        "      <div class=\"card\">\n"
        "        <div style=\"display:flex; gap:10px; align-items:center; flex-wrap:wrap;\">\n"
        "          <h2>Tabla de producción</h2>\n"
        "          <span class=\"badge\" id=\"status\">lista</span>\n"
        "        </div>\n"
        "        <div class=\"top\">\n"
        "          <div class=\"hint\">20 personas en orden fijo (P001 a P020). Pulsa el botón para ver pulsos nuevos.</div>\n"
        "          <div class=\"right\">\n"
        "            <button onclick=\"loadOnce()\">Actualizar tabla</button>\n"
        "            <button class=\"subbtn\" onclick=\"clearHighlight()\">Quitar resaltado</button>\n"
        "          </div>\n"
        "        </div>\n"
        "        <table>\n"
        "          <thead><tr><th>Persona</th><th>Última hora (server)</th><th>Conteo</th><th>Tiempo desde 1ra (s)</th></tr></thead>\n"
        "          <tbody id=\"rows\"></tbody>\n"
        "        </table>\n"
        "      </div>\n"
        "    </div>\n"
        "    <script>\n"
        + script
        + "\n    </script>\n"
        "  </body>\n"
        "</html>"
    )

    return HTMLResponse(content=page)
