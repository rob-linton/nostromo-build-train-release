set -uo pipefail; export PATH=$HOME/flutter/bin:$PATH; cd ~/l9-flt
run() { git checkout -q --detach refs/l9/pr-v2-$1; cd frontend; flutter pub get >/dev/null 2>&1; shift; flutter test "$@" >/tmp/l9-v2.log 2>&1; echo "  $(tail -1 /tmp/l9-v2.log | cut -c1-80)"; grep "\[E\]$" /tmp/l9-v2.log | sed 's/^.*: //' | sort -u | head -8; cd ..; }
echo "#84334 delete copy:"; run itde-walk-fixes test/core/i18n/delete_user_personal_library_copy_test.dart
echo "#84341 storage+delete+users:"; run sv-admin-walk-fixes test/features/i18n/sv_admin_walk_storage_test.dart test/core/i18n/delete_user_personal_library_copy_test.dart test/features/i18n/sv_admin_walk_users_test.dart
echo "#84330 enduser:"; run enduser-walk-visible-fixes test/features/enduser/enduser_walk_visible_test.dart
echo "tip: the 4 files + test/core/i18n + test/features/i18n + test/features/sessions + test/features/enduser:"; run peer-fixes-strings test/core/i18n test/features/i18n test/features/sessions test/features/enduser
