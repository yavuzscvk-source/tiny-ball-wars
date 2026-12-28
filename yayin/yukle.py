#!/usr/bin/env python3
"""yayin/*.json siradaki videolari YouTube'a yukler. Ek paket gerekmez.
is dosyasi: {"video_url","baslik","aciklama","yayin": "2026-12-27T00:00:00Z" ya da null (gizli kalir),"kategori":"24"}
duzenleme isi: {"islem":"duzenle","video_ids":["..."], istege bagli "baslik","aciklama","etiketler"}; dili Ingilizce yapar.
silme isi (yalniz kullanici isterse, tek video): {"islem":"sil","video_id":"...","baslik":"kanaldaki tam baslik"}; 100 izlenmeyi gecen video silinmez.
Sirlar yalniz ortam degiskeninden okunur ve hicbir zaman yazdirilmaz: YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN."""
import base64, datetime, glob, json, os, re, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request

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
    # Yer degistirmis ya da yanina yazi yapismis degerden dogru parcayi bulur. Deger hicbir zaman yazdirilmaz.
    kalip = {"YT_CLIENT_ID": r"\d{6,}-[a-z0-9]+\.apps\.googleusercontent\.com", "YT_CLIENT_SECRET": r"GOCSPX-[\w-]{20,}", "YT_REFRESH_TOKEN": r"1//[\w-]{30,}"}
    ham = {a: re.sub(r"\s+", "", os.environ[a]) for a in kalip}
    deger = {}
    for a, k in kalip.items():
        for b in [a] + [x for x in kalip if x != a]:
            m = re.search(k, ham[b])
            if m:
                deger[a] = m.group(0)
                print(a, "bulundu" + ("" if a == b else f" (ama {b} kutusunda)"))
                break
        else:
            deger[a] = ham[a]
            h = ham[a]
            print(a, "BULUNAMADI. uzunluk:", len(h), "| sonu dogru:", h.endswith(".apps.googleusercontent.com"), "| rakamla basliyor:", h[:1].isdigit(), "| tire var:", "-" in h, "| GOCSPX var:", "GOCSPX" in h)
    v = urllib.parse.urlencode({"client_id": deger["YT_CLIENT_ID"], "client_secret": deger["YT_CLIENT_SECRET"],
                                "refresh_token": deger["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"}).encode()
    c = json.loads(istek(OAUTH, v)[0])
    print("Izinler:", ", ".join(sorted(x.rsplit("/", 1)[-1] for x in c.get("scope", "").split())))
    return c["access_token"]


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


def duzenle(i, y, var):
    for n in i["video_ids"]:
        if n not in var.values():
            sys.exit("Video bu kanalda degil: " + n)
        e = json.loads(istek(API + "/youtube/v3/videos?part=snippet&id=" + n, baslik=y)[0])["items"][0]["snippet"]
        yeni = {"title": i.get("baslik", e["title"]), "description": i.get("aciklama", e["description"]), "tags": i.get("etiketler", e.get("tags", [])),
                "categoryId": e["categoryId"], "defaultLanguage": "en", "defaultAudioLanguage": "en"}
        c = json.loads(istek(API + "/youtube/v3/videos?part=snippet", json.dumps({"id": n, "snippet": yeni}).encode(),
                             {**y, "Content-Type": "application/json; charset=UTF-8"}, "PUT")[0])["snippet"]
        print("Duzenlendi:", n, "dil:", c.get("defaultLanguage"), c.get("defaultAudioLanguage"))


def gizle(i, y, var):
    """Zamanlanmis ya da yayindaki videoyu gizliye alir (zamanlama kalkar), basligina ek koyar. Silmez."""
    for n in i["video_ids"]:
        if n not in var.values():
            sys.exit("Video bu kanalda degil: " + n)
        e = json.loads(istek(API + "/youtube/v3/videos?part=snippet&id=" + n, baslik=y)[0])["items"][0]["snippet"]
        yeni = {k: e[k] for k in ("description", "tags", "categoryId", "defaultLanguage", "defaultAudioLanguage") if k in e}
        yeni["title"] = ("OLD " + e["title"].removeprefix("OLD "))[:100]
        g = json.dumps({"id": n, "snippet": yeni, "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False}}).encode()
        istek(API + "/youtube/v3/videos?part=snippet,status", g, {**y, "Content-Type": "application/json; charset=UTF-8"}, "PUT")
        for _ in range(6):  # YouTube degisikligi gec gosterebiliyor
            d = json.loads(istek(API + "/youtube/v3/videos?part=status&id=" + n, baslik=y)[0])["items"][0]["status"]
            if d["privacyStatus"] == "private" and not d.get("publishAt"):
                break
            time.sleep(5)
        print("Gizlendi:", n, d["privacyStatus"], "zamanlama:", d.get("publishAt", "yok"))
        if d["privacyStatus"] != "private" or d.get("publishAt"):
            sys.exit("Video gizliye alinamadi, sonraki isler yapilmadi.")
        for b in [b for b, v in var.items() if v == n]:
            del var[b]


def sil(i, y, var):
    """Kullanicinin istedigi tek videoyu siler. Kimlik ve tam baslik birlikte tutmali, izlenme 100'u gecmemeli."""
    n = i["video_id"]
    if not re.fullmatch(r"[\w-]{11}", n) or var.get(i["baslik"]) != n:
        sys.exit("Silinmedi: kimlik ile baslik bu kanalda eslesmiyor.")
    e = json.loads(istek(API + "/youtube/v3/videos?part=statistics&id=" + n, baslik=y)[0])["items"][0]["statistics"]
    if int(e.get("viewCount", 0)) > 100:
        sys.exit("Silinmedi: 100'den fazla izlenmis.")
    istek(API + "/youtube/v3/videos?id=" + n, baslik=y, yontem="DELETE")
    if json.loads(istek(API + "/youtube/v3/videos?part=id&id=" + n, baslik=y)[0]).get("items"):
        sys.exit("Silme dogrulanamadi, sonraki isler yapilmadi.")
    del var[i["baslik"]]
    print("Silindi:", n)


def sifreli_yaz(d):
    with tempfile.NamedTemporaryFile() as t:
        t.write(base64.b64decode(os.environ["RAPOR_SERTIFIKA"]))
        t.flush()
        c = subprocess.run(["openssl", "cms", "-encrypt", "-binary", "-aes256", "-outform", "PEM", t.name], input=json.dumps(d).encode(), capture_output=True)
    if c.returncode:
        sys.exit("Rapor sifrelenemedi.")
    print(c.stdout.decode())


def incele(y, ad):
    """Baska bir kanalin herkese acik bilgilerini (baslik, izlenme, sure, aciklama) okur. Hicbir sey yazmaz."""
    if not re.fullmatch(r"@[\w.-]{3,40}", ad):
        sys.exit("Kanal adi @kullanici biciminde olmali.")
    al = lambda yol, **k: json.loads(istek(API + "/youtube/v3/" + yol + "?" + urllib.parse.urlencode(k), baslik=y)[0])
    k = al("channels", part="snippet,statistics,contentDetails", forHandle=ad).get("items")
    if not k:
        sys.exit("Kanal bulunamadi.")
    idler, sayfa = [], ""
    for _ in range(6):
        p = al("playlistItems", part="contentDetails", maxResults=50, playlistId=k[0]["contentDetails"]["relatedPlaylists"]["uploads"], **({"pageToken": sayfa} if sayfa else {}))
        idler += [i["contentDetails"]["videoId"] for i in p["items"]]
        sayfa = p.get("nextPageToken")
        if not sayfa:
            break
    v = []
    for n in range(0, len(idler), 50):
        for i in al("videos", part="snippet,statistics,contentDetails", id=",".join(idler[n:n + 50]))["items"]:
            v.append({"id": i["id"], "baslik": i["snippet"]["title"], "tarih": i["snippet"]["publishedAt"], "sure": i["contentDetails"]["duration"],
                      "aciklama": i["snippet"]["description"][:3000], "etiket": i["snippet"].get("tags", []), **{a: int(i["statistics"].get(a + "Count", 0)) for a in ("view", "like", "comment")}})
    sifreli_yaz({"kanal": {**k[0]["snippet"], **k[0]["statistics"]}, "videolar": v})


def ara(y, sorular):
    """YouTube genelinde herkese acik arama (yalniz okur). Her arama 100 kota birimi; gunluk 10.000'in yuklemeye ayrilan kismina dokunmamak icin en fazla 20."""
    al = lambda yol, **k: json.loads(istek(API + "/youtube/v3/" + yol + "?" + urllib.parse.urlencode(k), baslik=y)[0])
    sonra = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=180)).strftime("%Y-%m-%dT%H:%M:%SZ")
    kimden = {}
    for q in sorular[:20]:
        for i in al("search", part="id", type="video", q=q, maxResults=50, order="viewCount", publishedAfter=sonra, relevanceLanguage="en", regionCode="US").get("items", []):
            kimden.setdefault(i["id"]["videoId"], []).append(q)
    v, n = [], list(kimden)
    for a in range(0, len(n), 50):
        v += al("videos", part="snippet,statistics,contentDetails", id=",".join(n[a:a + 50]))["items"]
    kn, abone = sorted({i["snippet"]["channelId"] for i in v}), {}
    for a in range(0, len(kn), 50):
        for k in al("channels", part="snippet,statistics", id=",".join(kn[a:a + 50]))["items"]:
            abone[k["id"]] = {"abone": int(k["statistics"].get("subscriberCount", 0)), "video": int(k["statistics"].get("videoCount", 0)), "kurulus": k["snippet"]["publishedAt"][:10], "ulke": k["snippet"].get("country"), "ad": k["snippet"].get("customUrl")}
    sifreli_yaz([{"id": i["id"], "baslik": i["snippet"]["title"], "kanal": i["snippet"]["channelTitle"], "tarih": i["snippet"]["publishedAt"][:10], "sure": i["contentDetails"]["duration"],
                  "izlenme": int(i["statistics"].get("viewCount", 0)), "dil": i["snippet"].get("defaultAudioLanguage"), "arama": kimden[i["id"]], **abone.get(i["snippet"]["channelId"], {})} for i in v])


def rapor(y, var):
    """Istatistikleri okur; kayitlar herkese acik oldugu icin yalniz istekle gelen sertifikaya sifreli yazar."""
    son = datetime.date.today().isoformat()
    def sor(**k):
        q = urllib.parse.urlencode({"ids": "channel==MINE", "startDate": "2026-12-20", "endDate": son, **k})
        try:
            c = json.loads(istek("https://youtubeanalytics.googleapis.com/v2/reports?" + q, baslik=y)[0])
            return {"sutun": [h["name"] for h in c.get("columnHeaders", [])], "satir": c.get("rows", [])}
        except SystemExit as e:
            return {"hata": str(e)}
    d = {"videolar": var,
         "ozet": sor(metrics="views,engagedViews,averageViewDuration,averageViewPercentage,likes,shares,subscribersGained", dimensions="video", sort="-views", maxResults=50),
         "ulke": sor(metrics="views,averageViewPercentage", dimensions="country", sort="-views", maxResults=25),
         "trafik": sor(metrics="views", dimensions="insightTrafficSourceType", sort="-views")}
    d["tutma"] = {n: sor(metrics="audienceWatchRatio", dimensions="elapsedVideoTimeRatio", filters="video==" + n) for n in list(var.values())[:12]}
    sifreli_yaz(d)


def main():
    y = {"Authorization": "Bearer " + jeton()}
    var = kanal(y)
    if os.environ.get("RAPOR_SERTIFIKA"):
        if os.environ.get("INCELE_KANAL", "").startswith("ara:"):
            return ara(y, [q.strip() for q in os.environ["INCELE_KANAL"][4:].split("|") if q.strip()])
        if os.environ.get("INCELE_KANAL"):
            return incele(y, os.environ["INCELE_KANAL"])
        return rapor(y, var)
    isler = sorted(glob.glob(os.path.join(KOK, "*.json")))
    if not isler:
        print("Baglanti calisiyor. Sirada video yok.")
    for f in isler:
        i = json.load(open(f, encoding="utf8"))
        if i.get("islem") in ("duzenle", "gizle", "sil"):
            {"duzenle": duzenle, "gizle": gizle, "sil": sil}[i["islem"]](i, y, var)
            json.dump(i, open(os.path.join(KOK, "bitti", os.path.basename(f)), "w", encoding="utf8"), ensure_ascii=False, indent=1)
            os.remove(f)
            continue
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
