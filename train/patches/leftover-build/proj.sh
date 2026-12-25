set -eu; R=/home/builduser/opt-rowtest; [ ! -e $R ] || { echo EXISTS; exit 1; }; mkdir -p $R/slot; cd $R; . ~/.cargo/env; echo "$(hostname) $(cargo --version)"
git init -q slot/remote-clone; cd slot/remote-clone; git config user.email t@example.invalid; git config user.name test
mkdir -p lib/src app/src; printf '[workspace]\nmembers=["lib","app"]\nresolver="2"\n' > Cargo.toml
printf '[package]\nname="lib1"\nversion="0.1.0"\nedition="2021"\n' > lib/Cargo.toml; printf '[package]\nname="app1"\nversion="0.1.0"\nedition="2021"\n[dependencies]\nlib1={path="../lib"}\n' > app/Cargo.toml
printf 'pub fn who()->&%sstatic str{"HEAD A"}\n' "'" > lib/src/lib.rs; printf 'fn main(){println!("RAN {}",lib1::who())}\n#[test] fn passes_only_on_a(){assert_eq!(lib1::who(),"HEAD A")}\n' > app/src/main.rs; printf 'target\n' > .gitignore
cargo generate-lockfile --offline -q; git add -A; git commit -qm A; A=$(git rev-parse HEAD); printf 'pub fn who()->&%sstatic str{"HEAD B"}\n' "'" > lib/src/lib.rs; git commit -qam B; B=$(git rev-parse HEAD); echo "A=$A"; echo "B=$B"
