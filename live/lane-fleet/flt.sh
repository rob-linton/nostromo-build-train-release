set -uo pipefail; cd ~/sample_project
W=~/l9-flt; if [ -d $W ]; then git -C $W checkout -q --detach refs/l9/pr-sv-save; else git worktree add -q --detach $W refs/l9/pr-sv-save; fi
cd $W/frontend && git log --oneline -1 && export PATH=$PATH:$HOME/flutter/bin:/opt/flutter/bin
which flutter >/dev/null || { echo NO FLUTTER; ls ~ | head -30; exit 1; }
flutter pub get >/tmp/l9-pubget.log 2>&1; echo "pub get rc=$?"; tail -2 /tmp/l9-pubget.log
flutter analyze test/features/i18n/sv_admin_walk_users_test.dart 2>&1 | tail -4
flutter test test/features/i18n/sv_admin_walk_users_test.dart 2>&1 | tail -25
