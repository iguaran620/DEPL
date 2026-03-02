import os
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from pymongo import ASCENDING, DESCENDING, MongoClient

load_dotenv()

MONGODB_URI = os.environ.get("MONGODB_URI")
MONGODB_DB = os.environ.get("MONGODB_DB", "pulse_sim")
MONGODB_COLLECTION = os.environ.get("MONGODB_COLLECTION", "pulses")

_client: Optional[MongoClient] = None


def _get_client() -> MongoClient:
    global _client
    if _client is None:
        if not MONGODB_URI:
            raise RuntimeError("MONGODB_URI is not set")
        _client = MongoClient(MONGODB_URI)
    return _client


def _col():
    client = _get_client()
    return client[MONGODB_DB][MONGODB_COLLECTION]


def init_db() -> None:
    col = _col()
    col.create_index([("node_id", ASCENDING), ("server_time_iso", DESCENDING)])
    col.create_index([("person_id", ASCENDING), ("work_date", ASCENDING), ("pulse_count", DESCENDING)])
    col.create_index([("station_id", ASCENDING), ("work_date", ASCENDING), ("server_time_iso", DESCENDING)])


def insert_pulse(
    *,
    node_id: str,
    reference: str,
    server_time_iso: str,
    payload_json: Optional[str],
    person_id: Optional[str],
    station_id: Optional[str],
    work_date: Optional[str],
    pulse_count: Optional[int],
    first_pulse_time_iso: Optional[str],
    elapsed_seconds: Optional[int],
) -> str:
    col = _col()
    doc: Dict[str, Any] = {
        "node_id": node_id,
        "reference": reference,
        "server_time_iso": server_time_iso,
        "payload_json": payload_json,
        "person_id": person_id,
        "station_id": station_id,
        "work_date": work_date,
        "pulse_count": pulse_count,
        "first_pulse_time_iso": first_pulse_time_iso,
        "elapsed_seconds": elapsed_seconds,
    }
    res = col.insert_one(doc)
    return str(res.inserted_id)


def get_last_pulse_for_day(*, person_id: str, work_date: str) -> Optional[Dict[str, Any]]:
    col = _col()
    doc = col.find_one(
        {"person_id": person_id, "work_date": work_date, "pulse_count": {"$ne": None}},
        projection={"_id": 0, "pulse_count": 1, "first_pulse_time_iso": 1},
        sort=[("pulse_count", DESCENDING)],
    )
    return dict(doc) if doc else None


def get_person_day_status(*, person_id: str, work_date: str) -> Optional[Dict[str, Any]]:
    col = _col()
    doc = col.find_one(
        {"person_id": person_id, "work_date": work_date, "pulse_count": {"$ne": None}},
        projection={"_id": 0, "server_time_iso": 1, "pulse_count": 1, "elapsed_seconds": 1},
        sort=[("pulse_count", DESCENDING)],
    )
    return dict(doc) if doc else None


def list_pulses(
    *,
    limit: int = 100,
    node_id: Optional[str] = None,
    person_id: Optional[str] = None,
    station_id: Optional[str] = None,
    work_date: Optional[str] = None,
) -> List[Dict[str, Any]]:
    limit = max(1, min(int(limit), 1000))
    col = _col()

    q: Dict[str, Any] = {}
    if node_id:
        q["node_id"] = node_id
    if person_id:
        q["person_id"] = person_id
    if station_id:
        q["station_id"] = station_id
    if work_date:
        q["work_date"] = work_date

    docs = list(col.find(q).sort("server_time_iso", DESCENDING).limit(limit))
    out: List[Dict[str, Any]] = []
    for d in docs:
        d = dict(d)
        d["id"] = str(d.pop("_id"))
        out.append(d)
    return out
