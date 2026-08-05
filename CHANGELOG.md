# Changelog

## 1.1.0 - 2026-08-05

### Added

- Canonical Decision Receipt digest and verification endpoint
- Decision input binding, reproducible demo receipt and artifact validation
- Cutoff-safe quantile forecasting, calibration diagnostics, ablations and claim ledger
- Immutable ingestion snapshot manifests and normalized data configuration
- English, Hindi and Kannada UI modes
- Seven-step receipt-backed Judge Mode with full controls and reduced-motion steps
- Distinct liveness and dependency readiness probes
- Central validated production configuration
- One hundred-run reliability and local performance reports
- Real Chromium five-viewport smoke test and eight deterministic screenshots
- Judge submission documents, social card, diagrams and validation script

### Changed

- Upgraded FastAPI to 0.139.2 and pinned Starlette 1.3.1 after dependency audit
- Expanded verification from 11 to 15 gates and tests from 27 baseline tests to 68
- Hardened Docker runtime as non-root with persistent `/data` and platform `PORT`
- Expanded CI to install Chromium, preserve screenshots and build the container
- Reworked the mobile receipt, risk comparison and technical evidence surface

### Fixed

- Repository-root import behavior in the verifier
- Unsafe production origin defaults
- Database failure handling and readiness reporting
- Small interactive targets, responsive overflow risk and stale static decision values
- Claim drift, forecast leakage risk and non-deterministic artifact timestamps

### Evidence status

All bundled decision and backtest outputs remain synthetic engineering fixtures and are not historical farmer-impact claims.
