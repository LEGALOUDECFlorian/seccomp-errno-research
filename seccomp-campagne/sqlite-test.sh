# Exécuté uniquement dans un conteneur neuf.
set -eu
rc=0
strace -y -o /tmp/trace -e trace=fchown,ftruncate \
  sqlite3 -batch -bail /tmp/test.db < /tmp/workload.sql > /tmp/output || rc=$?
cat /tmp/trace
cat /tmp/output
printf 'APP_EXIT=%s\n' "$rc"
expected=$(printf 'wal\n1000\n0|0|0\nok')
if [ "$rc" -ne 0 ] || [ "$(cat /tmp/output)" != "$expected" ]; then
  echo 'FUNCTIONAL=FAIL'
  exit 1
fi
rc=0
verification=$(sqlite3 -batch -bail /tmp/test.db 'SELECT COUNT(*) FROM documents; SELECT SUM(id) FROM documents; PRAGMA integrity_check;') || rc=$?
printf 'REOPEN_EXIT=%s\n%s\n' "$rc" "$verification"
stat -c 'DB_OWNER_MODE=%u:%g %a' /tmp/test.db
if [ "$rc" -eq 0 ] && [ "$verification" = "$(printf '1000\n500500\nok')" ]; then
  echo 'FUNCTIONAL=PASS'
  exit 0
fi
echo 'FUNCTIONAL=FAIL'
exit 1
