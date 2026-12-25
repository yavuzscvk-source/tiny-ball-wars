#!/usr/bin/env python3
"""yayin/*.json siradaki videolari YouTube'a yukler. Ek paket gerekmez.
is dosyasi: {"video_url","baslik","aciklama","yayin": "2026-12-27T00:00:00Z" ya da null (gizli kalir),"kategori":"24"}
Sirlar yalniz ortam degiskeninden okunur ve hicbir zaman yazdirilmaz: YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN."""
import glob, json, os, re, sys, urllib.error, urllib.parse, urllib.request

KOK = os.path.dirname(os.path.abspath(__file__))
API = os.environ.get("YT_API", "https://www.googleapis.com")
OAUTH = os.environ.get("YT_OAUTH", "https://oauth2.googleapis.com/token")
KAYNAK = os.environ.get("YT_KAYNAK", "https://raw.githubusercontent.com/yavuzscvk-source/tiny-ball-wars/main/")


def istek(url, veri=None, baslik=None, yontem=None):
    r = urllib.request.Request(url, data=veri, headers=baslik or {}, method=yontem)
    try:
        with urllib.request.urlopen(r, timeout=600) as c:
            return c.read(), c.headers
    except urllib.error.HTTPError as e:
        g = e.read().decode("utf8", "replace")
        try:
            h = json.loads(g).get("error")
            m = h.get("message") if isinstance(h, dict) else h
        except (ValueError, AttributeError):
            m = "ayrinti yok"
        sys.exit(f"HATA {e.code} ({urllib.parse.urlparse(url).path}): {m}")


def jeton():
    eksik = [a for a in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN") if not os.environ.get(a, "").strip()]
    if eksik:
        sys.exit("Eksik GitHub sirri: " + ", ".join(eksik))
    # yalniz bicim kontrolu; degerin kendisi hicbir zaman yazdirilmaz
    for ad, kalip in (("YT_CLIENT_ID", r"\d+-[a-z0-9]+\.apps\.googleusercontent\.com"), ("YT_CLIENT_SECRET", r"GOCSPX-[\w-]{20,}"), ("YT_REFRESH_TOKEN", r"1//[\w-]{30,}")):
        print(ad, "bicimi:", "dogru" if re.fullmatch(kalip, os.environ[ad].strip()) else "BEKLENEN GIBI DEGIL")
    v = urllib.parse.urlencode({"client_id": os.environ["YT_CLIENT_ID"].strip(), "client_secret": os.environ["YT_CLIENT_SECRET"].strip(),
                                "refresh_token": os.environ["YT_REFRESH_TOKEN"].strip(), "grant_type": "refresh_token"}).encode()
    return json.loads(istek(OAUTH, v)[0])["access_token"]


def kanal(y):
    k = json.loads(istek(API + "/youtube/v3/channels?part=snippet,contentDetails&mine=true", baslik=y)[0]).get("items")
    if not k:
        sys.exit("Bu izinle bagli YouTube kanali yok; izin verirken Tiny Ball Wars kanalini sec.")
    print("Kanal:", k[0]["snippet"]["title"])
    if k[0]["snippet"]["title"] != os.environ.get("YT_KANAL", "Tiny Ball Wars"):
        sys.exit("Yanlis kanal baglanmis, yukleme yapilmadi.")
    l = k[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    p = json.loads(istek(API + f"/youtube/v3/playlistItems?part=snippet&maxResults=50&playlistId={l}", baslik=y)[0])
    return {i["snippet"]["title"]: i["snippet"]["resourceId"]["videoId"] for i in p.get("items", [])}


def yukle(i, y):
    if not i["video_url"].startswith(KAYNAK):
        sys.exit("video_url yalniz tiny-ball-wars deposundan olabilir.")
    v = istek(i["video_url"])[0]
    if v[4:8] != b"ftyp":
        sys.exit("Indirilen dosya mp4 degil.")
    durum = {"privacyStatus": "private", "selfDeclaredMadeForKids": False}
    if i.get("yayin"):
        durum["publishAt"] = i["yayin"]
    m = json.dumps({"snippet": {"title": i["baslik"], "description": i["aciklama"], "categoryId": i.get("kategori", "24"),
                                "defaultLanguage": "en", "defaultAudioLanguage": "en"}, "status": durum}).encode()
    _, h = istek(API + "/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status", m,
                 {**y, "Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(len(v))})
    return json.loads(istek(h["Location"], v, {**y, "Content-Type": "video/mp4"}, "PUT")[0])["id"]


def main():
    y = {"Authorization": "Bearer " + jeton()}
    var = kanal(y)
    isler = sorted(glob.glob(os.path.join(KOK, "*.json")))
    if not isler:
        print("Baglanti calisiyor. Sirada video yok.")
    for f in isler:
        i = json.load(open(f, encoding="utf8"))
        if not re.fullmatch(r"[^<>]{1,100}", i["baslik"]):
            sys.exit("Baslik 1-100 karakter olmali, < > icermemeli.")
        if i["baslik"] in var:
            i["video_id"] = var[i["baslik"]]
            print("Zaten kanalda, atlandi:", i["baslik"])
        else:
            i["video_id"] = yukle(i, y)
            print("Yuklendi: https://www.youtube.com/watch?v=" + i["video_id"], "yayin:", i.get("yayin") or "gizli")
        json.dump(i, open(os.path.join(KOK, "bitti", os.path.basename(f)), "w", encoding="utf8"), ensure_ascii=False, indent=1)
        os.remove(f)


main()
