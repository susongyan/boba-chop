#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=${BENCH_WORK_DIR:-"$(mktemp -d)"}
mkdir -p "$work"
work=$(cd "$work" && pwd)
repo="$work/repo"
ref=714366392f8ecab658c9965eb30396e8e8ea9ae7
if [ ! -d "$repo/.git" ]; then
  git init -q "$repo"
  git -C "$repo" fetch --depth 1 https://github.com/susongyan/boba-chop.git "$ref"
  git -C "$repo" checkout -q --detach FETCH_HEAD
fi
test "$(git -C "$repo" rev-parse HEAD)" = "$ref"
fetch() { if [ ! -s "$work/$2" ]; then curl -fsSL --retry 2 https://repo.maven.apache.org/maven2/"$1" -o "$work/$2.download"; mv "$work/$2.download" "$work/$2"; fi; }
fetch org/eclipse/jdt/ecj/3.40.0/ecj-3.40.0.jar ecj.jar
fetch org/antlr/antlr4/4.13.2/antlr4-4.13.2-complete.jar antlr.jar
fetch com/alibaba/druid/1.2.28/druid-1.2.28.jar druid.jar
fetch org/apache/commons/commons-lang3/3.18.0/commons-lang3-3.18.0.jar lang.jar
fetch com/github/jsqlparser/jsqlparser/4.9/jsqlparser-4.9.jar jsql.jar
if [ "${PREFLIGHT_ONLY:-0}" = 1 ]; then preflight_only=1; else preflight_only=0; fi
mkdir -p "$work/gen" "$work/classes"
g=$(find "$repo/boba-chop-bench/src/main/antlr4" -name BobaChopSpec.g4)
java -jar "$work/antlr.jar" -no-listener -no-visitor -package io.github.susongyan.bobachop.bench.spec -Xexact-output-dir -o "$work/gen" "$g"
find "$repo/boba-chop-core/src/main/java" "$work/gen" -name '*.java' > "$work/sources"
echo "$here/ParserBench.java" >> "$work/sources"
cp="$work/antlr.jar:$work/druid.jar:$work/lang.jar:$work/jsql.jar:$work/classes"
java -jar "$work/ecj.jar" -source 8 -target 8 -proc:none -nowarn -cp "$cp" -d "$work/classes" @"$work/sources"
java -cp "$cp" ParserBench check 0 "$repo/corpus/mysql"
if [ "$preflight_only" = 1 ]; then exit 0; fi
if [ "${PROFILE:-historical}" = paired ]; then
  CP="$cp" CORPUS="$repo/corpus/mysql" python3 "$here/run-pressure.py" --out "${1:-paired-reproduced}"     --cpus "${CPUSET:-2,3}" --duty "${DUTY:-0.5}" --prewarm "${PREWARM:-2500}" --warm "${WARM:-650}" --measure "${MEASURE:-550}"
else
  CP="$cp" CORPUS="$repo/corpus/mysql" "$here/run-timed.sh" "${1:-raw-reproduced.csv}"
fi
