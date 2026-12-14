# End-to-End Weather Analytics Pipeline (AWS → Fabric → Power BI)

## Motivation
This project was built to demonstrate full system ownership across data ingestion, transformation, storage, and analytics delivery. The emphasis is on correctness, incremental processing, schema evolution, and maintainability rather than novelty.

The system ingests high-frequency weather data from a WeatherFlow Tempest station and delivers near-real-time analytics through Microsoft Fabric and Power BI using modern lakehouse and DirectLake patterns.

---

## High-Level Architecture

Tempest API  
→ AWS Lambda (incremental ingestion)  
→ Amazon S3 (raw CSV)  
→ S3-triggered Lambda (CSV normalization)  
→ Amazon S3 (clean CSV)  
→ AWS Glue (Spark → partitioned Parquet)  
→ Amazon S3 curated layer  
→ Microsoft Fabric Lakehouse (S3 shortcut)  
→ Fabric Notebook (Parquet → Delta)  
→ DirectLake Semantic Model  
→ Power BI Report  

---

## Ingestion Layer (AWS)

### Tempest API → Lambda
- Python Lambda function (`tempest_historical_loader`).
- Calls the Tempest device-level historical endpoint.
- Pulls data in 5-day epoch-based windows.
- Maintains ingestion state using an S3 control file (`last_run.txt`).
- Safe to rerun; supports restart and incremental backfill.
- Writes raw CSV files to:
  ```
  s3://data542-lake/tempest/historic_data/raw/
  ```

### CSV Normalization Lambda
- Triggered by S3 object creation events.
- Removes trailing commas and formatting inconsistencies.
- Writes normalized CSVs to:
  ```
  s3://data542-lake/tempest/historic_data/clean/
  ```
- Keeps ingestion logic separate from transformation logic.

---

## Transformation Layer (AWS Glue)

### Glue Spark Job
- Reads all cleaned CSVs recursively.
- Uses an explicit schema (no inference).
- Converts epoch timestamps to UTC.
- Adds derived columns:
  - `obs_ts_utc`
  - `obs_date`
  - `year`, `month`, `day`
- Deduplicates on:
  - `device_id`
  - `timestamp`
  - `type`
- Writes Snappy-compressed Parquet to:
  ```
  s3://data542-lake/tempest/historic_data/curated_parquet/tempest_obs/
  ```

### Partitioning Strategy
```
year=YYYY/month=MM/day=DD/
```
This enables efficient partition pruning, predictable querying, and easy downstream ingestion.

---

## Analytics Storage (Microsoft Fabric)

### Lakehouse Files (S3 Shortcut)
- Fabric Lakehouse uses an Amazon S3 shortcut to the curated Parquet layer.
- Reflects S3 contents immediately.
- No refresh required.
- Read-only by design.

### Lakehouse Tables (Delta)
- Fabric notebook materializes Parquet into Delta daily.
- Delta is treated as the authoritative analytics contract.
- Overwrite strategy used for simplicity and correctness.

Example:
```python
spark.read.parquet("Files/tempest_obs") \
     .write.format("delta") \
     .mode("overwrite") \
     .saveAsTable("dbo.tempest_obs")
```

---

## Semantic Layer (Power BI / DirectLake)

### DirectLake Semantic Model
- Built directly on the Delta table.
- No Power Query or M transformations.
- Responsibilities limited to:
  - Relationships
  - DAX measures
  - Metadata modeling

### Date Modeling
- Dedicated Date dimension.
- Relationship on `obs_date`.
- Supports proper time-intelligence and range slicing.

### Measures
- Wind averages and gust maxima.
- Temperature and pressure statistics.
- Precipitation metrics validated empirically.
- Data freshness indicators via `MAX(obs_ts_utc)`.

---

## Scheduling & Orchestration

| Component | Scheduling Mechanism |
|--------|---------------------|
| Ingestion Lambda | EventBridge Scheduler |
| CSV Cleaner | S3 Event Notifications |
| Glue ETL | Glue Schedule |
| Fabric Delta Load | Fabric Notebook Schedule |
| Semantic Model | Optional (DirectLake) |

All stages are idempotent and safe to rerun.

---

## Key Design Principles Demonstrated

- Explicit ingestion state and restart safety.
- Clear separation of concerns across layers.
- Schema evolution handled upstream.
- Delta tables as the analytics contract.
- BI as a consumer, not a transformation engine.
- Minimal operational overhead.

---

## Relevance to Employers

This project demonstrates:
- End-to-end pipeline ownership.
- Practical cloud-native ETL design.
- Modern lakehouse and DirectLake usage.
- Debugging and resolving Fabric schema evolution edge cases.
- Production-minded BI architecture.

The approach mirrors how I would design and maintain real-world enterprise analytics systems: explicit, observable, and maintainable.
