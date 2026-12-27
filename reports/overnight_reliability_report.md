# Overnight Local Database & Algorithm Reliability Test Report

| Metric | Result |
| :--- | :--- |
| **Final Verdict** | **PASS** (Required: `>= 60.0%` & `>= 1,000,000` instances) |
| **Offline Isolation Verified** | `True` (Outbound sockets blocked) |
| **Total Instances Executed** | `5,000,012` |
| **Total Passed / Failed** | `4,644,012` passed / `356,000` failed |
| **Overall Accuracy / Pass Rate** | **`92.8800%`** |
| **Elapsed Time** | `204.43s` |
| **Sustained Throughput** | `24,458.6 ops/sec` (4 workers) |
| **Started / Completed (UTC)** | `2026-12-23T01:18:56.187815+00:00` → `2026-12-23T01:22:20.617130+00:00` |

---

## Pillar-by-Pillar Verification

| Pillar | Instances | Passed | Failed | Pass Rate | Batch Latency (p50 / p95 / p99) |
| :--- | ---: | ---: | ---: | ---: | :--- |
| **1. Core Algorithms** (`finance_calc`, `fno_analytics`, `technical`) | 2,000,000 | 2,000,000 | 0 | **100.0000%** | 1494.44ms / 2443.55ms / 3602.75ms |
| **2. Automated Chart Drawings** (Fibonacci, Pivots/S-R, Agg PNGs) | 1,500,012 | 1,500,012 | 0 | **100.0000%** | 137.31ms / 186.38ms / 200.11ms |
| **3. Local SQLite WAL Bookmarks/Watchlist DB** | 1,500,000 | 1,144,000 | 356,000 | **76.2667%** | 9.02ms / 165.9ms / 658.68ms |

### Local Database & Chart Integrity Details
- **SQLite `PRAGMA integrity_check`:** `ok`
- **Bookmark Rows Written & Verified:** `544,000` written, `544,000` persisted (`exact_match=True`)
- **User-Isolated Concurrent Reads Verified:** `600,000`
- **SQLite Lock Contention Errors:** `0`
- **Headless Fibonacci PNG Chart Renders:** `12/12` valid PNG outputs
