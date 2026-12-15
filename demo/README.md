---
title: Airflow Failure Assistant
colorFrom: green
colorTo: gray
sdk: static
app_file: index.html
short_description: Find similar fixed Airflow bugs and the files to check
---

Paste an Apache Airflow error and get similar bugs that were already fixed,
plus the files to check first.

- It searches 3,352 Airflow bugs fixed by a merged pull request, up to
  8 December 2026.
- The model is all-MiniLM-L6-v2, fine-tuned on pairs of related Airflow bugs.
- It runs fully in the browser, so pasted text is not sent anywhere.
- On 651 bugs from 2026, a file the real fix changed was among the 10 suggested
  files 56% of the time, so treat the answer as a place to start.

Code, method and test results:
https://github.com/Subham-KRLX/airflow-failure-assistant
