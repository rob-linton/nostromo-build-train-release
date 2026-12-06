set -uo pipefail; export PATH=$HOME/flutter/bin:$PATH; cd ~/l9-flt
T="test/features/i18n/sv_admin_walk_storage_test.dart test/features/enduser/enduser_walk_visible_test.dart test/features/sessions/session_error_text_sv_test.dart test/core/i18n/delete_user_personal_library_copy_test.dart"
for b in sv-server-refusal-codes sv-walk-leftovers itde-walk-fixes sv-admin-walk-fixes enduser-walk-visible-fixes web-folder-upload sv-profile-sessions-error-text sv-chat-reply-language tip; do
  git checkout -q --detach refs/l9/pr-$b; cd frontend; flutter pub get >/dev/null 2>&1
  line="$b:"; for t in $T; do [ -f $t ] || { line="$line ABSENT"; continue; }; flutter test $t >/tmp/l9-b.log 2>&1; n=$(grep -c "\[E\]$" /tmp/l9-b.log); line="$line $(basename $t .dart | cut -c1-18)=$( [ $n = 0 ] && echo ok || echo RED$n)"; done
  echo "$line"; cd ..
done
