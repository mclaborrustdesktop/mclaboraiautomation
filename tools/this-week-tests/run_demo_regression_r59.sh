#!/bin/bash
# Round 59: every This Week browser suite (current + the older demo suites left out of the last chain) against the isolated demo backend.   run_r58_all.sh <isolated db>
ROOT=/c/Users/Comp-27-User/Documents/MC-Labor-AI-Automation
SP="$(cd "$(dirname "$0")" && pwd)"
DB="$1"; export PYTHONIOENCODING=utf-8
PY=$ROOT/backend/.venv/Scripts/python.exe
cd $ROOT
for n in 13 14 25 26 34 35 36 37; do
  f=tools/this-week-tests/tw_pass${n}_browser.py
  case $n in 14|25|26) A="$DB";; *) A="";; esac
  echo "pass$n $(timeout 1500 $PY $f $A 2>&1 | grep -E 'FAIL|passed|Traceback' | head -3 | tr '\n' ' ' | cut -c1-220)"
done
echo "pass38 $(timeout 1800 $PY tools/this-week-tests/tw_pass38_browser.py 2>&1 | grep -E 'FAIL|passed|Traceback' | head -3 | tr '\n' ' ' | cut -c1-220)"
echo "pass39 $(timeout 1800 $PY tools/this-week-tests/tw_pass39_buttons.py 2>&1 | grep -E 'FAIL|passed|Traceback' | head -4 | tr '\n' ' ' | cut -c1-220)"
echo "pass40 $(timeout 1500 $PY tools/this-week-tests/tw_pass40_assigned_buttons.py $DB 2>&1 | grep -E 'FAIL|passed|Traceback' | head -3 | tr '\n' ' ' | cut -c1-220)"
echo "pass41 $(timeout 1500 $PY tools/this-week-tests/tw_pass41_invoice_search.py 2>&1 | grep -E 'FAIL|passed|Traceback' | head -3 | tr '\n' ' ' | cut -c1-220)"
echo "pass42 $(timeout 1500 $PY tools/this-week-tests/tw_pass42_multiple_jobs.py $DB 2>&1 | grep -E 'FAIL|passed|Traceback' | head -3 | tr '\n' ' ' | cut -c1-220)"
echo "pass43 $(timeout 1500 $PY tools/this-week-tests/tw_pass43_mls_report.py 2>&1 | grep -E 'FAIL|passed|Traceback' | head -3 | tr '\n' ' ' | cut -c1-220)"
echo "pass45 $(timeout 1500 $PY tools/this-week-tests/tw_pass45_employee_data_entry.py $DB 2>&1 | grep -E 'FAIL|passed|Traceback' | head -3 | tr '\n' ' ' | cut -c1-220)"
echo "pass46 $(timeout 1500 $PY tools/this-week-tests/tw_pass46_work_history.py $DB 2>&1 | grep -E 'FAIL|passed|Traceback' | head -3 | tr '\n' ' ' | cut -c1-220)"
# the older demo suites that the previous chains left out
cd $SP
for s in tw_pass12_browser.py tw_parity_browser.py tw_pass3_browser.py tw_pass4_browser.py tw_pass5_browser.py tw_pass6_browser.py tw_pass8_browser.py tw_pass9_browser.py tw_pass10_browser.py tw_pass11_browser.py \
         views_ui_test.py audit_silent.py last_week_test.py next_week_test.py emp_search_test.py; do
  echo "$s $(timeout 1500 $PY $s 2>&1 | grep -E 'FAIL|passed|Error|Traceback' | tail -4 | tr '\n' ' ' | cut -c1-240)"
done
for n in 15 16 17 18 19 20; do echo "pass$n $(timeout 900 $PY tw_pass${n}_browser.py $ROOT/$DB 2>&1 | grep -E 'FAIL|passed|Error|Traceback' | tail -3 | tr '
' ' ' | cut -c1-200)"; done
echo "tw_pass7_browser.py $(timeout 1500 $PY tw_pass7_browser.py $ROOT/$DB 2>&1 | grep -E 'FAIL|passed|Error' | tail -3 | tr '\n' ' ' | cut -c1-200)"
cd $ROOT
echo "audit_db $($PY tools/this-week-tests/audit_db.py $DB tools/this-week-tests/evidence/audit_db_r59f.json 2>&1 | tail -1)"
echo ALL-DONE
