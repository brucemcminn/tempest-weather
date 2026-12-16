Tempest Weather Data Pipeline & Analytics (AWS + Microsoft Fabric)
Overview
Designed and implemented a production-style, end-to-end data pipeline for high-frequency weather data from a WeatherFlow Tempest station. The system performs incremental ingestion, data normalization, Parquet optimization, and analytics delivery using AWS and Microsoft Fabric with minimal operational overhead.
Core Capabilities
Incremental historical and daily ingestion with restart safety
Clean data layering (raw → clean → curated → analytics)
Partitioned Parquet optimized for analytical access
DirectLake semantic model for near-real-time reporting
Fully scheduled, hands-off operation
Architecture (high level)
Tempest API
  → AWS Lambda (historical loader, incremental state)
  → S3 (raw CSV)
  → S3-triggered Lambda (CSV normalization)
  → S3 (clean CSV)
  → AWS Glue (Spark → partitioned Parquet)
  → S3 curated layer
  → Fabric Lakehouse (S3 shortcut)
  → Fabric Notebook (Delta materialization)
  → DirectLake Semantic Model
  → Power BI Report
Key Design Decisions
Stateful ingestion using S3 control files (last_run.txt) to ensure idempotency.
Glue used only where Spark adds value (schema enforcement, partitioning, deduplication).
Partition projection and date partitioning to minimize scan cost and simplify querying.
Delta tables as the contract between data engineering and BI.
DirectLake chosen to avoid dataset imports and refresh bottlenecks.
Operational Characteristics
Fully scheduled via EventBridge, Glue schedules, and Fabric notebook scheduling.
Safe to rerun at every stage (no duplicate data).
Clear separation between ingestion, transformation, and analytics layers.
Easily extensible to additional sensors or metrics.
Intended Use
Demonstrates system ownership across ingestion, ETL, cloud storage, analytics, and BI.
Representative of how I approach production BI pipelines: explicit state, predictable behavior, and minimal magic.