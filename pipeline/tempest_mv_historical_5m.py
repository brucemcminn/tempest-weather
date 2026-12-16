import os
import re
import csv
import boto3
import tempfile
import botocore
from datetime import datetime, timezone

s3 = boto3.client("s3")

CLEAN_PREFIX = "tempest/historic_data/clean/"
MV_KEY = "tempest/historic_data/mv/obs_5m_historical.csv"
MV_CTRL_KEY = "tempest/control/mv_5m_last_end_epoch.txt"

# Expect keys like: tempest/historic_data/clean/obs_<start>_<end>.csv
KEY_RE = re.compile(r"^tempest/historic_data/clean/obs_(\d+)_(\d+)\.csv$")

OUT_HEADER = [
    "device_id","type","bucket_step_minutes","timestamp",
    "wind_lull","wind_avg","wind_gust","wind_dir","wind_interval",
    "pressure","temperature","humidity","lux","uv","solar_radiation",
    "precip","precip_type","strike_distance","strike_count","battery",
    "report_interval","local_daily_precip","precip_final","local_daily_precip_final","precip_analysis_type"
]

AVG_FIELDS = ["wind_lull","wind_avg","pressure","temperature","humidity","lux","uv","solar_radiation","battery","wind_interval","report_interval"]
SUM_FIELDS = ["precip", "precip_final", "strike_count"]
MAX_FIELDS = ["wind_gust"]
LAST_FIELDS = ["wind_dir", "precip_type", "strike_distance", "precip_analysis_type",
               "local_daily_precip", "local_daily_precip_final"]

def _read_mv_ctrl(bucket: str) -> int:
    try:
        obj = s3.get_object(Bucket=bucket, Key=MV_CTRL_KEY)
        s = obj["Body"].read().decode("utf-8").strip()
        return int(s) if s else 0
    except botocore.exceptions.ClientError as e:
        code = e.response.get("Error", {}).get("Code", "")
        if code in ("NoSuchKey","404"):
            return 0
        raise

def _write_mv_ctrl(bucket: str, end_epoch: int) -> None:
    s3.put_object(Bucket=bucket, Key=MV_CTRL_KEY, Body=str(end_epoch))

def _list_new_clean_keys(bucket: str, last_end_epoch: int):
    out = []
    paginator = s3.get_paginator("list_objects_v2")

    for page in paginator.paginate(Bucket=bucket, Prefix=CLEAN_PREFIX):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            m = KEY_RE.match(key)
            if not m:
                continue

            start_epoch = int(m.group(1))
            end_epoch = int(m.group(2))

            if (start_epoch >= last_end_epoch) and (end_epoch > last_end_epoch):
                out.append((key, start_epoch, end_epoch))

    out.sort(key=lambda t: (t[1], t[2]))
    return out

def _download_to_tmp(bucket: str, key: str) -> str:
    tmp = tempfile.NamedTemporaryFile(delete=False)
    tmp.close()
    s3.download_file(bucket, key, tmp.name)
    return tmp.name

def _object_exists(bucket: str, key: str) -> bool:
    try:
        s3.head_object(Bucket=bucket, Key=key)
        return True
    except Exception:
        return False

def _bucket_5m(ts: int) -> int:
    return (ts // 300) * 300

def _to_float(x: str) -> float:
    if not x:
        return 0.0
    try:
        return float(x)
    except Exception:
        return 0.0
def _has_value(x): return x is not None and x.strip().lower() not in ("", "null", "none", "nan")
def _to_int(x: str) -> int:
    if not x:
        return 0
    try:
        return int(float(x))
    except Exception:
        return 0

def _aggregate_clean_file_to_5m_rows(path: str):
    out_rows = []

    with open(path, newline="") as f:
        reader = csv.DictReader(f)

        cur_bucket_ts = None
        acc = None

        def flush():
            nonlocal acc, cur_bucket_ts
            if acc is None:
                return

            device_id = acc["device_id"]
            row_type = acc["type"]

            def avg(field):
                s, c = acc["avg_sums"][field], acc["avg_counts"][field]
                return (s / c) if c else None

            out = {
                "device_id": device_id,
                "type": row_type,
                "bucket_step_minutes": "5",
                "timestamp": str(cur_bucket_ts),
            }

            for fld in AVG_FIELDS:
                out[fld] = str(round(avg(fld), 4)) if avg(fld) is not None else ""

            for fld in SUM_FIELDS:
                out[fld] = str(acc["sum_vals"][fld])

            for fld in MAX_FIELDS:
                out[fld] = str(acc["max_vals"][fld]) if acc["max_vals"][fld] is not None else ""

            for fld in LAST_FIELDS:
                out[fld] = acc["last_vals"].get(fld, "")

            for k in OUT_HEADER:
                out.setdefault(k, "0")

            out_rows.append([out[h] for h in OUT_HEADER])

            acc = None
            cur_bucket_ts = None

        for r in reader:
            ts = _to_int(r.get("timestamp"))
            bts = _bucket_5m(ts)

            if cur_bucket_ts is None:
                cur_bucket_ts = bts
                acc = {
                    "device_id": r.get("device_id",""),
                    "type": r.get("type","obs_st"),
                    "avg_sums": {f: 0.0 for f in AVG_FIELDS},
                    "avg_counts": {f: 0 for f in AVG_FIELDS},
                    "sum_vals": {f: 0.0 for f in SUM_FIELDS},
                    "max_vals": {f: None for f in MAX_FIELDS},
                    "last_vals": {},
                }

            if bts != cur_bucket_ts:
                flush()
                cur_bucket_ts = bts
                acc = {
                    "device_id": r.get("device_id",""),
                    "type": r.get("type","obs_st"),
                    "avg_sums": {f: 0.0 for f in AVG_FIELDS},
                    "avg_counts": {f: 0 for f in AVG_FIELDS},
                    "sum_vals": {f: 0.0 for f in SUM_FIELDS},
                    "max_vals": {f: None for f in MAX_FIELDS},
                    "last_vals": {},
                }

            for fld in AVG_FIELDS:
                v = _to_float(r.get(fld))
                acc["avg_sums"][fld] += v
                acc["avg_counts"][fld] += 1 if _has_value(r.get(fld)) else 0

            for fld in SUM_FIELDS:
                acc["sum_vals"][fld] += _to_float(r.get(fld))

            for fld in MAX_FIELDS:
                v = _to_float(r.get(fld))
                if _has_value(r.get(fld)) and (acc["max_vals"][fld] is None or v > acc["max_vals"][fld]):
                    acc["max_vals"][fld] = v

            for fld in LAST_FIELDS:
                val = r.get(fld, "")
                if _has_value(val):
                    acc["last_vals"][fld] = val

        flush()

    return out_rows

def _row_key(line: str):
    """device_id and timestamp, which together identify a 5-minute row."""
    fields = line.split(",", 4)
    return fields[0], fields[3]

def _read_mv_rows(path: str) -> dict:
    """Existing rows by key. If a key repeats, the later row wins."""
    rows = {}
    with open(path) as f:
        header = f.readline().strip()
        if header != ",".join(OUT_HEADER):
            raise ValueError(f"Unexpected header in {MV_KEY}")
        for line in f:
            line = line.strip()
            if line:
                rows[_row_key(line)] = line
    return rows

def lambda_handler(event, context):

    bucket = os.getenv("S3_BUCKET")
    if not bucket:
        raise ValueError("Missing env var: S3_BUCKET")

    rebuild = os.getenv("REBUILD","").lower() == "true"

    if rebuild:
        last_end = 0
    else:
        last_end = _read_mv_ctrl(bucket)

    new_keys = _list_new_clean_keys(bucket, last_end)

    print(f"MV run | rebuild={rebuild} last_end={last_end} new_files={len(new_keys)}")

    if not new_keys:
        return {"statusCode":200,"body":f"No new files after {last_end}"}

    # Rows are keyed by timestamp, so a repeat replaces the earlier row instead of adding
    # a second one. That also makes it safe to run again after a failure.
    mv_rows = {}
    if (not rebuild) and _object_exists(bucket, MV_KEY):
        mv_rows = _read_mv_rows(_download_to_tmp(bucket, MV_KEY))

    max_end_seen = last_end

    for key,start_epoch,end_epoch in new_keys:

        print(f"Processing {key}")

        local = _download_to_tmp(bucket,key)

        for r in _aggregate_clean_file_to_5m_rows(local):
            line = ",".join(r)
            mv_rows[_row_key(line)] = line

        if end_epoch > max_end_seen:
            max_end_seen = end_epoch

    with tempfile.NamedTemporaryFile(mode="w", delete=False) as out_f:
        mv_path = out_f.name
        out_f.write(",".join(OUT_HEADER) + "\n")
        for line in mv_rows.values():
            out_f.write(line + "\n")

    s3.upload_file(
        mv_path,
        bucket,
        MV_KEY,
        ExtraArgs={"ContentType":"text/csv","CacheControl":"max-age=60"}
    )

    _write_mv_ctrl(bucket,max_end_seen)

    return {
        "statusCode":200,
        "body":f"MV updated → s3://{bucket}/{MV_KEY} | files={len(new_keys)} | last_end={max_end_seen}"
    }