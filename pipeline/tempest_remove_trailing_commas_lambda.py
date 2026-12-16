import boto3
import tempfile

s3 = boto3.client("s3")

LATEST_KEY = "tempest/historic_data/clean/latest.csv"

def lambda_handler(event, context):
    # Parse the event (single record)
    rec = event["Records"][0]
    source_bucket = rec["s3"]["bucket"]["name"]
    source_key = rec["s3"]["object"]["key"]

    # Safety: only process raw CSVs
    if not source_key.startswith("tempest/historic_data/raw/") or not source_key.endswith(".csv"):
        return {"statusCode": 200, "body": f"Skipped key: {source_key}"}

    target_bucket = source_bucket
    target_key = source_key.replace("tempest/historic_data/raw/", "tempest/historic_data/clean/", 1)

    with tempfile.NamedTemporaryFile() as tmp_in, tempfile.NamedTemporaryFile() as tmp_out:
        s3.download_file(source_bucket, source_key, tmp_in.name)

        with open(tmp_in.name, "r") as infile, open(tmp_out.name, "w") as outfile:
            for line in infile:
                # strip trailing newline + trailing commas, then restore newline
                outfile.write(line.rstrip().rstrip(",") + "\n")

        extra = {"ContentType": "text/csv", "CacheControl": "max-age=60"}

        # Upload cleaned chunk
        s3.upload_file(tmp_out.name, target_bucket, target_key, ExtraArgs=extra)

        # Overwrite stable latest.csv (for quick tests / current snapshot)
        s3.upload_file(tmp_out.name, target_bucket, LATEST_KEY, ExtraArgs=extra)

    return {
        "statusCode": 200,
        "body": f"Cleaned: s3://{target_bucket}/{target_key} | Latest: s3://{target_bucket}/{LATEST_KEY}",
    }