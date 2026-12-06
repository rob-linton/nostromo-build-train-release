set -uo pipefail; export PATH=$HOME/flutter/bin:$PATH; cd ~/l9-flt && git checkout -q --detach refs/l9/pr-tip && git log --oneline -1 | cut -c1-60
cd frontend && flutter pub get >/dev/null 2>&1; echo "pub rc=$?"
for t in test/features/i18n/sv_admin_walk_storage_test.dart test/features/enduser/enduser_walk_visible_test.dart test/features/sessions/session_error_text_sv_test.dart test/core/i18n/delete_user_personal_library_copy_test.dart; do
  echo "######## $t"; flutter test $t 2>&1 > /tmp/l9-t.log; grep -E "^[0-9:]+ \+[0-9]+.*-[0-9]+: .*\[E\]" /tmp/l9-t.log | sed 's/^.*: //' | sort -u | head -5
  grep -B2 -A14 "══╡ EXCEPTION\|Expected:" /tmp/l9-t.log | grep -v "^\s*$" | head -40; tail -1 /tmp/l9-t.log
done
