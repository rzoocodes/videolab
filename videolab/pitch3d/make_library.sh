#!/bin/zsh
# Build + render the pitch-view clip library (offline). Frames: every 6th frame = 5 drawn frames a second.
B=/Applications/Blender.app/Contents/MacOS/Blender
LIB=projects/cricket/pitch3d/lib; OUT=videolab/live/static/pitchclips
mkdir -p $LIB $OUT
clips=("$@"); (( $# )) || clips=(dot four_drive four_pull six_loft six_pull bowled lbw)
for c in $clips; do
  nice -n 15 $B -b --python videolab/pitch3d/build_scene.py -- $c $LIB/$c.blend 2>&1 | grep -E "^SAVED|rror|Traceback"
  rm -rf $OUT/$c; nice -n 15 $B -b $LIB/$c.blend --python videolab/pitch3d/render_frames.py -- $OUT/$c 6 2>&1 | grep -cE "^RENDERED" | sed "s/^/$c frames: /"
done
python3 -c "import os,json; d={c:len([f for f in os.listdir('$OUT/'+c) if f.endswith('.png')]) for c in sorted(os.listdir('$OUT')) if os.path.isdir('$OUT/'+c)}; json.dump(d,open('$OUT/index.json','w')); print('index', d)"
