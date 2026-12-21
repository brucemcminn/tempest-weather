"""Save NOAA's daily readings for Bellingham Airport to S3.

Each run replaces the whole file, because NOAA adds days late and can correct old ones.
NOAA's data service needs no key or token. Standard library and boto3 only.
"""
import csv
import io
import os
import urllib.parse
import urllib.request
from datetime import date, datetime
from zoneinfo import ZoneInfo

import boto3

URL = "https://www.ncei.noaa.gov/access/services/data/v1"
STATION = "USW00024217"              # Bellingham International Airport
FIRST_DAY = date(2023, 5, 1)         # the month the Tempest station started
READINGS = ["TMAX", "TMIN", "AWND", "PRCP", "WSF2"]
KEY = "tempest/noaa/bellingham_airport_daily.csv"
PACIFIC = ZoneInfo("America/Los_Angeles")

s3 = boto3.client("s3")


def _fetch(end: date) -> str:
    query = urllib.parse.urlencode({
        "dataset": "daily-summaries",
        "stations": STATION,
        "startDate": FIRST_DAY.isoformat(),
        "endDate": end.isoformat(),
        "dataTypes": ",".join(READINGS),
        "units": "standard",
        "format": "csv",
    })
    with urllib.request.urlopen(f"{URL}?{query}", timeout=60) as response:
        return response.read().decode("utf-8")


def _check(text: str) -> list[str]:
    """Return the days in the file, or raise if it isn't what we asked for."""
    reader = csv.DictReader(io.StringIO(text))
    missing = {"STATION", "DATE", *READINGS} - set(reader.fieldnames or [])
    if missing:
        raise RuntimeError(f"NOAA's reply is missing columns: {', '.join(sorted(missing))}")
    rows = list(reader)
    days = [row["DATE"] for row in rows]
    if not days or days[0] != FIRST_DAY.isoformat():
        raise RuntimeError("NOAA's reply does not start on the first day")
    if len(set(days)) != len(days) or {row["STATION"] for row in rows} != {STATION}:
        raise RuntimeError("NOAA's reply has repeated days or another station")
    return days


def _saved_days(bucket: str) -> int:
    try:
        text = s3.get_object(Bucket=bucket, Key=KEY)["Body"].read().decode("utf-8")
    except s3.exceptions.NoSuchKey:
        return 0
    return len(list(csv.DictReader(io.StringIO(text))))


def lambda_handler(event, context):
    bucket = os.environ["S3_BUCKET"]
    text = _fetch(datetime.now(PACIFIC).date())
    days = _check(text)
    # A shorter history means a partial reply, so keep the file we have.
    saved = _saved_days(bucket)
    if len(days) < saved:
        raise RuntimeError(f"NOAA returned {len(days)} days, but {saved} are already saved")
    s3.put_object(Bucket=bucket, Key=KEY, Body=text.encode("utf-8"), ContentType="text/csv")
    return {"statusCode": 200, "body": f"Saved {len(days)} days, through {days[-1]}"}
