#!/usr/bin/env python3
"""Herkese acik YouTube videolarini Gemini API'nin resmi YouTube destegiyle okur; sonucu sifreli yazar.
Anahtar yalniz GEMINI_API_KEY sirrindan okunur, yazdirilmaz."""
import base64, json, os, re, subprocess, sys, tempfile, time, urllib.error, urllib.request

anahtar = re.sub(r"\s+", "", os.environ.get("GEMINI_API_KEY", ""))
if not anahtar:
    sys.exit("HATA: GEMINI_API_KEY sirri yok.")
model = os.environ["MODEL"]
if not re.fullmatch(r"[\w.-]{3,60}", model):
    sys.exit("HATA: model adi gecersiz.")
videolar = [v.strip() for v in os.environ["VIDEOLAR"].split(",") if v.strip()][:12]
if not all(re.fullmatch(r"[\w-]{11}", v) for v in videolar):
    sys.exit("HATA: video kimligi gecersiz.")
soru = base64.b64decode(os.environ["SORU"]).decode()


def sor(v):
    g = json.dumps({"contents": [{"parts": [{"file_data": {"file_uri": "https://www.youtube.com/watch?v=" + v}}, {"text": soru}]}],
                    "generationConfig": {"mediaResolution": "MEDIA_RESOLUTION_LOW"}}).encode()
    hata = ""
    for d in range(3):
        r = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", g,
                                   {"x-goog-api-key": anahtar, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=400) as c:
                j = json.load(c)
            a = (j.get("candidates") or [{}])[0]
            t = "".join(p.get("text", "") for p in a.get("content", {}).get("parts", []))
            return {"metin": t, "bitis": a.get("finishReason"), "model": j.get("modelVersion"), "kullanim": j.get("usageMetadata", {}).get("totalTokenCount")}
        except urllib.error.HTTPError as e:
            try:
                m = json.load(e)["error"]["message"]
            except (ValueError, KeyError, TypeError):
                m = "ayrinti yok"
            hata = f"{e.code}: {m}".replace(anahtar, "***")[:400]
            if e.code not in (429, 500, 503):
                break
        except OSError as e:
            hata = type(e).__name__
        time.sleep(35)
    return {"hata": hata}


d = {}
for v in videolar:
    d[v] = sor(v)
    print(v, "hata " + d[v]["hata"][:3] if "hata" in d[v] else "okundu", flush=True)
with tempfile.NamedTemporaryFile() as t:
    t.write(base64.b64decode(os.environ["SERTIFIKA"]))
    t.flush()
    c = subprocess.run(["openssl", "cms", "-encrypt", "-binary", "-aes256", "-outform", "PEM", t.name], input=json.dumps(d).encode(), capture_output=True)
if c.returncode:
    sys.exit("HATA: sonuc sifrelenemedi.")
print(c.stdout.decode())
