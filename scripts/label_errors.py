"""Label each collected bug with the kind of error text its report contains.

Usage: python3 scripts/label_errors.py

Bugs with error text can be used as test questions: their error is what a user
would paste. Bugs without it are still useful as search results.
"""
import re

from scripts.check_quality import has_traceback

# A Python exception on its own line, e.g. "KeyError: 'x'" or
# "airflow.exceptions.AirflowException: Waiter error".
EXCEPTION_LINE = re.compile(r'^[ \t>]*(?:[A-Za-z_]\w*\.)*[A-Z]\w*(?:Error|Exception)(?::\s*\S|$)', re.M)

# An error line from an Airflow log, e.g. "{scheduler.py:42} ERROR - ..." or "[error    ] ...".
# Upper case only, so words like "--error-file" are not counted.
LOG_ERROR_LINE = re.compile(r'\}\s+(?:ERROR|CRITICAL)\s+-|\[(?:error|ERROR|CRITICAL)\s*\]|\bERROR\s+-\s')


def error_kind(text):
    """Return 'traceback', 'exception', 'log' or None, checking the richest kind first."""
    text = text or ''
    if has_traceback(text):
        return 'traceback'
    if EXCEPTION_LINE.search(text):
        return 'exception'
    if LOG_ERROR_LINE.search(text):
        return 'log'
    return None
