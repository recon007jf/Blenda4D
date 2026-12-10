#!/bin/zsh
# Release Blenda 4D: every step, in order, and it stops at the first one that fails.
#
#   tools/release.sh 1.0.6            run from a clean main whose blender_manifest.toml already says 1.0.6
#   tools/release.sh 1.0.6 --check    only the last step: are GitHub and blenda4d.com both serving 1.0.6?
#
# People update from Blender's update list at https://blenda4d.com/extensions/index.json (updates.py reads it), NOT
# from GitHub. A release that skips the site is invisible to them: on Dec 10, 2026 1.0.5 sat on GitHub while every
# Blenda said "You are up to date: 1.0.4". So the site step is part of the release and the script ends by checking it.
#
# Steps: checks -> clean zip from the commit -> install test in fresh Blender 5.3 and 5.2 -> push main and the tag ->
# GitHub release -> site update list -> deploy -> check what people actually get.
set -euo pipefail

V=${1:?usage: tools/release.sh <version> [--check]}
MODE=${2:-}
REPO=$(git rev-parse --show-toplevel)
SITE=${B4D_SITE:-$HOME/Documents/AI_Experiemnts/blenda4d-site_deploy_20261209}   # the live site's source (README_DEPLOY.md)
LIST=https://blenda4d.com/extensions/index.json
BLENDERS=(/Applications/Blender.app "/Applications/Blender 5.2.app")
ZIP=$REPO/dist/blenda4d-$V.zip
say() { print -P "%B== $*%b"; }
die() { print -P "%F{red}%BRELEASE STOPPED: $*%b%f" >&2; exit 1; }

check_live() {
  say "What people get: GitHub release and the update list on blenda4d.com"
  local tmp; tmp=$(mktemp -d)
  gh release download "v$V" -R recon007jf/Blenda4D -p "blenda4d-$V.zip" -D "$tmp/gh" >/dev/null 2>&1 \
    || die "GitHub has no blenda4d-$V.zip on release v$V"
  local gh_sha; gh_sha=$(shasum -a 256 "$tmp/gh/blenda4d-$V.zip" | cut -d' ' -f1)
  curl -fsS "$LIST?nocache=$RANDOM$RANDOM" -o "$tmp/index.json" || die "cannot read $LIST"
  local live; live=$(python3 -c "import json,sys; d=json.load(open(sys.argv[1]))['data']; p=[x for x in d if x['id']=='blenda4d'][0]; print(p['version'], p['archive_url'], p['archive_hash'].split(':')[1])" "$tmp/index.json")
  local lv=${live%% *} rest=${live#* }; local url=${rest%% *} sha=${rest#* }
  [[ $lv == $V ]] || die "the update list on blenda4d.com says $lv, not $V: Blenda will tell people they are up to date"
  curl -fsS "https://blenda4d.com/extensions/${url#./}" -o "$tmp/site.zip" || die "the update list points at ${url}, which does not download"
  local site_sha; site_sha=$(shasum -a 256 "$tmp/site.zip" | cut -d' ' -f1)
  [[ $site_sha == $sha ]] || die "the zip on blenda4d.com does not match the hash in its update list"
  [[ $site_sha == $gh_sha ]] || die "the zip on blenda4d.com is not the zip on the GitHub release"
  rm -rf "$tmp"
  say "OK: GitHub v$V and blenda4d.com's update list both serve $V ($gh_sha)"
}

[[ $MODE == --check ]] && { check_live; exit 0; }

say "Checks"
cd "$REPO"
[[ $(git branch --show-current) == main ]] || die "not on main"
[[ -z $(git status --porcelain --untracked-files=no) ]] || die "main has uncommitted changes"
grep -q "^version = \"$V\"" blenda4d/blender_manifest.toml || die "blender_manifest.toml does not say version = \"$V\""
git rev-parse -q --verify "refs/tags/v$V" >/dev/null && die "tag v$V already exists"
[[ -d $SITE/extensions && -f $SITE/.vercel/project.json ]] || die "site source not found at $SITE (set B4D_SITE)"
command -v vercel >/dev/null && command -v gh >/dev/null || die "needs the vercel and gh commands"
for b in $BLENDERS; do [[ -x $b/Contents/MacOS/Blender ]] || die "missing $b"; done

say "Zip from the commit only (no caches or stray files)"
src=$(mktemp -d); git archive HEAD blenda4d | tar -x -C "$src"
rm -f "$ZIP"
"${BLENDERS[1]}/Contents/MacOS/Blender" --factory-startup --command extension build \
  --source-dir "$src/blenda4d" --output-dir dist >/dev/null
[[ -f $ZIP ]] || die "the build made no $ZIP"
SHA=$(shasum -a 256 "$ZIP" | cut -d' ' -f1)

say "Install test in a fresh Blender 5.3 and 5.2"
chk=$(mktemp -d)
cat > "$chk/chk.py" <<'EOF'
import bpy, sys, importlib
bpy.ops.extensions.package_install_files(filepath=sys.argv[-1], repo="user_default", enable_on_install=True)
importlib.import_module("bl_ext.user_default.blenda4d")
ok = any(a.module.endswith("blenda4d") for a in bpy.context.preferences.addons)
print("B4D INSTALL", "OK" if ok else "NOT ENABLED")
EOF
for b in $BLENDERS; do
  cfg=$(mktemp -d)
  out=$(BLENDER_USER_CONFIG=$cfg BLENDER_USER_SCRIPTS=$cfg/s BLENDER_USER_EXTENSIONS=$cfg/ext C4DKIT_NO_SESSION=1 \
        "$b/Contents/MacOS/Blender" -b --factory-startup --python "$chk/chk.py" -- "$ZIP" 2>&1)
  [[ $out == *"B4D INSTALL OK"* && $out != *Traceback* ]] || { print -r -- "$out" | tail -20; die "install test failed in $b"; }
  print "  $(basename "$b"): installs and turns on"
done

say "Push main and tag v$V"
git push -q origin main
git tag -a "v$V" -m "Blenda 4D $V"
git push -q origin "v$V"

say "GitHub release"
notes=${B4D_NOTES:-$REPO/dist/notes-$V.md}
[[ -f $notes ]] || die "write the release notes to $notes first (or set B4D_NOTES)"
gh release create "v$V" "$ZIP" --title "Blenda 4D $V" --notes-file "$notes"

say "Update list on blenda4d.com"
old=$SITE/../blenda4d-site_extension_archive
mkdir -p "$old"
for z in "$SITE"/extensions/blenda4d-*.zip(N); do mv "$z" "$old/"; done
cp "$ZIP" "$SITE/extensions/"
"${BLENDERS[1]}/Contents/MacOS/Blender" --factory-startup --command extension server-generate \
  --repo-dir "$SITE/extensions" --html >/dev/null
grep -q "\"version\": \"$V\"" "$SITE/extensions/index.json" || die "the regenerated update list does not say $V"
grep -q "$SHA" "$SITE/extensions/index.json" || die "the regenerated update list has the wrong zip hash"
(cd "$SITE" && vercel --prod --yes >/dev/null)

check_live
say "Released $V. Blenda's update check offers it after a restart of Blender."
