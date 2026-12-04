# Exécuté uniquement dans un conteneur neuf.
set -eu
python3 -c 'import sys; sys.stdout.buffer.write(bytes(range(256)) * 16384)' > /tmp/source
rc=0
strace -s 0 -o /tmp/trace -e trace=ioctl,copy_file_range,read,write \
  cp --debug --reflink=auto /tmp/source /tmp/destination || rc=$?
cat /tmp/trace
printf 'APP_EXIT=%s\n' "$rc"
if [ "$rc" -eq 0 ] && [ -f /tmp/destination ] && \
   [ "$(stat -c %s /tmp/destination)" = 4194304 ] && \
   cmp /tmp/source /tmp/destination; then
  sha256sum /tmp/source /tmp/destination
  echo 'FUNCTIONAL=PASS'
  exit 0
fi
echo 'FUNCTIONAL=FAIL'
exit 1
