#!/bin/sh
# Write and check the selected cases of one or more areas, one area at a time, with a checkpoint commit after each.
#   scripts/run_areas.sh ANI WAT ...
# Stops with status 75 if any stage halts on a quota or rate limit; run it again after the limit resets.
cd "$(dirname "$0")/.." || exit 1
for area in "$@"; do
  for stage in "write --areas $area --workers 12 --effort medium" \
               "write --areas $area --workers 6 --effort medium" \
               "factcheck --workers 8" "factcheck --workers 4" \
               "vote --workers 8" "vote --workers 4" \
               "revise --workers 6" "revise --workers 3"; do
    ./dsb author $stage
    rc=$?
    if [ "$rc" -eq 75 ]; then
      echo "HALTED during: $stage (area $area)"
      exit 75
    fi
  done
  ./dsb author checkpoint --note "area $area written and checked"
done
echo "AREAS_FINISHED $*"
