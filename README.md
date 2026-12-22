# Tempest Weather Dashboard

Code for the Tempest Weather Dashboard on data542.com. Readings from a WeatherFlow Tempest station near Bellingham, Washington, are loaded into S3 every night and rolled up to 5-minute rows. A Power BI report reads them and shows them next to NOAA readings from the Bellingham airport.

The first available reading for the station is from Sunday, May 7, 2023, Pacific time.

- Site: https://data542.com

## How it runs

Three AWS Lambdas move the data through S3 (`data542-lake/tempest/`). Each one's handler is `lambda_function.lambda_handler`, so its script is uploaded as `lambda_function.py`.

| Lambda | Source file | When it runs | What it does |
| --- | --- | --- | --- |
| `tempest_historical_loader` | `pipeline/tempest_historical_load_lambda.py` | 12:15 AM Pacific | Saves new API readings as raw CSV files, in requests of 24 hours or less. |
| `tempest_remove_trailing_commas` | `pipeline/tempest_remove_trailing_commas_lambda.py` | When a raw file lands | Writes a clean copy without the trailing commas. |
| `tempest_mv_historical_5m` | `pipeline/tempest_mv_historical_5m.py` | 12:35 AM Pacific | Merges new clean files into one 5-minute CSV, with one row per timestamp. |

The Tempest loader saves its place after each file. If a request fails, the run stops with an error and the next run continues from there.

### NOAA readings

A fourth Lambda, `tempest_noaa_daily_loader` (`pipeline/noaa_daily_load_lambda.py`), saves NOAA's daily readings for Bellingham Airport to `tempest/noaa/bellingham_airport_daily.csv`. The [data542 MCP server](https://github.com/brucemcminn/data542-mcp) reads that file. The Power BI report gets its NOAA readings straight from NOAA instead.

NOAA posts each day's readings a week or two late and can correct old ones, so every run replaces the whole file. If the reply looks incomplete, the run stops with an error and the old file stays.

To set it up:

1. In the Lambda console, create a Python 3.15 function named `tempest_noaa_daily_loader`, and let the console create its role.
2. Add an inline policy to that role:

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {"Effect": "Allow", "Action": "s3:ListBucket", "Resource": "arn:aws:s3:::data542-lake"},
       {"Effect": "Allow", "Action": ["s3:GetObject", "s3:PutObject"], "Resource": "arn:aws:s3:::data542-lake/tempest/noaa/*"}
     ]
   }
   ```

   Without the list permission, the first run fails because S3 reports a missing file as access denied.
3. Set the timeout to 5 minutes, because NOAA can take a minute or more to answer from AWS, and the environment variable `S3_BUCKET` to `data542-lake`. NOAA's service needs no token.
4. Upload the code, run it once, and check that it reports the number of days saved.
5. Schedule it nightly at 12:45 AM Pacific in EventBridge Scheduler.

## Folders

| Folder | What's in it |
| --- | --- |
| `pipeline/` | The Lambda scripts, and `requirements.txt` for the Tempest loader. |
| `powerbi/` | The report's Power Query M code. The .pbix file is not in the repo. |
| `docs/` | A wireframe of the dashboard, and two write-ups of an earlier design that used AWS Glue, Parquet, and Microsoft Fabric. The current pipeline does not use that design. |

## Packaging the Lambdas

The Tempest loader needs the `requests` package, so it is uploaded with its dependencies. Run this from the top of the repo:

```bash
rm -rf build tempest_loader.zip
pip install -r pipeline/requirements.txt -t build --platform manylinux2014_x86_64 --python-version 3.13 --only-binary=:all:
cp pipeline/tempest_historical_load_lambda.py build/lambda_function.py
(cd build && zip -qr ../tempest_loader.zip .)
rm -rf build
```

The others need only their own script, for example:

```bash
rm -rf build tempest_mv.zip
mkdir build && cp pipeline/tempest_mv_historical_5m.py build/lambda_function.py
(cd build && zip -q ../tempest_mv.zip lambda_function.py)
rm -rf build
```

Then upload the zip in the Lambda console with **Upload from > .zip file**.
