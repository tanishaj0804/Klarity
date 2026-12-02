## What and why

Closes Sprint 2. The first merge (#32) carried the Silver code, but the Bronze naming and MySQL quoting
fix, the evidence files and the cost log were still on `feature/klarity-updates`. This PR brings them to `main`.

- dbt: Bronze schema names fixed, MySQL source quoted (Silver builds, 60 of 60 steps pass)
- Evidence for S2-01 to S2-08 under `docs/evidence/`, cost log started
- Snowflake setup script and EC2 compose updates

Closes #21, closes #22, closes #23, closes #24, closes #25, closes #26, closes #28, closes #31

Still open on purpose: #27 (until firewall proof is saved), #29 (carried to Sprint 3, S3-09), #30 (schema drift, cut).

## Checklist

- [x] Acceptance criteria met and demonstrated
- [x] Safe to re-run
- [x] Tests or checks pass
- [x] Docs updated
- [x] No secrets or hard-coded paths
