import os
import time
import boto3
import requests

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

# === CONFIG ===
LAST_RUN_KEY = "tempest/control/last_run.txt"
RAW_PREFIX = "tempest/historic_data/raw/"
# The API returns 1-minute readings for requests up to 24 hours and 5-minute readings
# beyond that, so a 25-hour day (the end of daylight saving) needs two requests.
CHUNK_HOURS = 24
THROTTLE_SECONDS = 2

PACIFIC = ZoneInfo("America/Los_Angeles")

s3 = boto3.client("s3")

def _read_last_run(bucket: str) -> datetime:
    try:
        obj = s3.get_object(Bucket=bucket, Key=LAST_RUN_KEY)
        last_run_str = obj["Body"].read().decode("utf-8").strip()
        return datetime.fromisoformat(last_run_str)
    except s3.exceptions.NoSuchKey:
        return datetime(2023, 5, 1, tzinfo=timezone.utc)

def _write_last_run(bucket: str, dt: datetime) -> None:
    s3.put_object(Bucket=bucket, Key=LAST_RUN_KEY, Body=dt.isoformat())

def _midnight_local_cutoff_utc() -> datetime:
    # "midnight local at start of today" (so data is through last night)
    now_local = datetime.now(PACIFIC)
    midnight_local = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight_local.astimezone(timezone.utc)

def lambda_handler(event, context):
    api_key = os.getenv("API_KEY")
    device_id = os.getenv("DEVICE_ID")
    bucket = os.getenv("S3_BUCKET")

    if not api_key or not device_id or not bucket:
        raise ValueError("Missing one of required env vars: API_KEY, DEVICE_ID, S3_BUCKET")

    start_date = _read_last_run(bucket)
    end_date = _midnight_local_cutoff_utc()

    if start_date >= end_date:
        return {"statusCode": 200, "body": f"No work. start_date={start_date} end_date={end_date}"}

    chunk_duration = timedelta(hours=CHUNK_HOURS)
    current_start = start_date
    chunk = 1

    while current_start < end_date:
        current_end = min(current_start + chunk_duration, end_date)
        start_epoch = int(current_start.timestamp())
        end_epoch = int(current_end.timestamp())

        url = (
            f"https://swd.weatherflow.com/swd/rest/observations/device/{device_id}"
            # The API includes the reading at time_end, which belongs to the next file.
            f"?time_start={start_epoch}&time_end={end_epoch - 1}&format=csv&api_key={api_key}"
        )

        try:
            resp = requests.get(url, timeout=60)
        except requests.RequestException as e:
            # The original message contains the URL, and the URL contains the API key.
            raise RuntimeError(f"Tempest request failed: {type(e).__name__}") from None

        if resp.status_code == 200 and resp.text:
            key = f"{RAW_PREFIX}obs_{start_epoch}_{end_epoch}.csv"
            s3.put_object(
                Bucket=bucket,
                Key=key,
                Body=resp.text,
                ContentType="text/csv",
            )
            print(f"Chunk {chunk} uploaded: s3://{bucket}/{key}")
        else:
            # Fail fast—don’t advance control file
            msg = f"Tempest fetch failed: {resp.status_code} {resp.text[:300]}"
            raise RuntimeError(msg)

        # Advance after each file lands, so a failed catch-up run resumes where it stopped.
        _write_last_run(bucket, current_end)

        current_start = current_end
        chunk += 1
        time.sleep(THROTTLE_SECONDS)

    return {"statusCode": 200, "body": f"Updated {LAST_RUN_KEY} to {end_date.isoformat()}"}