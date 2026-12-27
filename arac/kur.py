"""Anahtarı panodan alır, hesabı doğrular; Anahtar Zinciri'ne ve GitHub gizli alanına yazar, panoyu temizler.
Anahtar ekrana, dosyaya ve sohbete yazılmaz.   python3 -I instagram/arac/kur.py"""
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ig  # noqa: E402

t = subprocess.run(["pbpaste"], capture_output=True, text=True).stdout.strip()
if len(t) < 60 or not t.isalnum():
    sys.exit("Panoda anahtar yok. Meta penceresinde Kopyala'ya bas, komutu yeniden çalıştır.")
os.environ["IG_TOKEN"] = t
try:
    b = ig.ben()
except (ig.Hata, ig.Belirsiz) as h:
    sys.exit(f"Anahtar doğrulanamadı (pano duruyor, yeniden deneyebilirsin): {h}")
try:
    gerekli = {"instagram_basic", "instagram_content_publish", "instagram_manage_comments", "instagram_manage_insights"}
    var = {x["permission"] for x in ig.api("me/permissions")["data"] if x["status"] == "granted"}
except (ig.Hata, ig.Belirsiz) as h:
    print(f"Uyarı: izin listesi okunamadı: {h}")
    gerekli = var = set()
if eksik := gerekli - var:
    sys.exit("Eksik izin: " + ", ".join(sorted(eksik)))
r = subprocess.run(["security", "-i"], input=f'add-generic-password -U -a {ig.HESAP["hesap"]} -s {ig.SERVIS} -w "{t}"\n', capture_output=True, text=True)
if r.returncode:
    sys.exit("Anahtar Zinciri'ne yazılamadı.")
r = subprocess.run(["gh", "secret", "set", "IG_TOKEN", "-R", ig.HESAP["depo"]], input=t, capture_output=True, text=True)
if r.returncode:
    sys.exit("GitHub gizli alanına yazılamadı (Mac'e kaydedildi).")
subprocess.run(["pbcopy"], input="", text=True)
print(f"Tamam: @{b['username']} bağlandı. Anahtar Mac'e ve GitHub'a kaydedildi, pano temizlendi.")
