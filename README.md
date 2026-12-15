TEMPEST DASH
This is code for a personalized Tempest Weather dashboard in Power BI.
It uses python to make API calls and load to AWS.
The first available reading for the station is from Sunday, May 7, 2023, Pacific time.

## How it runs

Three AWS Lambdas move the data through S3 (`data542-lake/tempest/`). Each one's handler is `lambda_function.lambda_handler`, so its script is uploaded as `lambda_function.py`.

| Lambda | Source file | When it runs | What it does |
| --- | --- | --- | --- |
| `tempest_historical_loader` | `tempest_historical_load_lambda.py` | 12:15 AM Pacific | Saves new API readings as raw CSV files, in requests of 24 hours or less. |
| `tempest_remove_trailing_commas` | `tempest_remove_trailing_commas_lambda.py` | When a raw file lands | Writes a clean copy without the trailing commas. |
| `tempest_mv_historical_5m` | `tempest_mv_historical_5m.py` | 12:35 AM Pacific | Merges new clean files into one 5-minute CSV, with one row per timestamp. |

The loader saves its place after each file. If a request fails, the run stops with an error and the next run continues from there.

## Packaging the Lambdas

The loader needs the `requests` package, so it is uploaded with its dependencies. Run this from the top of the repo:

```bash
rm -rf build tempest_loader.zip
pip install -r tempest_lambda/requirements.txt -t build --platform manylinux2014_x86_64 --python-version 3.13 --only-binary=:all:
cp tempest_historical_load_lambda.py build/lambda_function.py
(cd build && zip -qr ../tempest_loader.zip .)
rm -rf build
```

The other two need only their own script, for example:

```bash
rm -rf build tempest_mv.zip
mkdir build && cp tempest_mv_historical_5m.py build/lambda_function.py
(cd build && zip -q ../tempest_mv.zip lambda_function.py)
rm -rf build
```

Then upload the zip in the Lambda console with **Upload from > .zip file**.

Do not deploy `tempest_lambda/lambda_function.py`. It is an older loader that skips failed requests and uses the old S3 paths.
