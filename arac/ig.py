"""Tarih Öğren Instagram aracı: resmî Graph API, yalnız Python standart kütüphanesi.

Okuma:      dogrula | limit | liste | gonderiler [n] | istatistik [gun] | yorumlar [n] | denetle
Değiştiren: zamanlayici [--kuru] [--simdi="YYYY-MM-DD HH:MM"]   zamanı gelen onaylı öğeleri paylaşır
            dene <id>                 medyayı Meta'da hazırlar, PAYLAŞMAZ
            paylas <id> --evet        onaylı öğeyi hemen paylaşır
            yanitla <yorum_id> "metin" --evet | gizle <yorum_id> --evet

Kuyruk öğesi: {"id", "tur": gorsel|kaydirmali|reels|hikaye, "zaman": "YYYY-MM-DD HH:MM" (TR),
               "medya": ["medya/2027-01/a.jpg"] ya da ["surum:reel-1.mp4"], "aciklama", "alt", "kapak_ms", "yapay",
               "anket": ["A", "B"], "onay": true}
"anket": gönderi, kaydırmalı ve Reels için 2-4 seçenek (en çok 25 karakter); Meta reddederse öğe anketsiz çıkar.
JPEG depodan (raw adresi) çekilir; MP4 doğrudan Meta'ya yüklenir (GitHub sürümü "medya" eki).
Anahtar: Mac'te Anahtar Zinciri, bulutta IG_TOKEN gizli alanı. Ekrana ve dosyaya yazılmaz.
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
HESAP = json.loads((KOK / "hesap.json").read_text(encoding="utf-8"))
KUYRUK, DURUM = KOK / "kuyruk.json", KOK / "durum.json"
TABAN = "https://graph.facebook.com/v24.0"
SERVIS = "tarih-ogren-instagram"
TR = dt.timezone(dt.timedelta(hours=3))
GEC = dt.timedelta(hours=3)          # bundan geç kalan öğe paylaşılmaz
TURLAR = {"gorsel", "kaydirmali", "reels", "hikaye"}
BITTI = {"yayinlandi", "gecikti", "belirsiz", "basarisiz", "yayinlaniyor"}


class Hata(RuntimeError):
    """Kesin hata: işlem yapılmadı, yeniden denenebilir."""


class Belirsiz(RuntimeError):
    """Cevap alınamadı: işlem yapılmış olabilir, yeniden denenmez."""


def anahtar():
    t = os.environ.get("IG_TOKEN", "").strip()
    if t:
        return t
    r = subprocess.run(["security", "find-generic-password", "-s", SERVIS, "-w"], capture_output=True, text=True)
    if r.returncode or not r.stdout.strip():
        sys.exit("Instagram anahtarı yok. Kurulum: python3 -I instagram/arac/kur.py")
    return r.stdout.strip()


def _iste(req, t, sure):
    try:
        with urllib.request.urlopen(req, timeout=sure) as y:
            return json.loads(y.read().decode() or "{}")
    except urllib.error.HTTPError as h:
        metin = h.read().decode("utf-8", "replace").replace(t, "***")[:400]
        raise (Belirsiz if h.code >= 500 else Hata)(f"{h.code} {metin}") from None
    except (OSError, ValueError) as h:
        raise Belirsiz(str(h).replace(t, "***")[:200]) from None


def api(yol, params=None, veri=None):
    t = anahtar()
    url = f"{TABAN}/{yol}" + ("?" + urllib.parse.urlencode(params) if params else "")
    govde = urllib.parse.urlencode(veri).encode() if veri is not None else None
    for deneme in range(3):
        req = urllib.request.Request(url, data=govde, headers={"Authorization": f"Bearer {t}", "User-Agent": "tarih-ogren-ig/1"})
        try:
            return _iste(req, t, 60)
        except Belirsiz:
            if veri is not None or deneme == 2:   # yazma isteği asla kendiliğinden tekrarlanmaz
                raise
            time.sleep(5 * (deneme + 1))


def oku(p, bos):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else bos


def yaz(p, veri):
    g = p.with_suffix(".tmp")
    g.write_text(json.dumps(veri, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    g.replace(p)


def goster(v):
    print(json.dumps(v, ensure_ascii=False, indent=1))


def zaman(o):
    return dt.datetime.strptime(o["zaman"], "%Y-%m-%d %H:%M").replace(tzinfo=TR)


def simdi():
    return dt.datetime.now(TR)


def ben():
    if not HESAP["ig_id"]:
        sys.exit("hesap.json içinde ig_id yok; kurulum tamamlanmadı.")
    b = api(HESAP["ig_id"], {"fields": "username,name,followers_count,follows_count,media_count"})
    if b.get("username") != HESAP["hesap"]:
        sys.exit("DUR: anahtar başka hesaba ait.")
    return b


def kaydet(durum, mesaj):
    """durum.json'ı yazar; bulutta depoya da gönderir. Gönderilemezse Hata (yayından önce durmak için)."""
    yaz(DURUM, durum)
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    g = lambda *a: subprocess.run(["git", *a], cwd=KOK, capture_output=True, text=True, timeout=90)
    g("add", "durum.json")
    if g("diff", "--cached", "--quiet").returncode == 0:
        return
    if g("commit", "-m", mesaj).returncode:
        raise Hata("durum kaydı oluşturulamadı")
    for i in range(4):
        if g("push", "-q").returncode == 0:
            return
        g("pull", "--rebase", "-q")
        time.sleep(3 * (i + 1))
    raise Hata("durum depoya gönderilemedi")


# ---------------------------------------------------------------- medya
def raw(yol):
    return f"https://raw.githubusercontent.com/{HESAP['depo']}/main/{urllib.parse.quote(yol)}"


def video(yol):
    """MP4: Mac'te yerel/ klasöründen, bulutta herkese açık sürüm ekinden."""
    ad = yol.removeprefix("surum:")
    yerel = KOK / "yerel" / ad
    if yerel.exists():
        return yerel.read_bytes()
    url = f"https://github.com/{HESAP['depo']}/releases/download/medya/{urllib.parse.quote(ad)}"
    try:
        with urllib.request.urlopen(url, timeout=180) as y:
            return y.read()
    except OSError as h:
        raise Hata(f"video indirilemedi: {ad} {h}") from None


def bekle(kap, sure):
    son = time.time() + sure
    while time.time() < son:
        d = api(kap, {"fields": "status_code,status"})
        if d.get("status_code") == "FINISHED":
            return
        if d.get("status_code") in ("ERROR", "EXPIRED"):
            raise Hata(f"medya hazırlanamadı: {d.get('status')}")
        time.sleep(6)
    raise Hata("medya zamanında hazırlanmadı")


def kap(yol, **p):
    uid = HESAP["ig_id"]
    if yol.startswith("surum:"):
        bayt = video(yol)
        t = anahtar()
        for deneme in range(4):   # Meta ara sıra "ProcessingFailedError" verir; yayın değil hazırlık olduğu için yeniden denemek güvenli
            k = api(f"{uid}/media", veri={"upload_type": "resumable", **p})["id"]
            req = urllib.request.Request(f"https://rupload.facebook.com/ig-api-upload/v24.0/{k}", data=bayt, method="POST",
                                         headers={"Authorization": f"OAuth {t}", "offset": "0", "file_size": str(len(bayt))})
            try:
                if not _iste(req, t, 600).get("success"):
                    raise Hata("video yüklenemedi")
                break
            except (Hata, Belirsiz):
                if deneme == 3:
                    raise
                time.sleep(20 * (deneme + 1))
        bekle(k, 600)
    else:
        p.pop("media_type", None) if p.get("media_type") == "VIDEO" else None
        k = api(f"{uid}/media", veri={"image_url": raw(yol), **p})["id"]
        bekle(k, 180)
    return k


def anketli(o, kur):
    """kur(ek) kapsayıcı kurar. Anket reddedilirse (kesin hata, yayın yok) anketsiz yeniden kurar."""
    if o.get("anket"):
        try:
            return kur({"poll_attachment": anket_veri(o)})
        except Hata as h:
            print("anketsiz devam:", o["id"], h)
    return kur({})


def anket_veri(o):
    return json.dumps({f"option_{h}": x for h, x in zip("abcd", o["anket"])}, ensure_ascii=False, separators=(",", ":"))


def hazirla(o):
    """Meta'da kapsayıcı kurar; burada hiçbir şey yayınlanmaz."""
    m, a = o["medya"], o.get("aciklama", "")
    alt = {"alt_text": o["alt"]} if o.get("alt") else {}
    if o["tur"] == "gorsel":
        return anketli(o, lambda ek: kap(m[0], caption=a, **alt, **ek))
    if o["tur"] == "hikaye":
        return kap(m[0], media_type="STORIES")
    if o["tur"] == "reels":
        ek = {"thumb_offset": str(o["kapak_ms"])} if o.get("kapak_ms") is not None else {}
        if o.get("yapay"):   # yapay ses/gerçekçi görüntü: Instagram'ın yapay zekâ etiketi
            ek["is_ai_generated"] = "true"
        return anketli(o, lambda ank: kap(m[0], media_type="REELS", caption=a, share_to_feed="true", **ek, **ank))
    cocuk = [kap(y, is_carousel_item="true", **({"media_type": "VIDEO"} if y.startswith("surum:") else {})) for y in m]
    k = anketli(o, lambda ek: api(f"{HESAP['ig_id']}/media", veri={"media_type": "CAROUSEL", "children": ",".join(cocuk), "caption": a, **ek})["id"])
    bekle(k, 180)
    return k


def sorunlar(o):
    s = []
    if o.get("tur") not in TURLAR:
        s.append("tür geçersiz")
    try:
        zaman(o)
    except (KeyError, ValueError):
        s.append("zaman geçersiz")
    m = o.get("medya") or []
    if not m or (o.get("tur") == "kaydirmali" and not 2 <= len(m) <= 10) or (o.get("tur") != "kaydirmali" and len(m) > 1):
        s.append("medya sayısı hatalı")
    if o.get("tur") == "reels" and not all(y.startswith("surum:") for y in m):
        s.append("Reels videosu sürüm eki olmalı")
    for y in m:
        if not re.fullmatch(r"surum:[a-z0-9._-]+\.mp4|medya/[a-z0-9/_-]+\.jpg", y):
            s.append(f"medya yolu geçersiz: {y}")
    a = o.get("aciklama", "")
    if o.get("tur") != "hikaye" and not a.strip():
        s.append("açıklama boş")
    if len(a) > 2200:
        s.append("açıklama 2.200 karakteri aşıyor")
    if (n := o.get("anket")) is not None and (o.get("tur") == "hikaye" or not 2 <= len(n) <= 4 or any(not 1 <= len(x) <= 25 for x in n) or len(anket_veri(o)) > 200):
        s.append("anket hatalı")
    if len(re.findall(r"#\w", a)) > 5:
        s.append("5'ten çok etiket")
    return s


def paylas(o, durum):
    d = durum.get(o["id"], {})
    if o.get("onay") is not True:
        raise Hata("öğe onaylı değil")
    if d.get("durum") in BITTI:
        raise Hata(f"yeniden paylaşılmaz: {d['durum']}")
    if s := sorunlar(o):
        raise Hata("; ".join(s))
    k = hazirla(o)
    # Önce "yayinlaniyor" kaydı düşer; sonuç kaybolursa öğe bir daha denenmez (çift paylaşım olmaz).
    durum[o["id"]] = {**d, "durum": "yayinlaniyor", "zaman": f"{simdi():%Y-%m-%d %H:%M}"}
    try:
        kaydet(durum, "Yayın başlıyor")
    except Hata:
        durum[o["id"]] = d
        raise
    try:
        mid = api(f"{HESAP['ig_id']}/media_publish", veri={"creation_id": k})["id"]
    except Belirsiz as h:
        durum[o["id"]].update(durum="belirsiz", hata=str(h)[:200])
        kaydet(durum, "Yayın sonucu belirsiz")
        raise
    durum[o["id"]] = {"durum": "yayinlandi", "zaman": f"{simdi():%Y-%m-%d %H:%M}", "medya_id": mid}
    try:
        durum[o["id"]]["link"] = api(mid, {"fields": "permalink"}).get("permalink", "")
    except (Hata, Belirsiz):
        pass
    kaydet(durum, "Yayınlandı")
    return durum[o["id"]]


def zamanlayici(kuru, an):
    durum, hata = oku(DURUM, {}), 0
    sira = [o for o in oku(KUYRUK, []) if o.get("onay") is True and durum.get(o["id"], {}).get("durum") not in BITTI]
    for o in sorted(sira, key=zaman):
        if zaman(o) > an:
            break
        gec = an - zaman(o) > GEC
        if kuru:
            print("gecikti" if gec else "paylaşılacak", o["id"], o["zaman"])
            continue
        if gec:
            durum[o["id"]] = {**durum.get(o["id"], {}), "durum": "gecikti"}
            kaydet(durum, "Geciken öğe atlandı")
            print("gecikti", o["id"])
            hata = 1
            continue
        try:
            print("yayınlandı", o["id"], paylas(o, durum).get("link", ""))
        except (Hata, Belirsiz) as h:
            hata = 1
            print("hata", o["id"], h)
            d = durum.get(o["id"], {})
            if d.get("durum") != "belirsiz":
                n = d.get("deneme", 0) + 1
                durum[o["id"]] = {"durum": "basarisiz" if n >= 3 else "hata", "deneme": n, "hata": str(h)[:200]}
                kaydet(durum, "Paylaşım hatası")
    return hata   # 1 → iş kırmızı olur, GitHub e-posta atar


# ---------------------------------------------------------------- komutlar
def bul(kimlik):
    o = next((x for x in oku(KUYRUK, []) if x["id"] == kimlik), None)
    return o or sys.exit("Kuyrukta böyle bir öğe yok.")


def denetle():
    q, kotu = oku(KUYRUK, []), 0
    if len({o["id"] for o in q}) != len(q):
        kotu += 1
        print("aynı kimlik iki kez var")
    for o in q:
        for s in sorunlar(o):
            kotu += 1
            print(o.get("id"), s)
    print(f"{len(q)} öğe, {kotu} sorun")
    return int(kotu > 0)


def main(a):
    evet = "--evet" in a
    ops = dict(x[2:].split("=", 1) for x in a if x.startswith("--") and "=" in x)
    p = [x for x in a if not x.startswith("--")]
    k, uid = (p[0] if p else ""), HESAP["ig_id"]
    if k in ("paylas", "yanitla", "gizle") and not evet:
        sys.exit("Bu komut hesabı değiştirir; onaydan sonra --evet ile çalıştırılır.")
    if k == "zamanlayici":
        kuru = "--kuru" in a
        if "simdi" in ops and not kuru:
            sys.exit("--simdi yalnız --kuru ile kullanılır.")
        an = dt.datetime.strptime(ops["simdi"], "%Y-%m-%d %H:%M").replace(tzinfo=TR) if "simdi" in ops else simdi()
        return zamanlayici(kuru, an)
    if k == "denetle":
        return denetle()
    if k == "liste":
        d = oku(DURUM, {})
        for o in sorted(oku(KUYRUK, []), key=zaman):
            print(o["zaman"], o["tur"], o["id"], d.get(o["id"], {}).get("durum", "onaylı" if o.get("onay") is True else "ONAY BEKLİYOR"))
        return 0
    if k not in ("dogrula", "limit", "gonderiler", "istatistik", "yorumlar", "dene", "paylas", "yanitla", "gizle"):
        print(__doc__)
        return 1
    b = ben()
    if k == "dogrula":
        goster(b)
    elif k == "limit":
        goster(api(f"{uid}/content_publishing_limit", {"fields": "quota_usage,config"}))
    elif k == "gonderiler":
        for m in api(f"{uid}/media", {"fields": "id,caption,media_product_type,timestamp,permalink,like_count,comments_count", "limit": p[1] if len(p) > 1 else 12})["data"]:
            try:
                ist = {i["name"]: i["values"][0]["value"] for i in api(f"{m['id']}/insights", {"metric": "reach,views,saved,shares"})["data"]}
            except Hata:
                ist = {}
            print(m["timestamp"][:16], m.get("media_product_type"), ist, m.get("like_count"), (m.get("caption") or "")[:45].replace("\n", " "), m["permalink"])
    elif k == "istatistik":
        gun = int(p[1]) if len(p) > 1 else 7
        an = int(time.time())
        r = api(f"{uid}/insights", {"metric": "reach,views,total_interactions,likes,comments,shares,saves,profile_links_taps", "period": "day",
                                    "metric_type": "total_value", "since": an - gun * 86400, "until": an})
        goster({"hesap": b, "gun": gun, "toplam": {m["name"]: m.get("total_value", {}).get("value") for m in r["data"]}})
    elif k == "yorumlar":
        for m in api(f"{uid}/media", {"fields": "id,caption,comments_count", "limit": p[1] if len(p) > 1 else 10})["data"]:
            for y in api(f"{m['id']}/comments", {"fields": "id,text,hidden,replies{username}", "limit": 50})["data"] if m.get("comments_count") else []:
                cevap = any(c.get("username") == HESAP["hesap"] for c in y.get("replies", {}).get("data", []))
                print(y["id"], "cevaplı" if cevap else "CEVAPSIZ", (m.get("caption") or "")[:30].replace("\n", " "), "|", y.get("text"))
    elif k == "dene":
        o = bul(p[1])
        if s := sorunlar(o):
            sys.exit("; ".join(s))
        print("hazır, paylaşılmadı:", hazirla(o))
    elif k == "paylas":
        goster(paylas(bul(p[1]), oku(DURUM, {})))
    elif k == "yanitla":
        goster(api(f"{p[1]}/replies", veri={"message": p[2]}))
    elif k == "gizle":
        goster(api(p[1], veri={"hide": "true"}))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (Hata, Belirsiz) as h:
        sys.exit(f"Hata: {h}")
