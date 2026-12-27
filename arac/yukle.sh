#!/bin/zsh
# Medyayı hazırlar: PNG/JPEG → medya/YYYY-MM/ad.jpg (sonra git push), MP4 → GitHub sürümü "medya" eki.
# Kullanım: zsh instagram/arac/yukle.sh 2027-01 dosya...   Kuyruğa yazılacak yolları basar.
set -eu
K=${0:A:h:h}; AY=$1; shift
R=$(python3 -I -c 'import json,sys;print(json.load(open(sys.argv[1]))["depo"])' "$K/hesap.json")
mkdir -p "$K/medya/$AY" "$K/yerel"
for f in "$@"; do
  ad=${${f:t:r}:l}
  if [[ ${f:e:l} == mp4 ]]; then
    [[ ${f:A} == "$K/yerel/$ad.mp4" ]] || cp "$f" "$K/yerel/$ad.mp4"
    gh release view medya -R "$R" >/dev/null 2>&1 || gh release create medya -R "$R" -t "Medya" -n "Yayınlanacak videolar" >/dev/null
    gh release upload medya "$K/yerel/$ad.mp4" -R "$R" --clobber >/dev/null
    echo "surum:$ad.mp4"
  else
    sips -s format jpeg -s formatOptions 90 "$f" --out "$K/medya/$AY/$ad.jpg" >/dev/null
    echo "medya/$AY/$ad.jpg"
  fi
done
