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

The loader saves its place after each file. If a request fails, the run stops with an error and the next run continues from there.

## Folders

| Folder | What's in it |
| --- | --- |
| `pipeline/` | The three Lambda scripts, and `requirements.txt` for the loader. |
| `powerbi/` | The report's Power Query M code. The .pbix file is not in the repo. |
| `docs/` | A wireframe of the dashboard, and two write-ups of an earlier design that used AWS Glue, Parquet, and Microsoft Fabric. The current pipeline does not use that design. |

## Packaging the Lambdas

The loader needs the `requests` package, so it is uploaded with its dependencies. Run this from the top of the repo:

```bash
rm -rf build tempest_loader.zip
pip install -r pipeline/requirements.txt -t build --platform manylinux2014_x86_64 --python-version 3.13 --only-binary=:all:
cp pipeline/tempest_historical_load_lambda.py build/lambda_function.py
(cd build && zip -qr ../tempest_loader.zip .)
rm -rf build
```

The other two need only their own script, for example:

```bash
rm -rf build tempest_mv.zip
mkdir build && cp pipeline/tempest_mv_historical_5m.py build/lambda_function.py
(cd build && zip -q ../tempest_mv.zip lambda_function.py)
rm -rf build
```

Then upload the zip in the Lambda console with **Upload from > .zip file**.
