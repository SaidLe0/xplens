import streamlit as st
import streamlit.components.v1 as components
from PIL import Image, ImageDraw, ImageFont, ImageOps
from google import genai
from supabase import create_client
import plotly.graph_objects as go
from datetime import datetime, date, timedelta, timezone
from urllib.parse import urlparse
import calendar
import io
import json
import os
import re
import hmac
import hashlib
import time
import uuid
import random
import string

# --- AYARLAR: GÜVENLİ SECRETS OKUMA VE TÜRKİYE SAATİ ---
def gizli_ayar(anahtar, varsayilan=""):
    try:
        return st.secrets[anahtar]
    except Exception:
        return varsayilan

SABIT_API_KEY = gizli_ayar("GEMINI_API_KEY", "")
SUPABASE_URL = gizli_ayar("SUPABASE_URL", "")
SUPABASE_KEY = gizli_ayar("SUPABASE_KEY", "")

TR_SAAT = timezone(timedelta(hours=3))
DB_DOSYASI = "kullanicilar.json"
KLAN_DOSYASI = "klanlar.json"
DUELLO_DOSYASI = "duellolar.json"

# Liderlik tablosu ve sosyal ekranlar için hafif sorgu sütunları (sifre/todos/gecmis/foto_hashleri hariç)
OZET_SUTUNLAR = "email,ad,xp,stats,streak,son_gorev_tarihi,klan_kodu,boss_verisi,altin,envanter,sosyal_veri"

TR_AYLAR = [
    "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"
]
TR_GUNLER = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]

HAKEM_KISILIKLERI = {
    "😎 Mizahi / Alaycı Hakem": "Esprili, hafif takılan, mizahi ama adil bir hakemsin.",
    "🎖️ Sert Çavuş": "Disiplinli, bahane kabul etmeyen, kısa ve net konuşan, askeri çavuş tarzında sert ama gaza getiren bir hakemsin.",
    "🤝 Destekleyici Koç": "Sıcak, pozitif, kullanıcının gelişimini takdir eden motive edici bir performans koçusun."
}

STAT_ISIMLERI = {
    "STR": "⚔️ STR (Güç)",
    "INT": "🧠 INT (Zeka)",
    "VIT": "🛡️ VIT (Sağlık)",
    "DIS": "⏳ DIS (Disiplin)"
}

DUELLO_DALLARI = {
    "GENEL": "✨ Genel Toplam XP",
    "STR": "⚔️ STR (Güç)",
    "INT": "🧠 INT (Zeka)",
    "VIT": "🛡️ VIT (Sağlık)",
    "DIS": "⏳ DIS (Disiplin)"
}

TEKRAR_SECENEKLERI = {
    "yok": "Tek Seferlik",
    "her_gun": "🔁 Her Gün",
    "hafta_ici": "📅 Hafta İçi (Pzt-Cum)",
    "haftada_3": "💪 Haftada 3 Gün (Pzt-Çar-Cum)"
}

POMODORO_MODLARI = {
    "10": {"ad": "⚡ 10 dk — Hızlı Odak", "dk": 10, "bonus": 0.10, "etiket": "+%10 XP"},
    "25": {"ad": "🍅 25 dk — Klasik Pomodoro", "dk": 25, "bonus": 0.20, "etiket": "+%20 XP"},
    "50": {"ad": "🔥 50 dk — Derin Çalışma", "dk": 50, "bonus": 0.35, "etiket": "+%35 XP"}
}

HAFTALIK_BOSSLAR = {
    "ejderha": {
        "ad": "🐉 Tembellik Ejderhası",
        "hp": 350,
        "zayif_stat": "STR",
        "odul_xp": 150,
        "odul_altin": 100,
        "rozet": "🐉 Ejderha Avcısı",
        "aciklama": "Fiziksel efor ve antrenmandan nefret eder. STR görevleri 1.5x Kritik Hasar vurur!"
    },
    "gozcu": {
        "ad": "👁️ Dikkat Dağınıklığı Gözcüsü",
        "hp": 350,
        "zayif_stat": "INT",
        "odul_xp": 150,
        "odul_altin": 100,
        "rozet": "👁️ Zihin Bükücü",
        "aciklama": "Odaklanmanı bozmaya çalışır. INT (ders, kitap, kod) görevleri 1.5x Kritik Hasar vurur!"
    },
    "golem": {
        "ad": "🧪 Abur Cubur Golemi",
        "hp": 300,
        "zayif_stat": "VIT",
        "odul_xp": 130,
        "odul_altin": 90,
        "rozet": "🛡️ Demir Sağlık",
        "aciklama": "Sağlıksız alışkanlıkların bekçisi. VIT (su, sağlıklı öğün) görevleri 1.5x Kritik Hasar vurur!"
    },
    "hayalet": {
        "ad": "🕸️ Erteleme Hayaleti",
        "hp": 350,
        "zayif_stat": "DIS",
        "odul_xp": 150,
        "odul_altin": 100,
        "rozet": "⏳ Zaman Efendisi",
        "aciklama": "'Yarın yaparım' diyenlerin kabusu. DIS (düzen, rutin) görevleri 1.5x Kritik Hasar vurur!"
    }
}

DUKKAN_ESYALARI = {
    "seri_dondurucu": {
        "ad": "❄️ Seri Dondurucu",
        "fiyat": 60,
        "aciklama": "1 gün görev kaçırsan bile otomatik devreye girip günlük serini korur."
    },
    "xp_iksiri_2x": {
        "ad": "🧪 2x XP İksiri",
        "fiyat": 80,
        "aciklama": "Aktif ettiğinde sıradaki onaylanan görevinden 2 kat XP kazanırsın."
    },
    "kritik_parsomen": {
        "ad": "⚡ Kritik Darbe Parşömeni",
        "fiyat": 50,
        "aciklama": "Boss'un zayıf statı tutmasa bile sıradaki görevde garanti 1.5x Kritik Hasar vurur."
    }
}

KOZMETIK_IKONLAR = {
    "⚡": {"ad": "⚡ Şimşek", "fiyat": 40},
    "🐺": {"ad": "🐺 Alfa Kurt", "fiyat": 65},
    "🦇": {"ad": "🦇 Gece Avcısı", "fiyat": 85},
    "💎": {"ad": "💎 Elmas", "fiyat": 120},
    "👑": {"ad": "👑 Altın Taç", "fiyat": 200}
}

# --- 1. GÜVENLİK (TUZLU PBKDF2) VE FOTOĞRAF OPTİMİZASYONU ---
def sifre_hashle(sifre):
    tuz = os.urandom(16)
    iterasyon = 150000
    ozet = hashlib.pbkdf2_hmac("sha256", sifre.encode("utf-8"), tuz, iterasyon)
    return f"pbkdf2${iterasyon}${tuz.hex()}${ozet.hex()}"

def sifre_dogrula(girilen_sifre, kayitli_hash):
    """Hem yeni tuzlu PBKDF2 hem eski SHA-256 şifreleri doğrular; eski ise yükseltme sinyali döner."""
    if not kayitli_hash:
        return False, False

    if kayitli_hash.startswith("pbkdf2$"):
        try:
            _, iter_str, tuz_hex, ozet_hex = kayitli_hash.split("$")
            hesaplanan = hashlib.pbkdf2_hmac(
                "sha256",
                girilen_sifre.encode("utf-8"),
                bytes.fromhex(tuz_hex),
                int(iter_str)
            ).hex()
            return hmac.compare_digest(hesaplanan, ozet_hex), False
        except Exception:
            return False, False

    # Eski SHA-256 hesaplar için geriye dönük uyumluluk
    eski_ozet = hashlib.sha256(girilen_sifre.encode("utf-8")).hexdigest()
    dogru_mu = hmac.compare_digest(eski_ozet, kayitli_hash)
    return dogru_mu, dogru_mu

def foto_hashle(dosya_baytlari):
    return hashlib.sha256(dosya_baytlari).hexdigest()

def foto_sikistir(dosya_baytlari, maks_boyut=1024, kalite=82):
    """Fotoğrafı EXIF yönünü koruyarak bellekte 1024px JPEG'e sıkıştırır (2-3x hızlı API)."""
    ham_img = Image.open(io.BytesIO(dosya_baytlari))
    ham_img = ImageOps.exif_transpose(ham_img)
    if ham_img.mode != "RGB":
        ham_img = ham_img.convert("RGB")
    resampling = getattr(Image, "Resampling", Image).LANCZOS
    ham_img.thumbnail((maks_boyut, maks_boyut), resampling)
    tampon = io.BytesIO()
    ham_img.save(tampon, format="JPEG", quality=kalite, optimize=True)
    tampon.seek(0)
    return Image.open(tampon)

# --- 2. VERİTABANI (HAFİF SUPABASE SORGULARI + YEREL JSON YEDEK) ---
@st.cache_resource
def supabase_baglan(url, key):
    if url and key:
        try:
            p = urlparse(url.strip())
            temiz_url = f"{p.scheme}://{p.netloc}"
            return create_client(temiz_url, key.strip())
        except Exception:
            return None
    return None

supabase = supabase_baglan(SUPABASE_URL, SUPABASE_KEY)

def hafta_anahtari():
    return datetime.now(TR_SAAT).strftime("%G-W%V")

def boss_verisi_hazirla(bilgi):
    bu_hafta = hafta_anahtari()
    bv = bilgi.get("boss_verisi")
    degisti = False

    if not isinstance(bv, dict):
        bv = {}
        degisti = True

    if "rozetler" not in bv or not isinstance(bv["rozetler"], list):
        bv["rozetler"] = []
        degisti = True

    if bv.get("hafta") != bu_hafta or bv.get("boss_id") not in HAFTALIK_BOSSLAR:
        boss_anahtarlari = list(HAFTALIK_BOSSLAR.keys())
        hafta_no = datetime.now(TR_SAAT).isocalendar()[1]
        varsayilan_boss = boss_anahtarlari[hafta_no % len(boss_anahtarlari)]
        bv["hafta"] = bu_hafta
        bv["boss_id"] = varsayilan_boss
        bv["hasar"] = 0
        bv["yenildi"] = False
        degisti = True

    bilgi["boss_verisi"] = bv
    return degisti

def envanter_hazirla(bilgi):
    env = bilgi.get("envanter")
    degisti = False
    if not isinstance(env, dict):
        env = {}
        degisti = True

    varsayilan = {
        "seri_dondurucu": 0,
        "xp_iksiri_2x": 0,
        "kritik_parsomen": 0,
        "aktif_2x_xp": False,
        "aktif_kritik": False,
        "rozet_ikonlar": [],
        "aktif_ikon": ""
    }
    for k, v in varsayilan.items():
        if k not in env or env[k] is None:
            env[k] = v
            degisti = True

    bilgi["envanter"] = env
    return degisti

def sosyal_veri_hazirla(bilgi):
    sv = bilgi.get("sosyal_veri")
    bu_hafta = hafta_anahtari()
    degisti = False
    if not isinstance(sv, dict):
        sv = {}
        degisti = True

    if sv.get("hafta") != bu_hafta:
        sv["hafta"] = bu_hafta
        sv["haftalik_xp"] = 0
        degisti = True

    varsayilan = {
        "haftalik_xp": 0,
        "duello_galibiyet": 0,
        "duello_maglubiyet": 0,
        "durtmeler": [],
        "kombo3_tarih": None,
        "kombo4_tarih": None,
        "pomodoro": None,
        "aktif_odak_bonus": 0.0,
        "toplam_odak_dk": 0
    }
    for k, v in varsayilan.items():
        if k not in sv:
            sv[k] = v
            degisti = True
        elif k in ("haftalik_xp", "duello_galibiyet", "duello_maglubiyet", "durtmeler", "aktif_odak_bonus", "toplam_odak_dk") and sv[k] is None:
            sv[k] = v
            degisti = True

    bilgi["sosyal_veri"] = sv
    return degisti

def kullanici_alanlarini_dogrula(bilgi):
    degisti = False
    varsayilanlar = {
        "todos": [],
        "stats": {"STR": 0, "INT": 0, "VIT": 0, "DIS": 0},
        "streak": 0,
        "son_gorev_tarihi": None,
        "hakem_kisiligi": "😎 Mizahi / Alaycı Hakem",
        "gecmis": [],
        "foto_hashleri": [],
        "klan_kodu": None,
        "boss_verisi": {},
        "altin": 0,
        "envanter": {},
        "sosyal_veri": {}
    }
    for anahtar, deger in varsayilanlar.items():
        if anahtar not in bilgi or (anahtar not in ("klan_kodu", "son_gorev_tarihi") and bilgi[anahtar] is None):
            bilgi[anahtar] = deger
            degisti = True
    if boss_verisi_hazirla(bilgi):
        degisti = True
    if envanter_hazirla(bilgi):
        degisti = True
    if sosyal_veri_hazirla(bilgi):
        degisti = True
    return degisti

def yerel_db_yukle():
    if not os.path.exists(DB_DOSYASI):
        return {}
    with open(DB_DOSYASI, "r", encoding="utf-8") as f:
        veriler = json.load(f)
        for b in veriler.values():
            kullanici_alanlarini_dogrula(b)
        return veriler

def yerel_db_kaydet(veriler):
    with open(DB_DOSYASI, "w", encoding="utf-8") as f:
        json.dump(veriler, f, ensure_ascii=False, indent=4)

def kullanici_tek_getir(email):
    """Sadece giriş yapan veya istenen tek oyuncunun tam satırını çeker."""
    if supabase is not None:
        try:
            yanit = supabase.table("kullanicilar").select("*").eq("email", email).limit(1).execute()
            if yanit.data:
                satir = yanit.data[0]
                bilgi = {k: v for k, v in satir.items() if k != "email"}
                kullanici_alanlarini_dogrula(bilgi)
                return bilgi
            return None
        except Exception as e:
            st.error(f"Supabase okuma hatası: {e}")
            return None

    veriler = yerel_db_yukle()
    return veriler.get(email)

def ozet_kullanicilari_yukle():
    """Liderlik tablosu, klan ve düello için şifre ve geçmiş olmadan hafif özet çeker."""
    if supabase is not None:
        try:
            yanit = supabase.table("kullanicilar").select(OZET_SUTUNLAR).execute()
            veriler = {}
            for satir in (yanit.data or []):
                email = satir["email"]
                bilgi = {k: v for k, v in satir.items() if k != "email"}
                kullanici_alanlarini_dogrula(bilgi)
                veriler[email] = bilgi
            return veriler
        except Exception as e:
            st.error(f"Supabase özet okuma hatası: {e}")
            return {}

    return yerel_db_yukle()

def kullanici_kaydet(email, bilgi):
    """Aktif kullanıcının tüm alanlarını kaydeder."""
    if supabase is not None:
        kayit = {
            "email": email,
            "ad": bilgi["ad"],
            "sifre": bilgi["sifre"],
            "xp": bilgi["xp"],
            "todos": bilgi.get("todos", []),
            "stats": bilgi.get("stats", {"STR": 0, "INT": 0, "VIT": 0, "DIS": 0}),
            "streak": bilgi.get("streak", 0),
            "son_gorev_tarihi": bilgi.get("son_gorev_tarihi"),
            "hakem_kisiligi": bilgi.get("hakem_kisiligi", "😎 Mizahi / Alaycı Hakem"),
            "gecmis": bilgi.get("gecmis", []),
            "foto_hashleri": bilgi.get("foto_hashleri", []),
            "klan_kodu": bilgi.get("klan_kodu"),
            "boss_verisi": bilgi.get("boss_verisi", {}),
            "altin": bilgi.get("altin", 0),
            "envanter": bilgi.get("envanter", {}),
            "sosyal_veri": bilgi.get("sosyal_veri", {})
        }
        supabase.table("kullanicilar").upsert(kayit).execute()
    else:
        tum = yerel_db_yukle()
        tum[email] = bilgi
        yerel_db_kaydet(tum)

def kullanici_alan_guncelle(email, guncel_alanlar):
    """Başka bir oyuncunun (veya sadece belirli sütunların) verisini diğer alanları ezmeden günceller."""
    if supabase is not None:
        supabase.table("kullanicilar").update(guncel_alanlar).eq("email", email).execute()
    else:
        tum = yerel_db_yukle()
        if email in tum:
            tum[email].update(guncel_alanlar)
            yerel_db_kaydet(tum)

def tekrarlayan_gorevleri_guncelle(bilgi, bugun):
    bugun_iso = bugun.isoformat()
    haftanin_gunu = bugun.weekday()
    degisti = False

    for todo in bilgi.get("todos", []):
        tekrar = todo.get("tekrar", "yok")
        if tekrar == "yok":
            continue

        bugun_aktif = (
            tekrar == "her_gun"
            or (tekrar == "hafta_ici" and haftanin_gunu < 5)
            or (tekrar == "haftada_3" and haftanin_gunu in (0, 2, 4))
        )

        son_t = todo.get("son_tamamlanma")
        if bugun_aktif and son_t != bugun_iso:
            if todo.get("tamamlandi"):
                todo["tamamlandi"] = False
                degisti = True
            if todo.get("tarih") != bugun_iso:
                todo["tarih"] = bugun_iso
                degisti = True

    return degisti

def klanlari_yukle():
    if supabase is not None:
        try:
            yanit = supabase.table("klanlar").select("*").execute()
            sonuc = {}
            for satir in (yanit.data or []):
                if satir.get("akis") is None:
                    satir["akis"] = []
                sonuc[satir["kod"]] = satir
            return sonuc
        except Exception:
            return {}

    if not os.path.exists(KLAN_DOSYASI):
        return {}
    with open(KLAN_DOSYASI, "r", encoding="utf-8") as f:
        veriler = json.load(f)
        for k in veriler.values():
            if "akis" not in k or k["akis"] is None:
                k["akis"] = []
        return veriler

def klan_kaydet(klan_obj, tum_klanlar):
    if supabase is not None:
        supabase.table("klanlar").upsert(klan_obj).execute()
    else:
        with open(KLAN_DOSYASI, "w", encoding="utf-8") as f:
            json.dump(tum_klanlar, f, ensure_ascii=False, indent=4)

def klan_akisi_ekle(klan_kodu, mesaj, tum_klanlar):
    if not klan_kodu or klan_kodu not in tum_klanlar:
        return
    klan = tum_klanlar[klan_kodu]
    if "akis" not in klan or not isinstance(klan["akis"], list):
        klan["akis"] = []
    klan["akis"].insert(0, {
        "zaman": datetime.now(TR_SAAT).strftime("%d.%m %H:%M"),
        "mesaj": mesaj
    })
    klan["akis"] = klan["akis"][:25]
    klan_kaydet(klan, tum_klanlar)

def duellolari_yukle():
    if supabase is not None:
        try:
            yanit = supabase.table("duellolar").select("*").execute()
            return yanit.data or []
        except Exception:
            return []

    if not os.path.exists(DUELLO_DOSYASI):
        return []
    with open(DUELLO_DOSYASI, "r", encoding="utf-8") as f:
        return json.load(f)

def duello_kaydet(duello_obj, tum_duellolar):
    if supabase is not None:
        try:
            supabase.table("duellolar").upsert(duello_obj).execute()
        except Exception as e:
            st.error(f"Düello kayıt hatası: {e}")
    else:
        bulundu = False
        for i, d in enumerate(tum_duellolar):
            if d["id"] == duello_obj["id"]:
                tum_duellolar[i] = duello_obj
                bulundu = True
                break
        if not bulundu:
            tum_duellolar.append(duello_obj)
        with open(DUELLO_DOSYASI, "w", encoding="utf-8") as f:
            json.dump(tum_duellolar, f, ensure_ascii=False, indent=4)

def yeni_klan_kodu_uret(mevcut_klanlar):
    karakterler = string.ascii_uppercase + string.digits
    for _ in range(20):
        kod = "XPL-" + "".join(random.choices(karakterler, k=4))
        if kod not in mevcut_klanlar:
            return kod
    return "XPL-" + str(uuid.uuid4())[:4].upper()

# --- 3. RPG, KOMBO, SERİ DONDURUCU, TAKVİM VE DÜELLO HESAPLAMALARI ---
def gorunen_ad(bilgi):
    ikon = bilgi.get("envanter", {}).get("aktif_ikon", "")
    return f"{ikon} {bilgi['ad']}" if ikon else bilgi["ad"]

def level_hesapla(toplam_xp):
    level = 1
    gereken_xp = 100
    kalan_xp = toplam_xp
    while kalan_xp >= gereken_xp:
        kalan_xp -= gereken_xp
        level += 1
        gereken_xp = round(gereken_xp * 1.15)
    return level, kalan_xp, gereken_xp

def seri_dondurucu_kontrol(bilgi):
    son_tarih = bilgi.get("son_gorev_tarihi")
    if not son_tarih or bilgi.get("streak", 0) <= 0:
        return False
    bugun = datetime.now(TR_SAAT).date()
    iki_gun_once = (bugun - timedelta(days=2)).isoformat()
    dun_str = (bugun - timedelta(days=1)).isoformat()

    if son_tarih == iki_gun_once and bilgi["envanter"].get("seri_dondurucu", 0) > 0:
        bilgi["envanter"]["seri_dondurucu"] -= 1
        bilgi["son_gorev_tarihi"] = dun_str
        return True
    return False

def aktif_streak_getir(bilgi):
    son_tarih = bilgi.get("son_gorev_tarihi")
    if not son_tarih:
        return 0
    bugun = datetime.now(TR_SAAT).date()
    bugun_str = bugun.isoformat()
    dun_str = (bugun - timedelta(days=1)).isoformat()
    if son_tarih in (bugun_str, dun_str):
        return bilgi.get("streak", 0)
    return 0

def streak_carpani(streak):
    if streak >= 30:
        return 1.5
    elif streak >= 14:
        return 1.35
    elif streak >= 7:
        return 1.2
    elif streak >= 3:
        return 1.1
    return 1.0

def streak_guncelle(bilgi):
    bugun = datetime.now(TR_SAAT).date()
    bugun_str = bugun.isoformat()
    dun_str = (bugun - timedelta(days=1)).isoformat()
    son_tarih = bilgi.get("son_gorev_tarihi")

    if son_tarih == bugun_str:
        pass
    elif son_tarih == dun_str:
        bilgi["streak"] = bilgi.get("streak", 0) + 1
    else:
        bilgi["streak"] = 1

    bilgi["son_gorev_tarihi"] = bugun_str
    return bilgi["streak"]

def bugunku_kolay_sayisi(bilgi):
    bugun_tr = datetime.now(TR_SAAT).strftime("%d.%m.%Y")
    sayac = 0
    for g in bilgi.get("gecmis", []):
        if g.get("tarih", "").startswith(bugun_tr) and g.get("zorluk") == "KOLAY":
            sayac += 1
    return sayac

def bugunku_tamamlanan_statlar(bilgi):
    bugun_tr = datetime.now(TR_SAAT).strftime("%d.%m.%Y")
    statlar = set()
    for g in bilgi.get("gecmis", []):
        if g.get("tarih", "").startswith(bugun_tr) and g.get("stat") in ("STR", "INT", "VIT", "DIS"):
            statlar.add(g["stat"])
    return statlar

def kolay_taban_xp_hesapla(bugunku_adet):
    tablo = [20, 15, 10, 5]
    if bugunku_adet < len(tablo):
        return tablo[bugunku_adet]
    return 2

def duello_skor_getir(bilgi, hedef_stat):
    if hedef_stat == "GENEL":
        return bilgi.get("xp", 0)
    return bilgi.get("stats", {}).get(hedef_stat, 0)

def biten_duellolari_sonuclandir(duellolar, kullanicilar_ozet, klanlar):
    simdi = datetime.now(TR_SAAT)
    degisenler = []

    for d in duellolar:
        if d.get("durum") != "AKTIF":
            continue
        try:
            bitis = datetime.fromisoformat(d["bitis_tarihi"])
            if bitis.tzinfo is None:
                bitis = bitis.replace(tzinfo=TR_SAAT)
        except Exception:
            continue

        if simdi >= bitis:
            e1, e2 = d["meydan_okuyan"], d["rakip"]
            if e1 not in kullanicilar_ozet or e2 not in kullanicilar_ozet:
                d["durum"] = "BITTI"
                duello_kaydet(d, duellolar)
                continue

            u1, u2 = kullanicilar_ozet[e1], kullanicilar_ozet[e2]
            stat = d.get("hedef_stat", "GENEL")
            fark1 = max(0, duello_skor_getir(u1, stat) - d.get("baslangic_skor_1", 0))
            fark2 = max(0, duello_skor_getir(u2, stat) - d.get("baslangic_skor_2", 0))
            odul = d.get("odul_altin", 60)

            d["durum"] = "BITTI"
            if fark1 > fark2:
                d["kazanan"] = e1
                u1["altin"] = u1.get("altin", 0) + odul
                u1["sosyal_veri"]["duello_galibiyet"] += 1
                u2["sosyal_veri"]["duello_maglubiyet"] += 1
                mesaj = f"⚔️ **{gorunen_ad(u1)}**, **{gorunen_ad(u2)}** karşısında 1v1 Düelloyu ({fark1}-{fark2}) kazandı! (+{odul} Altın)"
            elif fark2 > fark1:
                d["kazanan"] = e2
                u2["altin"] = u2.get("altin", 0) + odul
                u2["sosyal_veri"]["duello_galibiyet"] += 1
                u1["sosyal_veri"]["duello_maglubiyet"] += 1
                mesaj = f"⚔️ **{gorunen_ad(u2)}**, **{gorunen_ad(u1)}** karşısında 1v1 Düelloyu ({fark2}-{fark1}) kazandı! (+{odul} Altın)"
            else:
                d["kazanan"] = "BERABERE"
                yari = odul // 2
                u1["altin"] = u1.get("altin", 0) + yari
                u2["altin"] = u2.get("altin", 0) + yari
                mesaj = f"🤝 **{gorunen_ad(u1)}** ve **{gorunen_ad(u2)}** arasındaki 1v1 Düello berabere ({fark1}-{fark2}) bitti! (+{yari} Altın)"

            # Sadece altin ve sosyal_veri sütunlarını güvenle güncelle (diğer alanlar ezilmez)
            kullanici_alan_guncelle(e1, {"altin": u1["altin"], "sosyal_veri": u1["sosyal_veri"]})
            kullanici_alan_guncelle(e2, {"altin": u2["altin"], "sosyal_veri": u2["sosyal_veri"]})
            duello_kaydet(d, duellolar)
            if d.get("klan_kodu"):
                klan_akisi_ekle(d["klan_kodu"], mesaj, klanlar)
            degisenler.append(mesaj)

    return degisenler

# --- 4. PAYLAŞILABİLİR PNG RPG PROFİL KARTI ---
def kart_metin_temizle(metin):
    """Pillow fontlarında bozuk kutu çıkaran emojileri temizler, Türkçe harfleri korur."""
    temiz = re.sub(r"[^\w\sçğıöşüÇĞİÖŞÜ\-\.\,\+\/\(\)\:\!\#\&\%]", "", str(metin))
    return re.sub(r"\s+", " ", temiz).strip()

def font_yukle(boyut, kalin=False):
    adaylar = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
        ]
        if kalin
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
        ]
    )
    for yol in adaylar:
        if os.path.exists(yol):
            try:
                return ImageFont.truetype(yol, boyut)
            except Exception:
                pass
    return ImageFont.load_default()

def profil_karti_olustur(bilgi, level, kalan_xp, gereken_xp, streak, carpan, unvan, klan_adi=None):
    W, H = 960, 540
    img = Image.new("RGB", (W, H), (10, 15, 28))
    draw = ImageDraw.Draw(img)

    # Koyu uzay-neon arka plan gradyanı
    for y in range(H):
        r = int(9 + (y / H) * 10)
        g = int(14 + (y / H) * 12)
        b = int(28 + (y / H) * 18)
        draw.line([(0, y), (W, y)], fill=(r, g, b))

    # Dış çerçeve ve üst neon şerit
    draw.rounded_rectangle([(14, 14), (W - 14, H - 14)], radius=22, outline=(0, 212, 255), width=3)
    draw.rounded_rectangle([(20, 20), (W - 20, H - 20)], radius=18, outline=(30, 58, 95), width=1)
    draw.rectangle([(42, 34), (190, 39)], fill=(0, 212, 255))

    f_tag = font_yukle(15, kalin=True)
    f_ad = font_yukle(40, kalin=True)
    f_unvan = font_yukle(20, kalin=True)
    f_baslik = font_yukle(16, kalin=True)
    f_normal = font_yukle(16, kalin=False)
    f_kucuk = font_yukle(14, kalin=False)
    f_buyuk_sayi = font_yukle(26, kalin=True)

    # Üst Bilgi Satırı
    draw.text((42, 46), "XPLENS  //  RPG OYUNCU KARTI", fill=(0, 212, 255), font=f_tag)
    tarih_metin = datetime.now(TR_SAAT).strftime("%d.%m.%Y")
    sag_ust = f"KLAN: {kart_metin_temizle(klan_adi).upper()}  |  {tarih_metin}" if klan_adi else tarih_metin
    draw.text((W - 42, 46), sag_ust, fill=(148, 163, 184), font=f_kucuk, anchor="ra")

    # Oyuncu Adı ve Unvan
    temiz_ad = kart_metin_temizle(bilgi["ad"]) or "Oyuncu"
    temiz_unvan = kart_metin_temizle(unvan)
    draw.text((42, 80), temiz_ad, fill=(248, 250, 252), font=f_ad)
    draw.text((42, 132), temiz_unvan.upper(), fill=(251, 191, 36), font=f_unvan)

    # Level Rozeti (Sağ Üst)
    draw.rounded_rectangle([(W - 210, 82), (W - 42, 152)], radius=16, fill=(17, 34, 64), outline=(0, 212, 255), width=2)
    draw.text((W - 126, 98), "SEVIYE", fill=(148, 163, 184), font=f_kucuk, anchor="ma")
    draw.text((W - 126, 117), f"LVL {level}", fill=(0, 212, 255), font=f_buyuk_sayi, anchor="ma")

    # Level XP İlerleme Çubuğu
    bar_x1, bar_y1, bar_x2, bar_y2 = 42, 174, W - 42, 196
    draw.rounded_rectangle([(bar_x1, bar_y1), (bar_x2, bar_y2)], radius=10, fill=(30, 41, 59))
    oran = min(max(kalan_xp / max(gereken_xp, 1), 0.03), 1.0)
    dolgu_x2 = int(bar_x1 + (bar_x2 - bar_x1) * oran)
    draw.rounded_rectangle([(bar_x1, bar_y1), (dolgu_x2, bar_y2)], radius=10, fill=(0, 212, 255))
    draw.text(
        (W - 42, 202),
        f"Sonraki Seviye: {kalan_xp} / {gereken_xp} XP (Toplam {bilgi['xp']} XP)",
        fill=(148, 163, 184),
        font=f_kucuk,
        anchor="ra"
    )

    # Sol Panel: 4 RPG Stat Çubuğu
    draw.rounded_rectangle([(42, 232), (500, 466)], radius=16, fill=(15, 23, 42), outline=(51, 65, 85), width=1)
    draw.text((62, 248), "KARAKTER STATLARI", fill=(203, 213, 225), font=f_baslik)

    stats = bilgi.get("stats", {"STR": 0, "INT": 0, "VIT": 0, "DIS": 0})
    maks_stat = max(max(stats.values()), 100)
    stat_ayarlari = [
        ("STR  (Guc)", stats.get("STR", 0), (239, 68, 68)),
        ("INT  (Zeka)", stats.get("INT", 0), (56, 189, 248)),
        ("VIT  (Saglik)", stats.get("VIT", 0), (34, 197, 94)),
        ("DIS  (Disiplin)", stats.get("DIS", 0), (168, 85, 247)),
    ]

    for idx, (etiket, deger, renk) in enumerate(stat_ayarlari):
        sy = 285 + idx * 43
        draw.text((62, sy), etiket, fill=(226, 232, 240), font=f_normal)
        draw.text((480, sy), f"{deger} XP", fill=renk, font=f_baslik, anchor="ra")
        draw.rounded_rectangle([(62, sy + 23), (480, sy + 34)], radius=5, fill=(30, 41, 59))
        s_oran = min(deger / maks_stat, 1.0)
        if s_oran > 0:
            sx2 = max(62 + 10, int(62 + (480 - 62) * s_oran))
            draw.rounded_rectangle([(62, sy + 23), (sx2, sy + 34)], radius=5, fill=renk)

    # Sağ Panel: 4 Metrik Kutusu (2x2 Grid)
    sv = bilgi.get("sosyal_veri", {})
    bv = bilgi.get("boss_verisi", {})
    rozet_sayisi = len(bv.get("rozetler", []))

    kutular = [
        ("GUNLUK SERI", f"{streak} Gun", f"{carpan}x XP Carpani", (249, 115, 22)),
        ("DUELLO ARENASI", f"{sv.get('duello_galibiyet', 0)}G / {sv.get('duello_maglubiyet', 0)}M", f"Haftalik: +{sv.get('haftalik_xp', 0)} XP", (56, 189, 248)),
        ("ALTIN & ODAK", f"{bilgi.get('altin', 0)} Altin", f"Odak: {sv.get('toplam_odak_dk', 0)} dk", (250, 204, 21)),
        ("BOSS ZAFERLERI", f"{rozet_sayisi} Rozet", f"Bu hafta: {bv.get('hasar', 0)} HP", (192, 132, 252)),
    ]

    for idx, (baslik, ana_deger, alt_not, renk) in enumerate(kutular):
        kol = idx % 2
        sat = idx // 2
        kx1 = 520 + kol * 204
        ky1 = 232 + sat * 122
        kx2 = kx1 + 194
        ky2 = ky1 + 112
        draw.rounded_rectangle([(kx1, ky1), (kx2, ky2)], radius=14, fill=(15, 23, 42), outline=(51, 65, 85), width=1)
        draw.rectangle([(kx1 + 14, ky1 + 14), (kx1 + 18, ky1 + 42)], fill=renk)
        draw.text((kx1 + 26, ky1 + 14), baslik, fill=(148, 163, 184), font=f_kucuk)
        draw.text((kx1 + 26, ky1 + 42), ana_deger, fill=(248, 250, 252), font=f_buyuk_sayi)
        draw.text((kx1 + 26, ky1 + 80), alt_not, fill=renk, font=f_kucuk)

    # Alt Bilgi Şeridi
    draw.line([(42, 484), (W - 42, 484)], fill=(30, 41, 59), width=1)
    rozetler_temiz = list(dict.fromkeys([kart_metin_temizle(r) for r in bv.get("rozetler", []) if kart_metin_temizle(r)]))
    rozet_satiri = "Rozetler: " + " | ".join(rozetler_temiz[:3]) if rozetler_temiz else "Gorevlerini yapay zekaya kanitla, karakterini gelistir."
    draw.text((42, 496), rozet_satiri, fill=(148, 163, 184), font=f_kucuk)
    draw.text((W - 42, 496), "xplens.streamlit.app", fill=(0, 212, 255), font=f_baslik, anchor="ra")

    cikti = io.BytesIO()
    img.save(cikti, format="PNG")
    return cikti.getvalue()

def pomodoro_sayac_html(bitis_ms, gorev_etiket, bonus_etiket):
    temiz_gorev = gorev_etiket.replace("<", "&lt;").replace(">", "&gt;")
    return f"""
    <div style="
        background: linear-gradient(135deg, #111827 0%, #1e293b 100%);
        border: 2px solid #00D4FF;
        border-radius: 16px;
        padding: 24px;
        text-align: center;
        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
        color: #f8fafc;
        box-shadow: 0 0 24px rgba(0, 212, 255, 0.18);
    ">
        <div style="font-size: 14px; color: #94a3b8; margin-bottom: 6px;">
            🎯 Odak Hedefi: <b style="color: #e2e8f0;">{temiz_gorev}</b> &nbsp;•&nbsp; Ödül: <b style="color: #38bdf8;">{bonus_etiket}</b>
        </div>
        <div id="xpl-timer" style="font-size: 64px; font-weight: 800; letter-spacing: 3px; color: #00D4FF; margin: 10px 0;">
            --:--
        </div>
        <div id="xpl-status" style="font-size: 14px; color: #cbd5e1;">
            🔥 Odağını bozma, süre dolunca alttaki butondan bonusunu kap!
        </div>
    </div>
    <script>
        const targetTime = {bitis_ms};
        function updateTimer() {{
            const now = Date.now();
            const diff = targetTime - now;
            const el = document.getElementById("xpl-timer");
            const st = document.getElementById("xpl-status");
            if (diff <= 0) {{
                el.innerText = "00:00";
                el.style.color = "#39d353";
                st.innerText = "🎉 SÜRE DOLDU! Şimdi alttaki 'Odak Bonusunu Kap' butonuna bas!";
                st.style.color = "#39d353";
                return;
            }}
            const mins = Math.floor(diff / 60000);
            const secs = Math.floor((diff % 60000) / 1000);
            el.innerText = String(mins).padStart(2, '0') + ":" + String(secs).padStart(2, '0');
        }}
        updateTimer();
        setInterval(updateTimer, 1000);
    </script>
    """

def gecmis_tarih_ozeti(gecmis):
    ozet = {}
    for g in gecmis:
        tarih_str = g.get("tarih", "")
        if len(tarih_str) < 10:
            continue
        try:
            gun_obj = datetime.strptime(tarih_str[:10], "%d.%m.%Y").date()
            iso = gun_obj.isoformat()
            if iso not in ozet:
                ozet[iso] = {"adet": 0, "xp": 0, "gorevler": []}
            ozet[iso]["adet"] += 1
            ozet[iso]["xp"] += g.get("xp", 0)
            ozet[iso]["gorevler"].append(g)
        except ValueError:
            continue
    return ozet

def isi_haritasi_ciz(gunluk_ozet, bugun):
    bu_hafta_pzt = bugun - timedelta(days=bugun.weekday())
    baslangic = bu_hafta_pzt - timedelta(weeks=11)

    z_matris = [[None for _ in range(12)] for _ in range(7)]
    hover_matris = [["" for _ in range(12)] for _ in range(7)]
    x_etiketler = []

    for hafta_idx in range(12):
        hafta_pzt = baslangic + timedelta(weeks=hafta_idx)
        x_etiketler.append(hafta_pzt.strftime("%d %b"))
        for gun_idx in range(7):
            tarih_obj = hafta_pzt + timedelta(days=gun_idx)
            if tarih_obj > bugun:
                z_matris[gun_idx][hafta_idx] = None
                hover_matris[gun_idx][hafta_idx] = ""
            else:
                iso = tarih_obj.isoformat()
                veri = gunluk_ozet.get(iso, {"adet": 0, "xp": 0})
                z_matris[gun_idx][hafta_idx] = min(veri["adet"], 4)
                hover_matris[gun_idx][hafta_idx] = (
                    f"<b>{tarih_obj.strftime('%d.%m.%Y')}</b><br>"
                    f"Görev: {veri['adet']}<br>"
                    f"XP: +{veri['xp']} XP"
                )

    fig = go.Figure(
        data=go.Heatmap(
            z=z_matris,
            x=x_etiketler,
            y=TR_GUNLER,
            text=hover_matris,
            hoverinfo="text",
            zmin=0,
            zmax=4,
            xgap=4,
            ygap=4,
            showscale=False,
            colorscale=[
                [0.0, "#1e222a"],
                [0.25, "#0e4429"],
                [0.5, "#006d32"],
                [0.75, "#26a641"],
                [1.0, "#39d353"]
            ]
        )
    )
    fig.update_layout(
        yaxis=dict(autorange="reversed", showgrid=False, zeroline=False),
        xaxis=dict(showgrid=False, zeroline=False, side="top"),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=35, r=10, t=30, b=10),
        height=230
    )
    return fig

def aylik_takvim_html(yil, ay, gunluk_ozet, todos, bugun, secili_gun):
    planli_gunler = {}
    for t in todos:
        t_tarih = t.get("tarih")
        if t_tarih and not t.get("tamamlandi"):
            planli_gunler[t_tarih] = planli_gunler.get(t_tarih, 0) + 1

    haftalar = calendar.monthcalendar(yil, ay)
    html = """
    <style>
        .xpl-cal { width: 100%; border-collapse: separate; border-spacing: 6px; table-layout: fixed; }
        .xpl-cal th { text-align: center; padding: 6px; color: #9ca3af; font-size: 13px; font-weight: 600; }
        .xpl-cal td {
            height: 68px; vertical-align: top; padding: 6px; border-radius: 8px;
            background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.08);
            font-size: 13px;
        }
        .xpl-cal td.bos { background: transparent; border: none; }
        .xpl-cal td.aktif { background: rgba(16, 185, 129, 0.16); border-color: rgba(16, 185, 129, 0.45); }
        .xpl-cal td.yogun { background: rgba(34, 197, 94, 0.30); border-color: rgba(57, 211, 83, 0.75); }
        .xpl-cal td.bugun { border: 2px solid #00D4FF !important; }
        .xpl-cal td.secili { box-shadow: 0 0 0 2px #f59e0b inset; }
        .xpl-gun-no { font-weight: 700; font-size: 14px; }
        .xpl-etiket { font-size: 11px; margin-top: 4px; color: #d1d5db; line-height: 1.25; }
    </style>
    <table class="xpl-cal">
        <thead><tr>
    """
    for g in TR_GUNLER:
        html += f"<th>{g}</th>"
    html += "</tr></thead><tbody>"

    for hafta in haftalar:
        html += "<tr>"
        for gun_no in hafta:
            if gun_no == 0:
                html += '<td class="bos"></td>'
            else:
                tarih_obj = date(yil, ay, gun_no)
                iso = tarih_obj.isoformat()
                ozet = gunluk_ozet.get(iso)
                plan_adet = planli_gunler.get(iso, 0)

                siniflar = []
                if ozet and ozet["adet"] >= 3:
                    siniflar.append("yogun")
                elif ozet and ozet["adet"] > 0:
                    siniflar.append("aktif")
                if tarih_obj == bugun:
                    siniflar.append("bugun")
                if tarih_obj == secili_gun:
                    siniflar.append("secili")

                detaylar = []
                if ozet and ozet["adet"] > 0:
                    ikon = "🔥" if ozet["adet"] >= 3 else "🟢"
                    detaylar.append(f"{ikon} {ozet['adet']} ({ozet['xp']} XP)")
                if plan_adet > 0:
                    detaylar.append(f"📌 {plan_adet} plan")

                etiket_html = "<br>".join(detaylar)
                html += (
                    f'<td class="{" ".join(siniflar)}">'
                    f'<div class="xpl-gun-no">{gun_no}</div>'
                    f'<div class="xpl-etiket">{etiket_html}</div>'
                    f'</td>'
                )
        html += "</tr>"

    html += "</tbody></table>"
    return html

def unvan_hesapla(stats):
    toplam = sum(stats.values())
    if toplam == 0:
        return "🌱 Çaylak Maceracı"

    en_yuksek = max(stats.values())
    en_dusuk = min(stats.values())

    if en_dusuk > 0 and (en_yuksek / en_dusuk) <= 1.4 and toplam >= 200:
        return "👑 Gölge Hükümdar"

    baskin = max(stats, key=stats.get)
    if baskin == "STR":
        return "🔥 Titan" if en_yuksek >= 500 else "⚔️ Demir İrade"
    elif baskin == "INT":
        return "⚡ Bilge Mimar" if en_yuksek >= 500 else "🧠 Baş Stratejist"
    elif baskin == "VIT":
        return "🌿 Ölümsüz" if en_yuksek >= 500 else "🛡️ Canlılık Muhafızı"
    else:
        return "🏛️ Stoacı Lider" if en_yuksek >= 500 else "⏳ Düzen Efendisi"

def cevabi_ayristir(metin):
    durum = "RED"
    zorluk = "ORTA"
    stat = "DIS"
    aciklama = metin

    for satir in metin.splitlines():
        temiz = satir.strip().replace("**", "")
        ust = temiz.upper()
        if ust.startswith("DURUM:"):
            durum = "ONAY" if "ONAY" in ust else "RED"
        elif ust.startswith("ZORLUK:"):
            if "KOLAY" in ust:
                zorluk = "KOLAY"
            elif "ZOR" in ust:
                zorluk = "ZOR"
            else:
                zorluk = "ORTA"
        elif ust.startswith("STAT:"):
            for s in ("STR", "INT", "VIT", "DIS"):
                if s in ust:
                    stat = s
                    break
        elif ust.startswith("ACIKLAMA:") or ust.startswith("AÇIKLAMA:"):
            aciklama = temiz.split(":", 1)[-1].strip()

    return durum, zorluk, stat, aciklama

def liderlik_tablosu_olustur(oyuncu_sozlugu, aktif_email, haftalik_mod=False):
    bu_hafta = hafta_anahtari()

    def siralama_puani(item):
        b = item[1]
        if haftalik_mod:
            sv = b.get("sosyal_veri", {})
            return sv.get("haftalik_xp", 0) if sv.get("hafta") == bu_hafta else 0
        return b["xp"]

    sirali_liste = sorted(oyuncu_sozlugu.items(), key=siralama_puani, reverse=True)
    tablo_verisi = []
    for sira, (email, bilgi) in enumerate(sirali_liste, start=1):
        kullanici_alanlarini_dogrula(bilgi)
        if sira == 1:
            madalya = "🥇 1."
        elif sira == 2:
            madalya = "🥈 2."
        elif sira == 3:
            madalya = "🥉 3."
        else:
            madalya = f"#{sira}"

        k_level, _, _ = level_hesapla(bilgi["xp"])
        k_unvan = unvan_hesapla(bilgi["stats"])
        k_streak = aktif_streak_getir(bilgi)
        ad_temel = gorunen_ad(bilgi)
        ad_gosterim = f"{ad_temel} (Sen)" if email == aktif_email else ad_temel
        sv = bilgi.get("sosyal_veri", {})
        wl = f"{sv.get('duello_galibiyet', 0)}G / {sv.get('duello_maglubiyet', 0)}M"

        if haftalik_mod:
            h_xp = sv.get("haftalik_xp", 0) if sv.get("hafta") == bu_hafta else 0
            tablo_verisi.append({
                "Sıra": madalya,
                "Oyuncu": ad_gosterim,
                "Unvan": k_unvan,
                "Haftalık XP": f"{h_xp} XP",
                "Düello": wl,
                "Seri": f"🔥 {k_streak} gün"
            })
        else:
            tablo_verisi.append({
                "Sıra": madalya,
                "Oyuncu": ad_gosterim,
                "Unvan": k_unvan,
                "Level": f"Level {k_level}",
                "Toplam XP": f"{bilgi['xp']} XP",
                "Düello": wl,
                "Seri": f"🔥 {k_streak} gün"
            })
    return tablo_verisi

# --- 5. OTURUM KONTROLÜ ---
if "aktif_kullanici" not in st.session_state:
    st.session_state.aktif_kullanici = None
if "secili_todo_id" not in st.session_state:
    st.session_state.secili_todo_id = None

# --- 6. GİRİŞ YAP / KAYIT OL EKRANI (HAFİF TEK SORGULU) ---
if st.session_state.aktif_kullanici is None:
    st.title("🔐 XPLens'e Hoş Geldin")
    st.write("Görevlerini yapay zekaya kanıtla, rutinlerini kur, odak seanslarıyla kombo yap ve zirveye çık!")

    if supabase is not None:
        st.caption("☁️ Bulut veritabanı aktif (Hızlı & RLS Korumalı Mod).")
    else:
        st.caption("💾 Yerel mod aktif (Supabase Secrets ayarlanmamış).")

    sekme_giris, sekme_kayit = st.tabs(["Giriş Yap", "Kayıt Ol"])

    with sekme_giris:
        giris_email = st.text_input("Gmail / E-posta Adresi", key="giris_email").strip().lower()
        giris_sifre = st.text_input("Şifre", type="password", key="giris_sifre")

        if st.button("Giriş Yap"):
            hesap = kullanici_tek_getir(giris_email) if giris_email else None
            if hesap:
                dogru_mu, yukselt_mi = sifre_dogrula(giris_sifre, hesap.get("sifre", ""))
                if dogru_mu:
                    if yukselt_mi:
                        yeni_hash = sifre_hashle(giris_sifre)
                        kullanici_alan_guncelle(giris_email, {"sifre": yeni_hash})
                    st.session_state.aktif_kullanici = giris_email
                    st.rerun()
                else:
                    st.error("E-posta veya şifre hatalı!")
            else:
                st.error("E-posta veya şifre hatalı!")

    with sekme_kayit:
        kayit_ad = st.text_input("Kullanıcı Adın (Örn: Said)", key="kayit_ad").strip()
        kayit_email = st.text_input("Gmail / E-posta Adresi", key="kayit_email").strip().lower()
        kayit_sifre = st.text_input("Şifre Belirle", type="password", key="kayit_sifre")

        if st.button("Kayıt Ol"):
            if not kayit_email or not kayit_sifre or not kayit_ad:
                st.warning("Lütfen tüm alanları doldur.")
            elif "@" not in kayit_email:
                st.warning("Lütfen geçerli bir e-posta adresi gir.")
            elif len(kayit_sifre) < 4:
                st.warning("Şifren en az 4 karakter olmalı.")
            elif kullanici_tek_getir(kayit_email) is not None:
                st.error("Bu e-posta adresi zaten kayıtlı!")
            else:
                yeni_hesap = {
                    "ad": kayit_ad,
                    "sifre": sifre_hashle(kayit_sifre),
                    "xp": 0,
                    "todos": [],
                    "stats": {"STR": 0, "INT": 0, "VIT": 0, "DIS": 0},
                    "streak": 0,
                    "son_gorev_tarihi": None,
                    "hakem_kisiligi": "😎 Mizahi / Alaycı Hakem",
                    "gecmis": [],
                    "foto_hashleri": [],
                    "klan_kodu": None,
                    "boss_verisi": {},
                    "altin": 30,
                    "envanter": {},
                    "sosyal_veri": {}
                }
                kullanici_alanlarini_dogrula(yeni_hesap)
                kullanici_kaydet(kayit_email, yeni_hesap)
                st.success("Hesabın oluşturuldu (+30 Hoş Geldin Altını eklendi)! Şimdi 'Giriş Yap' sekmesinden giriş yapabilirsin.")

    st.stop()

# --- 7. ANA UYGULAMA (HAFİF ÖZET + TEK TAM KULLANICI) ---
aktif_email = st.session_state.aktif_kullanici
kullanici_bilgisi = kullanici_tek_getir(aktif_email)
if kullanici_bilgisi is None:
    st.session_state.aktif_kullanici = None
    st.rerun()

kullanicilar_ozet = ozet_kullanicilari_yukle()
kullanicilar_ozet[aktif_email] = kullanici_bilgisi
klanlar = klanlari_yukle()
duellolar = duellolari_yukle()

bugun_tarih = datetime.now(TR_SAAT).date()
bugun_iso = bugun_tarih.isoformat()

degisti_mi = kullanici_alanlarini_dogrula(kullanici_bilgisi)
seri_kurtarildi = seri_dondurucu_kontrol(kullanici_bilgisi)
rutin_yenilendi = tekrarlayan_gorevleri_guncelle(kullanici_bilgisi, bugun_tarih)
if degisti_mi or seri_kurtarildi or rutin_yenilendi:
    kullanici_kaydet(aktif_email, kullanici_bilgisi)

yeni_biten_duellolar = biten_duellolari_sonuclandir(duellolar, kullanicilar_ozet, klanlar)

mevcut_xp = kullanici_bilgisi["xp"]
mevcut_altin = kullanici_bilgisi.get("altin", 0)
envanter = kullanici_bilgisi["envanter"]
sosyal_veri = kullanici_bilgisi["sosyal_veri"]
level, kalan_xp, gereken_xp = level_hesapla(mevcut_xp)
guncel_streak = aktif_streak_getir(kullanici_bilgisi)
carpan = streak_carpani(guncel_streak)
unvan = unvan_hesapla(kullanici_bilgisi["stats"])
bugunku_kolay = bugunku_kolay_sayisi(kullanici_bilgisi)
siradaki_kolay_xp = kolay_taban_xp_hesapla(bugunku_kolay)
bugun_stat_set = bugunku_tamamlanan_statlar(kullanici_bilgisi)
aktif_odak_bonus = float(sosyal_veri.get("aktif_odak_bonus", 0.0))

aktif_klan_kodu = kullanici_bilgisi.get("klan_kodu")
aktif_klan = klanlar.get(aktif_klan_kodu) if aktif_klan_kodu else None

boss_verisi = kullanici_bilgisi["boss_verisi"]
aktif_boss = HAFTALIK_BOSSLAR[boss_verisi["boss_id"]]

with st.sidebar:
    st.subheader(f"👤 {gorunen_ad(kullanici_bilgisi)}")
    st.caption(f"**{unvan}**")
    st.caption(f"🪙 **{mevcut_altin} Altın** • ❄️ **{envanter['seri_dondurucu']}** Dondurucu")
    st.caption(f"🍅 Toplam Odak: **{sosyal_veri.get('toplam_odak_dk', 0)} dk**")
    if aktif_klan:
        st.caption(f"🛡️ Klan: **{aktif_klan['ad']}** (`{aktif_klan_kodu}`)")
    st.caption(f"📧 {aktif_email}")
    st.caption("☁️ Bulut DB: Hızlı & Güvenli" if supabase else "💾 Yerel JSON Modu")
    st.divider()

    kisilik_listesi = list(HAKEM_KISILIKLERI.keys())
    mevcut_kisilik = kullanici_bilgisi.get("hakem_kisiligi", kisilik_listesi[0])
    if mevcut_kisilik not in kisilik_listesi:
        mevcut_kisilik = kisilik_listesi[0]

    secilen_kisilik = st.selectbox(
        "🎭 Hakem Kişiliği",
        kisilik_listesi,
        index=kisilik_listesi.index(mevcut_kisilik)
    )
    if secilen_kisilik != kullanici_bilgisi["hakem_kisiligi"]:
        kullanici_bilgisi["hakem_kisiligi"] = secilen_kisilik
        kullanici_alan_guncelle(aktif_email, {"hakem_kisiligi": secilen_kisilik})

    st.divider()

    if not SABIT_API_KEY:
        api_key = st.text_input("🔑 Gemini API Key", type="password", help="aistudio.google.com adresinden alabilirsin.")
    else:
        api_key = SABIT_API_KEY

    if st.button("🚪 Çıkış Yap"):
        st.session_state.aktif_kullanici = None
        st.session_state.secili_todo_id = None
        st.rerun()

st.title("XPLens: Yapay Zeka Hakemi 🎯")

# --- BİLDİRİM BANTLARI ---
if seri_kurtarildi:
    st.info("❄️ **Seri Dondurucun otomatik devreye girdi!** Dün görev kaçırdın ama serin bozulmadan korundu.")

for b_mesaj in yeni_biten_duellolar:
    st.success(b_mesaj)

durtmeler = sosyal_veri.get("durtmeler", [])
if durtmeler:
    durtme_isimleri = ", ".join(list(dict.fromkeys([d["kimden"] for d in durtmeler])))
    dc1, dc2 = st.columns([4, 1])
    dc1.warning(f"👉 **{durtme_isimleri}** seni dürttü: Bugün henüz görev yapmadın, serin yanmak üzere!")
    if dc2.button("Gördüm 👍", use_container_width=True):
        sosyal_veri["durtmeler"] = []
        kullanici_alan_guncelle(aktif_email, {"sosyal_veri": sosyal_veri})
        st.rerun()

bekleyen_duellolar = [d for d in duellolar if d.get("rakip") == aktif_email and d.get("durum") == "BEKLIYOR"]
if bekleyen_duellolar:
    st.info(f"⚔️ Sana gelen **{len(bekleyen_duellolar)} adet 1v1 Düello** meydan okuması var! **🏆 Arena & Klan** sekmesine bak.")

col1, col2, col3, col4 = st.columns(4)
col1.metric("🏅 Level", f"Level {level}", unvan)
col2.metric("✨ Toplam XP", f"{mevcut_xp} XP", f"Bu hafta: +{sosyal_veri['haftalik_xp']}")
col3.metric("🪙 Altın", f"{mevcut_altin}", f"❄️ {envanter['seri_dondurucu']} Dondurucu")
col4.metric("🔥 Günlük Seri", f"{guncel_streak} Gün", f"{carpan}x Çarpan")

st.progress(
    min(kalan_xp / gereken_xp, 1.0),
    text=f"Level {level + 1} için: {kalan_xp} / {gereken_xp} XP ({gereken_xp - kalan_xp} XP kaldı)"
)
st.divider()

# --- 8. SEKMELER ---
tab_gorev, tab_odak, tab_takvim, tab_boss, tab_dukkan, tab_profil, tab_lig = st.tabs([
    "📝 Görev & To-Do",
    "⏱️ Odak",
    "📅 Takvim",
    "⚔️ Boss",
    "🛒 Dükkan",
    "📊 Profil",
    "🏆 Arena & Klan"
])

with tab_gorev:
    # --- GÜNLÜK STAT KOMBOSU BARI ---
    stat_rozetleri = "  •  ".join([
        f"✅ **{s}**" if s in bugun_stat_set else f"⬜ {s}"
        for s in ("STR", "INT", "VIT", "DIS")
    ])
    kombo_sayi = len(bugun_stat_set)
    if kombo_sayi >= 4:
        st.success(f"🌈 **KUSURSUZ GÜN (4/4 KOMBO TAMAMLANDI!)** — {stat_rozetleri}")
    elif kombo_sayi == 3:
        st.info(f"🔥 **Üçlü Kombo Tamamlandı (+40 XP)!** Son 1 stat daha yapıp **🌈 Kusursuz Gün (+60 XP, +25 🪙)** kap: {stat_rozetleri}")
    else:
        st.caption(f"🎯 **Günlük Stat Kombosu ({kombo_sayi}/4):** {stat_rozetleri} — *3 farklı stat: +40 XP & +15 🪙 | 4 stat: ekstra +60 XP & +25 🪙*")

    # --- BÖLÜM A: KİŞİSEL TO-DO VE TEKRARLAYAN ALIŞKANLIKLAR ---
    st.subheader("📋 Yapılacaklar & Alışkanlıklarım")

    col_ekle_input, col_ekle_tekrar, col_ekle_tarih, col_ekle_btn = st.columns([3, 1.8, 1.3, 1])
    with col_ekle_input:
        yeni_gorev = st.text_input(
            "Listeye yeni hedef ekle:",
            placeholder="Örn: 30 dk dambıl çalış, 20 soru matematik çöz...",
            label_visibility="collapsed"
        )
    with col_ekle_tekrar:
        yeni_tekrar = st.selectbox(
            "Tekrar",
            list(TEKRAR_SECENEKLERI.keys()),
            format_func=lambda k: TEKRAR_SECENEKLERI[k],
            label_visibility="collapsed",
            key="todo_tekrar_sec"
        )
    with col_ekle_tarih:
        yeni_gorev_tarih = st.date_input(
            "Hedef Tarihi",
            value=bugun_tarih,
            label_visibility="collapsed",
            key="todo_tarih_sec"
        )
    with col_ekle_btn:
        if st.button("➕ Ekle", use_container_width=True) and yeni_gorev.strip():
            kullanici_bilgisi["todos"].append({
                "id": str(uuid.uuid4())[:8],
                "metin": yeni_gorev.strip(),
                "tamamlandi": False,
                "tarih": yeni_gorev_tarih.isoformat(),
                "tekrar": yeni_tekrar,
                "son_tamamlanma": None,
                "seri": 0
            })
            kullanici_alan_guncelle(aktif_email, {"todos": kullanici_bilgisi["todos"]})
            st.rerun()

    todos = kullanici_bilgisi["todos"]

    if not todos:
        st.info("Listen şu an boş. Günlük tekrarlayan alışkanlıklarını (🔁 Her Gün) veya tek seferlik hedeflerini yukarıdan ekleyebilirsin.")
    else:
        for todo in todos:
            c1, c2, c3 = st.columns([5, 2, 1])
            tekrar_turu = todo.get("tekrar", "yok")
            ek_etiketler = []

            if tekrar_turu != "yok":
                kisa_tekrar = {"her_gun": "🔁 Her Gün", "hafta_ici": "📅 Hafta İçi", "haftada_3": "💪 Haftada 3"}.get(tekrar_turu, "🔁 Rutin")
                r_seri = todo.get("seri", 0)
                ek_etiketler.append(f"`{kisa_tekrar} • 🔥 {r_seri}`" if r_seri > 0 else f"`{kisa_tekrar}`")
            elif todo.get("tarih"):
                try:
                    t_dt = datetime.strptime(todo["tarih"], "%Y-%m-%d").date()
                    ek_etiketler.append("`Bugün`" if t_dt == bugun_tarih else f"`📅 {t_dt.strftime('%d.%m')}`")
                except ValueError:
                    pass

            etiket_str = (" " + " ".join(ek_etiketler)) if ek_etiketler else ""

            with c1:
                if todo["tamamlandi"]:
                    st.markdown(f"✅ ~~{todo['metin']}~~{etiket_str}")
                else:
                    isaretli = (st.session_state.secili_todo_id == todo["id"])
                    etiket = f"👉 **{todo['metin']}**{etiket_str} *(Seçili)*" if isaretli else f"⬜ {todo['metin']}{etiket_str}"
                    st.markdown(etiket)
            with c2:
                if not todo["tamamlandi"]:
                    if st.button("📸 Kanıtla", key=f"sec_{todo['id']}", use_container_width=True):
                        st.session_state.secili_todo_id = todo["id"]
                        st.rerun()
            with c3:
                if st.button("🗑️", key=f"sil_{todo['id']}", help="Görevi sil"):
                    kullanici_bilgisi["todos"] = [t for t in todos if t["id"] != todo["id"]]
                    if st.session_state.secili_todo_id == todo["id"]:
                        st.session_state.secili_todo_id = None
                    kullanici_alan_guncelle(aktif_email, {"todos": kullanici_bilgisi["todos"]})
                    st.rerun()

    st.divider()

    # --- BÖLÜM B: KAMERA VE YAPAY ZEKA DOĞRULAMA ---
    st.subheader("📸 Görevi Kanıtla")
    st.caption(
        f"💡 **Taban XP:** Sıradaki Kolay **{siradaki_kolay_xp} XP** | Orta **50 XP** | Zor **100 XP** • "
        f"**Aktif Boss:** {aktif_boss['ad']} (Zayıflık: `{aktif_boss['zayif_stat']}`)"
    )

    if aktif_odak_bonus > 0:
        st.success(f"🍅 **Odak Bonusu HAZIR (+%{round(aktif_odak_bonus * 100)} XP)!** Sıradaki onaylanan görevine otomatik eklenecek.")

    if envanter["aktif_2x_xp"] or envanter["aktif_kritik"] or envanter["xp_iksiri_2x"] > 0 or envanter["kritik_parsomen"] > 0:
        b_col1, b_col2 = st.columns(2)
        with b_col1:
            if envanter["aktif_2x_xp"]:
                st.success("🧪 **2x XP İksiri AKTİF!** Sıradaki onaylanan görev 2x XP verecek.")
            elif envanter["xp_iksiri_2x"] > 0:
                if st.button(f"🧪 2x XP İksiri İç (Stok: {envanter['xp_iksiri_2x']})", use_container_width=True):
                    envanter["xp_iksiri_2x"] -= 1
                    envanter["aktif_2x_xp"] = True
                    kullanici_alan_guncelle(aktif_email, {"envanter": envanter})
                    st.rerun()
        with b_col2:
            if envanter["aktif_kritik"]:
                st.success("⚡ **Kritik Parşömen AKTİF!** Sıradaki görev Boss'a garanti 1.5x vuracak.")
            elif envanter["kritik_parsomen"] > 0:
                if st.button(f"⚡ Kritik Parşömen Kullan (Stok: {envanter['kritik_parsomen']})", use_container_width=True):
                    envanter["kritik_parsomen"] -= 1
                    envanter["aktif_kritik"] = True
                    kullanici_alan_guncelle(aktif_email, {"envanter": envanter})
                    st.rerun()

    secili_todo_obj = next(
        (t for t in todos if t["id"] == st.session_state.secili_todo_id and not t["tamamlandi"]),
        None
    )

    if secili_todo_obj:
        col_bilgi, col_iptal = st.columns([4, 1])
        col_bilgi.info(f"🎯 Seçili Görev: **{secili_todo_obj['metin']}**")
        if col_iptal.button("Seçimi Kaldır"):
            st.session_state.secili_todo_id = None
            st.rerun()
        gorev_metni = secili_todo_obj["metin"]
    else:
        gorev_metni = st.text_input("Veya anlık bir görev yaz:", placeholder="Örn: Su içtim, Odamı topladım...")

    secim = st.radio(
        "Kanıt Yöntemi Seç:",
        ["📸 Kamerayla Fotoğraf Çek", "📁 Bilgisayardan/Telefondan Fotoğraf Yükle"],
        horizontal=True
    )

    if secim == "📸 Kamerayla Fotoğraf Çek":
        kanit_dosyasi = st.camera_input("Görevinin kanıtını kameraya göster ve fotoğraf çek")
    else:
        kanit_dosyasi = st.file_uploader("Kanıt fotoğrafını yükle", type=["jpg", "jpeg", "png"])

    if kanit_dosyasi is not None and gorev_metni:
        if st.button("🚀 Yapay Zekaya Doğrulat", type="primary"):
            if not api_key:
                st.error("API Key bulunamadı! Streamlit ayarlarından Secrets kısmını kontrol et.")
            else:
                foto_bayt = kanit_dosyasi.getvalue()
                mevcut_foto_hash = foto_hashle(foto_bayt)

                if mevcut_foto_hash in kullanici_bilgisi["foto_hashleri"]:
                    st.error("🚨 Hile Koruması: Bu fotoğrafı daha önce kanıt olarak kullandın! Lütfen yeni bir fotoğraf çek.")
                else:
                    with st.spinner("Fotoğraf sıkıştırılıyor ve Gemini analiz ediyor..."):
                        try:
                            # 2-3x hız için fotoğrafı bellekte 1024px JPEG'e sıkıştır
                            img = foto_sikistir(foto_bayt)
                            client = genai.Client(api_key=api_key)
                            kisilik_talimati = HAKEM_KISILIKLERI[secilen_kisilik]

                            kolay_uyari_notu = ""
                            if bugunku_kolay > 0:
                                kolay_uyari_notu = (
                                    f"ÖNEMLİ EK BİLGİ: Kullanıcı bugün şu ana kadar {bugunku_kolay} adet KOLAY görev tamamladı. "
                                    f"Eğer bu görev de KOLAY çıkarsa, azalan verim kuralı gereği taban XP düşerek {siradaki_kolay_xp} XP olacak. "
                                    f"Görev KOLAY ise yorumunda hakem kişiliğine uygun şekilde buna mutlaka değin "
                                    f"(örneğin 'Yine mi kolay görev? Bugün {bugunku_kolay + 1}. kolay görevin, artık {siradaki_kolay_xp} XP ile idare edeceksin, biraz zorla kendini!' gibi)."
                                )

                            prompt = f"""
                            Sen oyunlaştırılmış bir görev takip uygulamasının (XPLens) hakemisin.
                            Kişiliğin ve üslubun: {kisilik_talimati}
                            Kullanıcı şu görevi yaptığını iddia ediyor: "{gorev_metni}"
                            {kolay_uyari_notu}

                            Fotoğrafı dikkatlice incele:
                            1. Fotoğraf doğrudan başka bir telefon/bilgisayar ekranından çekilmiş bariz bir sahte fotoğraf ise RED ver.
                            2. Fotoğraftaki nesne, ortam veya durum bu görevin yapıldığına dair mantıklı bir kanıt içeriyor mu?
                            3. Eğer kanıt geçerliyse zorluk derecesini belirle:
                               - KOLAY: Su içmek, meyve yemek, masa başına oturmak gibi basit eylemler.
                               - ORTA: Kitap okumak, oda/yatak toplamak, yürüyüş yapmak, hafif egzersiz gibi orta düzey eylemler.
                               - ZOR: Dambıl/spor salonu antrenmanı, sayfalarca test/kod çözmek, büyük temizlik veya yüksek efor gerektiren işler.
                            4. Eğer kanıt geçerliyse görevin geliştirdiği ana RPG statını seç:
                               - STR: Spor, antrenman, ağırlık, koşu, fiziksel güç gerektiren işler.
                               - INT: Ders çalışma, kitap okuma, kodlama, satranç, dil pratiği, zihinsel işler.
                               - VIT: Su içme, sağlıklı yemek/protein, uyku, kişisel bakım.
                               - DIS: Oda toplama, temizlik, rutin işler, düzen ve özdisiplin görevleri.

                            Cevabını tam olarak şu 4 satırlık formatta ver:
                            DURUM: [ONAY veya RED]
                            ZORLUK: [ONAY ise KOLAY, ORTA veya ZOR yaz. RED ise YOK yaz]
                            STAT: [ONAY ise sadece STR, INT, VIT veya DIS yaz. RED ise YOK yaz]
                            ACIKLAMA: [Seçilen hakem kişiliğine uygun Türkçe 1-2 cümlelik yorum]
                            """

                            aktif_modeller = []
                            try:
                                for m in client.models.list():
                                    ad = m.name.replace("models/", "")
                                    if "gemini" in ad and "flash" in ad and "tts" not in ad and "image" not in ad:
                                        aktif_modeller.append(ad)
                            except Exception:
                                pass

                            for yedek in ["gemini-3.8-flash", "gemini-3.8-flash-lite", "gemini-2.5-flash-lite"]:
                                if yedek not in aktif_modeller:
                                    aktif_modeller.append(yedek)

                            response = None
                            son_hata = None

                            for model_adi in aktif_modeller:
                                for deneme in range(2):
                                    try:
                                        response = client.models.generate_content(
                                            model=model_adi,
                                            contents=[img, prompt]
                                        )
                                        break
                                    except Exception as model_hatasi:
                                        son_hata = model_hatasi
                                        if "503" in str(model_hatasi):
                                            time.sleep(2)
                                        else:
                                            break
                                if response is not None:
                                    break

                            if response is None:
                                raise son_hata

                            durum, zorluk, stat, aciklama = cevabi_ayristir(response.text.strip())

                            if durum == "ONAY":
                                if zorluk == "KOLAY":
                                    taban_xp = siradaki_kolay_xp
                                    zorluk_etiketi = f"KOLAY 🟢 (Günün {bugunku_kolay + 1}. kolayı)"
                                elif zorluk == "ZOR":
                                    taban_xp, zorluk_etiketi = 100, "ZOR 🔴"
                                else:
                                    taban_xp, zorluk_etiketi = 50, "ORTA 🟡"

                                yeni_streak = streak_guncelle(kullanici_bilgisi)
                                guncel_carpan = streak_carpani(yeni_streak)
                                kazanilan_xp = round(taban_xp * guncel_carpan)

                                odak_notu = ""
                                if aktif_odak_bonus > 0:
                                    odak_ek = round(kazanilan_xp * aktif_odak_bonus)
                                    kazanilan_xp += odak_ek
                                    odak_notu = f" + 🍅 Odak (+%{round(aktif_odak_bonus * 100)})"
                                    sosyal_veri["aktif_odak_bonus"] = 0.0

                                iksir_notu = ""
                                if envanter.get("aktif_2x_xp"):
                                    kazanilan_xp *= 2
                                    envanter["aktif_2x_xp"] = False
                                    iksir_notu = " + 🧪 2x İksir!"

                                kazanilan_altin = max(5, round(kazanilan_xp * 0.30))

                                kullanici_bilgisi["xp"] += kazanilan_xp
                                kullanici_bilgisi["altin"] = kullanici_bilgisi.get("altin", 0) + kazanilan_altin
                                kullanici_bilgisi["stats"][stat] += kazanilan_xp
                                sosyal_veri["haftalik_xp"] += kazanilan_xp
                                sosyal_veri["durtmeler"] = []

                                parsomen_kullanildi = bool(envanter.get("aktif_kritik"))
                                kritik_mi = (stat == aktif_boss["zayif_stat"]) or parsomen_kullanildi
                                if parsomen_kullanildi:
                                    envanter["aktif_kritik"] = False

                                boss_hasar = round(kazanilan_xp * 1.5) if kritik_mi else kazanilan_xp
                                boss_verisi["hasar"] = boss_verisi.get("hasar", 0) + boss_hasar
                                if kritik_mi:
                                    extra = " (⚡ Parşömen!)" if parsomen_kullanildi else ""
                                    boss_mesaji = f"💥 **KRİTİK VURUŞ (1.5x){extra}!** {aktif_boss['ad']} hedefine **-{boss_hasar} HP** vurdun!"
                                else:
                                    boss_mesaji = f"⚔️ **{aktif_boss['ad']}** hedefine **-{boss_hasar} HP** vurdun!"

                                boss_yeni_yenildi = False
                                if not boss_verisi.get("yenildi") and boss_verisi["hasar"] >= aktif_boss["hp"]:
                                    boss_verisi["yenildi"] = True
                                    boss_yeni_yenildi = True
                                    kullanici_bilgisi["xp"] += aktif_boss["odul_xp"]
                                    sosyal_veri["haftalik_xp"] += aktif_boss["odul_xp"]
                                    kullanici_bilgisi["altin"] += aktif_boss["odul_altin"]
                                    boss_verisi["rozetler"].append(aktif_boss["rozet"])

                                kullanici_bilgisi["foto_hashleri"].insert(0, mevcut_foto_hash)
                                kullanici_bilgisi["foto_hashleri"] = kullanici_bilgisi["foto_hashleri"][:100]

                                kullanici_bilgisi["gecmis"].insert(0, {
                                    "tarih": datetime.now(TR_SAAT).strftime("%d.%m.%Y %H:%M"),
                                    "gorev": gorev_metni,
                                    "stat": stat,
                                    "xp": kazanilan_xp,
                                    "zorluk": zorluk
                                })
                                kullanici_bilgisi["gecmis"] = kullanici_bilgisi["gecmis"][:500]

                                yeni_stat_set = bugunku_tamamlanan_statlar(kullanici_bilgisi)
                                kombo_mesajlari = []

                                if len(yeni_stat_set) >= 3 and sosyal_veri.get("kombo3_tarih") != bugun_iso:
                                    sosyal_veri["kombo3_tarih"] = bugun_iso
                                    kullanici_bilgisi["xp"] += 40
                                    sosyal_veri["haftalik_xp"] += 40
                                    kullanici_bilgisi["altin"] += 15
                                    kombo_mesajlari.append("🔥 **ÜÇLÜ STAT KOMBOSU!** Bugün 3 farklı statta görev tamamladın: **+40 Bonus XP & +15 🪙 Altın!**")
                                    if aktif_klan_kodu:
                                        klan_akisi_ekle(aktif_klan_kodu, f"🔥 **{gorunen_ad(kullanici_bilgisi)}** günlük Üçlü Stat Kombosunu tamamladı! (+40 XP)", klanlar)

                                if len(yeni_stat_set) >= 4 and sosyal_veri.get("kombo4_tarih") != bugun_iso:
                                    sosyal_veri["kombo4_tarih"] = bugun_iso
                                    kullanici_bilgisi["xp"] += 60
                                    sosyal_veri["haftalik_xp"] += 60
                                    kullanici_bilgisi["altin"] += 25
                                    kombo_mesajlari.append("🌈 **KUSURSUZ GÜN (4/4 KOMBO)!** Tüm 4 statı aynı günde geliştirdin: **+60 Bonus XP & +25 🪙 Altın!**")
                                    if aktif_klan_kodu:
                                        klan_akisi_ekle(aktif_klan_kodu, f"🌈 **{gorunen_ad(kullanici_bilgisi)}** 4/4 Kusursuz Gün kombosunu yaptı! (+60 XP)", klanlar)

                                if secili_todo_obj:
                                    for t in kullanici_bilgisi["todos"]:
                                        if t["id"] == secili_todo_obj["id"]:
                                            t["tamamlandi"] = True
                                            t["son_tamamlanma"] = bugun_iso
                                            if t.get("tekrar", "yok") != "yok":
                                                t["seri"] = t.get("seri", 0) + 1
                                    st.session_state.secili_todo_id = None

                                kullanici_kaydet(aktif_email, kullanici_bilgisi)

                                if aktif_klan_kodu:
                                    akis_metin = (
                                        f"🎯 **{gorunen_ad(kullanici_bilgisi)}** +{kazanilan_xp} XP kazandı "
                                        f"({zorluk} • {stat}) — *{gorev_metni}*"
                                    )
                                    klan_akisi_ekle(aktif_klan_kodu, akis_metin, klanlar)
                                    if boss_yeni_yenildi:
                                        klan_akisi_ekle(
                                            aktif_klan_kodu,
                                            f"🏆 **{gorunen_ad(kullanici_bilgisi)}**, {aktif_boss['ad']} hedefini yere serdi!",
                                            klanlar
                                        )

                                carpan_notu = f" ({guncel_carpan}x Seri)" if guncel_carpan > 1.0 else ""
                                st.success(
                                    f"✅ Görev Onaylandı! | **{zorluk_etiketi}** | **{STAT_ISIMLERI[stat]}** | "
                                    f"**+{kazanilan_xp} XP**{carpan_notu}{odak_notu}{iksir_notu} | **+{kazanilan_altin} 🪙 Altın**\n\n"
                                    f"{boss_mesaji}\n\n"
                                    f"**Hakem ({secilen_kisilik}):** {aciklama}"
                                )
                                for km in kombo_mesajlari:
                                    st.success(km)
                                if boss_yeni_yenildi:
                                    st.success(
                                        f"🏆 **HAFTALIK BOSS YENİLDİ!** {aktif_boss['ad']} yere serildi!\n\n"
                                        f"🎁 **+{aktif_boss['odul_xp']} XP**, **+{aktif_boss['odul_altin']} 🪙 Altın** ve **{aktif_boss['rozet']}** rozeti eklendi!"
                                    )
                                st.balloons()

                                if st.button("Profili ve Tabloyu Güncelle"):
                                    st.rerun()
                            else:
                                st.error(f"❌ Kanıt Yetersiz Bulundu!\n\n**Hakem ({secilen_kisilik}):** {aciklama}")

                        except Exception as e:
                            st.error(f"Sunucular şu an çok yoğun, birkaç saniye sonra tekrar dene. (Detay: {e})")

with tab_odak:
    st.subheader("⏱️ Pomodoro Odak Arenası")
    st.caption("Dikkatini dağıtmadan odak seansını tamamla, ardından fotoğraf kanıtını yükleyip ekstra **Odak Bonusu XP** kazan!")

    od_m1, od_m2 = st.columns(2)
    od_m1.metric("🍅 Toplam Odak Süren", f"{sosyal_veri.get('toplam_odak_dk', 0)} dk")
    od_m2.metric("⚡ Hazır Odak Bonusu", f"+%{round(aktif_odak_bonus * 100)} XP" if aktif_odak_bonus > 0 else "Yok")

    st.divider()
    aktif_pomo = sosyal_veri.get("pomodoro")

    if aktif_pomo and aktif_pomo.get("aktif"):
        bitis_dt = datetime.fromisoformat(aktif_pomo["bitis"])
        if bitis_dt.tzinfo is None:
            bitis_dt = bitis_dt.replace(tzinfo=TR_SAAT)
        bitis_ms = int(bitis_dt.timestamp() * 1000)

        components.html(
            pomodoro_sayac_html(bitis_ms, aktif_pomo.get("gorev", "Serbest Odak"), aktif_pomo.get("etiket", "+%20 XP")),
            height=210
        )

        pc1, pc2 = st.columns([3, 1])
        with pc1:
            if st.button("✅ Süre Bitti — Odak Bonusunu Kap!", type="primary", use_container_width=True):
                simdi_tr = datetime.now(TR_SAAT)
                kalan_sn = (bitis_dt - simdi_tr).total_seconds()
                if kalan_sn > 5:
                    kalan_dk = int(kalan_sn // 60)
                    kalan_s = int(kalan_sn % 60)
                    st.warning(f"⏳ Henüz erken! Seansın bitmesine **{kalan_dk} dk {kalan_s} sn** kaldı, odaklanmaya devam!")
                else:
                    yeni_bonus = float(aktif_pomo.get("bonus", 0.20))
                    sosyal_veri["aktif_odak_bonus"] = max(aktif_odak_bonus, yeni_bonus)
                    sosyal_veri["toplam_odak_dk"] = sosyal_veri.get("toplam_odak_dk", 0) + int(aktif_pomo.get("dk", 25))
                    if aktif_pomo.get("todo_id"):
                        st.session_state.secili_todo_id = aktif_pomo["todo_id"]
                    sosyal_veri["pomodoro"] = None
                    kullanici_alan_guncelle(aktif_email, {"sosyal_veri": sosyal_veri})
                    st.success(f"🎉 Harika odaklandın! **+%{round(yeni_bonus * 100)} Odak Bonusu** aktif edildi. Şimdi **📝 Görev & To-Do** sekmesinden kanıtını at!")
                    st.balloons()
                    st.rerun()
        with pc2:
            if st.button("🛑 İptal Et", use_container_width=True):
                sosyal_veri["pomodoro"] = None
                kullanici_alan_guncelle(aktif_email, {"sosyal_veri": sosyal_veri})
                st.rerun()
    else:
        if aktif_odak_bonus > 0:
            st.success(f"🔥 Zaten **+%{round(aktif_odak_bonus * 100)} Odak Bonusun** hazır bekliyor! Önce **📝 Görev & To-Do** sekmesinde bir görev kanıtlayıp kullanabilirsin.")

        p_col1, p_col2 = st.columns(2)
        with p_col1:
            secilen_mod_key = st.selectbox(
                "Odak Süresi & Ödül Seç:",
                list(POMODORO_MODLARI.keys()),
                index=1,
                format_func=lambda k: f"{POMODORO_MODLARI[k]['ad']} ({POMODORO_MODLARI[k]['etiket']})"
            )
        with p_col2:
            acik_todolar = [t for t in kullanici_bilgisi["todos"] if not t["tamamlandi"]]
            todo_secenek = {"serbest": "Serbest Odak (Özel yaz)"}
            for t in acik_todolar:
                todo_secenek[t["id"]] = f"📋 {t['metin']}"
            secilen_pomo_todo = st.selectbox(
                "Hangi Göreve Odaklanacaksın?",
                list(todo_secenek.keys()),
                format_func=lambda k: todo_secenek[k]
            )

        if secilen_pomo_todo == "serbest":
            pomo_gorev_adi = st.text_input("Odak hedefini yaz:", placeholder="Örn: 40 soru fizik çöz, Python kodu yaz...", key="pomo_serbest_input").strip() or "Derin Odak Seansı"
            pomo_todo_id = None
        else:
            pomo_gorev_adi = next((t["metin"] for t in acik_todolar if t["id"] == secilen_pomo_todo), "Odak Görevi")
            pomo_todo_id = secilen_pomo_todo

        if st.button("🚀 Odak Seansını Başlat", type="primary", use_container_width=True):
            mod = POMODORO_MODLARI[secilen_mod_key]
            simdi_tr = datetime.now(TR_SAAT)
            bitis_tr = simdi_tr + timedelta(minutes=mod["dk"])
            sosyal_veri["pomodoro"] = {
                "aktif": True,
                "baslangic": simdi_tr.isoformat(),
                "bitis": bitis_tr.isoformat(),
                "dk": mod["dk"],
                "bonus": mod["bonus"],
                "etiket": mod["etiket"],
                "gorev": pomo_gorev_adi,
                "todo_id": pomo_todo_id
            }
            kullanici_alan_guncelle(aktif_email, {"sosyal_veri": sosyal_veri})
            st.rerun()

with tab_takvim:
    gunluk_ozet = gecmis_tarih_ozeti(kullanici_bilgisi.get("gecmis", []))

    st.subheader("🟩 Aktivite Isı Haritası (Son 12 Hafta)")
    aktif_gun_sayisi = len(gunluk_ozet)
    toplam_tamamlanan = sum(v["adet"] for v in gunluk_ozet.values())

    tm1, tm2, tm3 = st.columns(3)
    tm1.metric("📅 Aktif Gün", f"{aktif_gun_sayisi} Gün")
    tm2.metric("✅ Kayıtlı Görev", f"{toplam_tamamlanan} Görev")
    tm3.metric("🔥 Mevcut Seri", f"{guncel_streak} Gün")

    st.plotly_chart(isi_haritasi_ciz(gunluk_ozet, bugun_tarih), use_container_width=True)
    st.divider()

    st.subheader("📆 Aylık Görev & Plan Takvimi")
    sec_col1, sec_col2 = st.columns([2, 3])
    with sec_col1:
        secili_gun = st.date_input("İncelemek veya plan eklemek istediğin günü seç:", value=bugun_tarih, key="takvim_gun_sec")
    with sec_col2:
        st.markdown(f"### {TR_AYLAR[secili_gun.month - 1]} {secili_gun.year}")
        st.caption("🔵 Mavi: Bugün • 🟡 Sarı: Seçili • 🟢 Aktif • 🔥 3+ Görev • 📌 Planlı To-Do")

    st.markdown(
        aylik_takvim_html(secili_gun.year, secili_gun.month, gunluk_ozet, kullanici_bilgisi["todos"], bugun_tarih, secili_gun),
        unsafe_allow_html=True
    )

    st.divider()
    secili_iso = secili_gun.isoformat()
    st.subheader(f"📌 {secili_gun.strftime('%d.%m.%Y')} Detayları")

    det_col1, det_col2 = st.columns(2)
    with det_col1:
        st.markdown("**✅ Bu Gün Tamamlanan Görevler**")
        gunun_gecmisi = gunluk_ozet.get(secili_iso, {}).get("gorevler", [])
        if not gunun_gecmisi:
            st.caption("Bu tarihte tamamlanmış görev kaydı yok.")
        else:
            gun_xp = gunluk_ozet[secili_iso]["xp"]
            st.success(f"Toplam **{len(gunun_gecmisi)} görev** • **+{gun_xp} XP**")
            for g in gunun_gecmisi:
                saat = g["tarih"][11:] if len(g["tarih"]) >= 16 else ""
                st.markdown(f"- `{saat}` **{g['gorev']}** ({STAT_ISIMLERI.get(g['stat'], g['stat'])} • +{g['xp']} XP)")

    with det_col2:
        st.markdown("**🗓️ Bu Güne Planlı To-Do'lar**")
        gunun_planlari = [t for t in kullanici_bilgisi["todos"] if t.get("tarih") == secili_iso]
        if not gunun_planlari:
            st.caption("Bu güne planlanmış bir hedef yok.")
        else:
            for t in gunun_planlari:
                if t["tamamlandi"]:
                    st.markdown(f"- ✅ ~~{t['metin']}~~")
                else:
                    st.markdown(f"- ⬜ **{t['metin']}**")

        yeni_plan = st.text_input(
            f"{secili_gun.strftime('%d.%m.%Y')} için yeni hedef ekle:",
            placeholder="Örn: 50 soru fizik çöz...",
            key="takvim_yeni_plan"
        )
        if st.button("📌 Bu Güne Planla", use_container_width=True) and yeni_plan.strip():
            kullanici_bilgisi["todos"].append({
                "id": str(uuid.uuid4())[:8],
                "metin": yeni_plan.strip(),
                "tamamlandi": False,
                "tarih": secili_iso,
                "tekrar": "yok",
                "son_tamamlanma": None,
                "seri": 0
            })
            kullanici_alan_guncelle(aktif_email, {"todos": kullanici_bilgisi["todos"]})
            st.rerun()

with tab_boss:
    st.subheader(f"⚔️ Haftalık Boss — {aktif_boss['ad']}")
    st.caption(f"📅 Hafta: `{boss_verisi['hafta']}` • {aktif_boss['aciklama']}")

    toplam_hp = aktif_boss["hp"]
    verilen_hasar = boss_verisi.get("hasar", 0)
    kalan_hp = max(toplam_hp - verilen_hasar, 0)

    b1, b2, b3 = st.columns(3)
    b1.metric("❤️ Kalan Boss HP", f"{kalan_hp} / {toplam_hp}")
    b2.metric("🎯 Zayıf Stat (1.5x)", STAT_ISIMLERI[aktif_boss["zayif_stat"]])
    b3.metric("🎁 Ödül", f"+{aktif_boss['odul_xp']} XP", f"+{aktif_boss['odul_altin']} 🪙 & {aktif_boss['rozet']}")

    st.progress(kalan_hp / toplam_hp, text=f"Boss Can Barı: %{round((kalan_hp / toplam_hp) * 100)} kaldı (Toplam Hasarın: {verilen_hasar} HP)")

    if boss_verisi.get("yenildi"):
        st.success(f"🎉 Bu haftanın Boss'unu yendin ve **{aktif_boss['rozet']}** rozetini kaptın! Pazartesi yeni Boss gelecek.")
    elif verilen_hasar == 0:
        st.info("Bu hafta henüz Boss'a vurmadın. İstersen aşağıdan savaşacağın Boss'u seçebilirsin:")
        boss_secenekleri = {k: f"{v['ad']} (Zayıflık: {v['zayif_stat']} | {v['hp']} HP)" for k, v in HAFTALIK_BOSSLAR.items()}
        yeni_boss_id = st.selectbox(
            "Haftalık Boss Seç:",
            list(boss_secenekleri.keys()),
            format_func=lambda x: boss_secenekleri[x],
            index=list(boss_secenekleri.keys()).index(boss_verisi["boss_id"])
        )
        if yeni_boss_id != boss_verisi["boss_id"]:
            boss_verisi["boss_id"] = yeni_boss_id
            kullanici_alan_guncelle(aktif_email, {"boss_verisi": boss_verisi})
            st.rerun()

    st.divider()

    st.subheader("👹 Co-op Klan Boss'u (Ekip Savaşı)")
    if not aktif_klan:
        st.info("Bir klana katıldığında arkadaşlarınla birlikte dev **Klan Boss'una** saldırabilirsin! (🏆 Arena & Klan sekmesine git)")
    else:
        klan_uyeleri = {e: b for e, b in kullanicilar_ozet.items() if b.get("klan_kodu") == aktif_klan_kodu}
        klan_boss_hp = max(len(klan_uyeleri), 1) * 400
        bu_hafta = hafta_anahtari()
        klan_toplam_hasar = sum(
            b.get("boss_verisi", {}).get("hasar", 0)
            for b in klan_uyeleri.values()
            if b.get("boss_verisi", {}).get("hafta") == bu_hafta
        )
        klan_kalan_hp = max(klan_boss_hp - klan_toplam_hasar, 0)

        st.markdown(f"**🛡️ {aktif_klan['ad']}** klanının ortak hedefi ({len(klan_uyeleri)} üye × 400 HP):")
        st.progress(
            klan_kalan_hp / klan_boss_hp,
            text=f"Klan Boss'u Kalan HP: {klan_kalan_hp} / {klan_boss_hp} (Ekip Hasarı: {klan_toplam_hasar} HP)"
        )
        if klan_kalan_hp == 0:
            st.success(f"🔥 TEBRİKLER! **{aktif_klan['ad']}** klanı bu haftaki Dev Klan Boss'unu ekipçe indirdi!")

with tab_dukkan:
    st.subheader(f"🛒 RPG Eşya Dükkanı — Bakiye: 🪙 {mevcut_altin} Altın")
    st.caption("Her onaylanan görevden XP'nin %30'u kadar Altın, Günlük Stat Kombosundan +15/+25 Altın, Boss'tan +100 Altın kazanırsın.")

    e1, e2, e3 = st.columns(3)
    e1.metric("❄️ Seri Dondurucu", f"{envanter['seri_dondurucu']} adet", "Otomatik aktifleşir")
    e2.metric("🧪 2x XP İksiri", f"{envanter['xp_iksiri_2x']} adet", "AKTİF!" if envanter["aktif_2x_xp"] else "Kullanıma hazır")
    e3.metric("⚡ Kritik Parşömen", f"{envanter['kritik_parsomen']} adet", "AKTİF!" if envanter["aktif_kritik"] else "Kullanıma hazır")

    st.divider()
    st.markdown("### 🎒 Stratejik Eşyalar")

    esya_kolonlar = st.columns(3)
    for idx, (esya_key, esya) in enumerate(DUKKAN_ESYALARI.items()):
        with esya_kolonlar[idx]:
            st.markdown(f"**{esya['ad']}**")
            st.caption(esya["aciklama"])
            st.markdown(f"Fiyat: **🪙 {esya['fiyat']} Altın**")
            if st.button(f"Satın Al ({esya['fiyat']} 🪙)", key=f"al_{esya_key}", use_container_width=True):
                if mevcut_altin >= esya["fiyat"]:
                    kullanici_bilgisi["altin"] -= esya["fiyat"]
                    envanter[esya_key] += 1
                    kullanici_alan_guncelle(aktif_email, {"altin": kullanici_bilgisi["altin"], "envanter": envanter})
                    st.success(f"{esya['ad']} envanterine eklendi!")
                    st.rerun()
                else:
                    st.error(f"Yetersiz altın! ({esya['fiyat'] - mevcut_altin} Altın daha lazım)")

    st.divider()
    st.markdown("### ✨ Profil & Liderlik Tablosu İkonları (Kozmetik)")
    st.caption("Satın aldığın ikonu kuşandığında liderlik tablosunda ve klan akışında isminin yanında görünür.")

    koz_kolonlar = st.columns(len(KOZMETIK_IKONLAR))
    sahip_ikonlar = envanter.get("rozet_ikonlar", [])
    aktif_ikon = envanter.get("aktif_ikon", "")

    for idx, (ikon_simge, ikon_bilgi) in enumerate(KOZMETIK_IKONLAR.items()):
        with koz_kolonlar[idx]:
            st.markdown(f"### {ikon_simge}")
            st.caption(ikon_bilgi["ad"])
            if ikon_simge in sahip_ikonlar:
                if aktif_ikon == ikon_simge:
                    if st.button("Çıkar", key=f"cikar_{ikon_simge}", use_container_width=True):
                        envanter["aktif_ikon"] = ""
                        kullanici_alan_guncelle(aktif_email, {"envanter": envanter})
                        st.rerun()
                else:
                    if st.button("Kuşan ✅", key=f"kusan_{ikon_simge}", use_container_width=True):
                        envanter["aktif_ikon"] = ikon_simge
                        kullanici_alan_guncelle(aktif_email, {"envanter": envanter})
                        st.rerun()
            else:
                if st.button(f"{ikon_bilgi['fiyat']} 🪙", key=f"al_ikon_{ikon_simge}", use_container_width=True):
                    if mevcut_altin >= ikon_bilgi["fiyat"]:
                        kullanici_bilgisi["altin"] -= ikon_bilgi["fiyat"]
                        envanter["rozet_ikonlar"].append(ikon_simge)
                        envanter["aktif_ikon"] = ikon_simge
                        kullanici_alan_guncelle(aktif_email, {"altin": kullanici_bilgisi["altin"], "envanter": envanter})
                        st.rerun()
                    else:
                        st.error("Yetersiz altın!")

with tab_profil:
    st.subheader(f"📊 {gorunen_ad(kullanici_bilgisi)} — {unvan}")
    st.caption(
        f"⚔️ Düello Karnesi: **{sosyal_veri['duello_galibiyet']} Galibiyet / {sosyal_veri['duello_maglubiyet']} Mağlubiyet** • "
        f"🍅 Toplam Odak: **{sosyal_veri.get('toplam_odak_dk', 0)} dk** • "
        f"🪙 **{mevcut_altin} Altın**"
    )

    stats = kullanici_bilgisi["stats"]
    s1, s2, s3, s4 = st.columns(4)
    s1.metric("⚔️ STR (Güç)", f"{stats['STR']} XP")
    s2.metric("🧠 INT (Zeka)", f"{stats['INT']} XP")
    s3.metric("🛡️ VIT (Sağlık)", f"{stats['VIT']} XP")
    s4.metric("⏳ DIS (Disiplin)", f"{stats['DIS']} XP")

    rozetler = boss_verisi.get("rozetler", [])
    if rozetler:
        rozet_sayim = {}
        for r in rozetler:
            rozet_sayim[r] = rozet_sayim.get(r, 0) + 1
        rozet_metni = " • ".join([f"**{r}** (x{adet})" if adet > 1 else f"**{r}**" for r, adet in rozet_sayim.items()])
        st.info(f"🏅 **Boss Rozetlerin:** {rozet_metni}")

    kategoriler = ["STR (Güç)", "INT (Zeka)", "VIT (Sağlık)", "DIS (Disiplin)", "STR (Güç)"]
    degerler = [stats["STR"], stats["INT"], stats["VIT"], stats["DIS"], stats["STR"]]
    maks_deger = max(max(degerler), 100)

    fig = go.Figure(
        data=go.Scatterpolar(
            r=degerler,
            theta=kategoriler,
            fill="toself",
            fillcolor="rgba(0, 212, 255, 0.28)",
            line=dict(color="#00D4FF", width=3),
            marker=dict(size=7, color="#00D4FF")
        )
    )
    fig.update_layout(
        polar=dict(
            bgcolor="rgba(0,0,0,0)",
            radialaxis=dict(visible=True, range=[0, maks_deger], gridcolor="rgba(150,150,150,0.3)"),
            angularaxis=dict(gridcolor="rgba(150,150,150,0.3)")
        ),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        margin=dict(l=40, r=40, t=30, b=30),
        height=360
    )
    st.plotly_chart(fig, use_container_width=True)

    # --- PAYLAŞILABİLİR PNG RPG PROFİL KARTI ---
    with st.expander("🎨 Paylaşılabilir RPG Profil Kartım (PNG İndir)", expanded=False):
        kart_png = profil_karti_olustur(
            kullanici_bilgisi,
            level,
            kalan_xp,
            gereken_xp,
            guncel_streak,
            carpan,
            unvan,
            klan_adi=aktif_klan["ad"] if aktif_klan else None
        )
        st.image(kart_png, use_container_width=True)
        st.download_button(
            "📥 Profil Kartını PNG Olarak İndir",
            data=kart_png,
            file_name=f"xplens_kart_{kart_metin_temizle(kullanici_bilgisi['ad']).lower().replace(' ', '_')}.png",
            mime="image/png",
            type="primary",
            use_container_width=True
        )

    st.caption(
        "🔥 **Seri Çarpanları:** 3 Gün = `1.1x` • 7 Gün = `1.2x` • 14 Gün = `1.35x` • 30 Gün = `1.5x` XP  \n"
        "📉 **Azalan Kolay XP:** Gün içi kolay görevler sırasıyla `20 → 15 → 10 → 5 → 2 XP` verir.  \n"
        "👑 **Gizli Unvan İpucu:** Tüm 4 statı dengede tutup toplam 200+ XP'ye ulaşırsan **Gölge Hükümdar** unvanı açılır."
    )

    st.divider()
    st.subheader("📜 Son Onaylanan Görevlerin")
    gecmis = kullanici_bilgisi.get("gecmis", [])
    if not gecmis:
        st.info("Henüz onaylanan görevin yok. İlk görevini tamamla, stat grafiğin canlansın!")
    else:
        st.dataframe(
            [
                {
                    "Tarih": g["tarih"],
                    "Görev": g["gorev"],
                    "Stat": STAT_ISIMLERI.get(g["stat"], g["stat"]),
                    "Zorluk": g["zorluk"],
                    "XP": f"+{g['xp']} XP"
                }
                for g in gecmis[:30]
            ],
            use_container_width=True,
            hide_index=True
        )

    st.divider()

    # --- HESAP AYARLARI VE VERİ YEDEKLEME ---
    with st.expander("⚙️ Hesap Ayarları & Veri Yedekleme"):
        ay_c1, ay_c2 = st.columns(2)
        with ay_c1:
            st.markdown("**✏️ Kullanıcı Adı Değiştir**")
            yeni_ad = st.text_input("Yeni Kullanıcı Adın:", value=kullanici_bilgisi["ad"], key="ayar_yeni_ad").strip()
            if st.button("Adı Güncelle", use_container_width=True):
                if len(yeni_ad) < 2:
                    st.warning("Kullanıcı adı en az 2 karakter olmalı.")
                else:
                    kullanici_bilgisi["ad"] = yeni_ad
                    kullanici_alan_guncelle(aktif_email, {"ad": yeni_ad})
                    st.success("Kullanıcı adın güncellendi!")
                    st.rerun()

            st.markdown("---")
            st.markdown("**💾 Kişisel Veri Yedeği**")
            yedek_obj = {k: v for k, v in kullanici_bilgisi.items() if k != "sifre"}
            yedek_json = json.dumps(yedek_obj, ensure_ascii=False, indent=2)
            st.download_button(
                "📥 Tüm Verilerimi JSON İndir",
                data=yedek_json,
                file_name=f"xplens_yedek_{bugun_iso}.json",
                mime="application/json",
                use_container_width=True
            )

        with ay_c2:
            st.markdown("**🔐 Şifre Değiştir**")
            mevcut_sifre_gir = st.text_input("Mevcut Şifren:", type="password", key="ayar_eski_sifre")
            yeni_sifre_1 = st.text_input("Yeni Şifren:", type="password", key="ayar_yeni_sifre_1")
            yeni_sifre_2 = st.text_input("Yeni Şifre (Tekrar):", type="password", key="ayar_yeni_sifre_2")
            if st.button("Şifreyi Güncelle", use_container_width=True):
                dogru, _ = sifre_dogrula(mevcut_sifre_gir, kullanici_bilgisi.get("sifre", ""))
                if not dogru:
                    st.error("Mevcut şifren hatalı!")
                elif len(yeni_sifre_1) < 4:
                    st.warning("Yeni şifren en az 4 karakter olmalı.")
                elif yeni_sifre_1 != yeni_sifre_2:
                    st.error("Yeni şifreler birbiriyle eşleşmiyor!")
                else:
                    yeni_h = sifre_hashle(yeni_sifre_1)
                    kullanici_bilgisi["sifre"] = yeni_h
                    kullanici_alan_guncelle(aktif_email, {"sifre": yeni_h})
                    st.success("Şifren güvenle (PBKDF2) güncellendi!")

with tab_lig:
    lig_modu = st.radio(
        "Sıralama Dönemi:",
        ["🔥 Bu Hafta (Sezon Ligi)", "👑 Tüm Zamanlar"],
        horizontal=True
    )
    haftalik_secili = (lig_modu == "🔥 Bu Hafta (Sezon Ligi)")

    st.subheader("🛡️ Arkadaş Ligi (Klanın)")
    if aktif_klan:
        klan_uyeleri = {e: b for e, b in kullanicilar_ozet.items() if b.get("klan_kodu") == aktif_klan_kodu}
        klan_toplam_xp = sum(b["xp"] for b in klan_uyeleri.values())

        k1, k2, k3 = st.columns(3)
        k1.metric("🛡️ Klan Adı", aktif_klan["ad"])
        k2.metric("🔑 Davet Kodu", aktif_klan_kodu)
        k3.metric("✨ Klan Toplam XP", f"{klan_toplam_xp} XP", f"{len(klan_uyeleri)} Üye")

        st.dataframe(
            liderlik_tablosu_olustur(klan_uyeleri, aktif_email, haftalik_mod=haftalik_secili),
            use_container_width=True,
            hide_index=True
        )

        pasif_uyeler = [
            (e, b) for e, b in klan_uyeleri.items()
            if e != aktif_email and b.get("son_gorev_tarihi") != bugun_iso
        ]
        if pasif_uyeler:
            with st.expander(f"👉 Bugün Henüz Görev Yapmayanları Dürt ({len(pasif_uyeler)} kişi)"):
                for p_email, p_bilgi in pasif_uyeler:
                    pc1, pc2 = st.columns([4, 1])
                    pc1.markdown(f"😴 **{gorunen_ad(p_bilgi)}** bugün henüz kanıt atmadı (Seri: 🔥 {aktif_streak_getir(p_bilgi)} gün)")
                    if pc2.button("👉 Dürt", key=f"durt_{p_email}", use_container_width=True):
                        p_durtmeler = p_bilgi["sosyal_veri"].get("durtmeler", [])
                        p_durtmeler.append({"kimden": kullanici_bilgisi["ad"], "tarih": bugun_iso})
                        p_bilgi["sosyal_veri"]["durtmeler"] = p_durtmeler[-5:]
                        kullanici_alan_guncelle(p_email, {"sosyal_veri": p_bilgi["sosyal_veri"]})
                        st.toast(f"{p_bilgi['ad']} dürtüldü! 👉")

        st.markdown("#### 📢 Canlı Klan Akışı")
        klan_akisi = aktif_klan.get("akis", [])
        if not klan_akisi:
            st.caption("Klanda henüz hareket yok. İlk görevi kanıtla, akış başlasın!")
        else:
            for olay in klan_akisi[:12]:
                st.markdown(f"- `{olay['zaman']}` {olay['mesaj']}")

        if st.button("🚪 Klandan Ayrıl"):
            kullanici_bilgisi["klan_kodu"] = None
            kullanici_alan_guncelle(aktif_email, {"klan_kodu": None})
            st.rerun()
    else:
        col_kur, col_katil = st.columns(2)
        with col_kur:
            st.markdown("**➕ Yeni Klan Kur**")
            yeni_klan_adi = st.text_input("Klan Adı:", placeholder="Örn: Gaziantep Tayfa", key="yeni_klan_adi").strip()
            if st.button("Klan Oluştur", use_container_width=True):
                if not yeni_klan_adi:
                    st.warning("Önce bir klan adı yaz.")
                else:
                    yeni_kod = yeni_klan_kodu_uret(klanlar)
                    klan_obj = {
                        "kod": yeni_kod,
                        "ad": yeni_klan_adi,
                        "kurucu_email": aktif_email,
                        "olusturma_tarihi": datetime.now(TR_SAAT).strftime("%d.%m.%Y"),
                        "akis": [{"zaman": datetime.now(TR_SAAT).strftime("%d.%m %H:%M"), "mesaj": f"🛡️ **{yeni_klan_adi}** klanı kuruldu!"}]
                    }
                    klanlar[yeni_kod] = klan_obj
                    klan_kaydet(klan_obj, klanlar)
                    kullanici_bilgisi["klan_kodu"] = yeni_kod
                    kullanici_alan_guncelle(aktif_email, {"klan_kodu": yeni_kod})
                    st.success(f"Klan kuruldu! Davet kodun: **{yeni_kod}**")
                    st.rerun()

        with col_katil:
            st.markdown("**🔑 Davet Koduyla Katıl**")
            girilen_kod = st.text_input("Klan Kodu:", placeholder="Örn: XPL-4K9A", key="girilen_kod").strip().upper()
            if st.button("Klana Katıl", use_container_width=True):
                if girilen_kod in klanlar:
                    kullanici_bilgisi["klan_kodu"] = girilen_kod
                    kullanici_alan_guncelle(aktif_email, {"klan_kodu": girilen_kod})
                    klan_akisi_ekle(girilen_kod, f"👋 **{gorunen_ad(kullanici_bilgisi)}** klana katıldı!", klanlar)
                    st.success(f"**{klanlar[girilen_kod]['ad']}** klanına katıldın!")
                    st.rerun()
                else:
                    st.error("Bu koda ait bir klan bulunamadı!")

    st.divider()

    # --- 1v1 DÜELLO ARENASI ---
    st.subheader("⚔️ 1v1 Düello Arenası")

    if bekleyen_duellolar:
        st.markdown("**📩 Sana Gelen Meydan Okumalar**")
        for d in bekleyen_duellolar:
            rakip_obj = kullanicilar_ozet.get(d["meydan_okuyan"])
            rakip_ad = gorunen_ad(rakip_obj) if rakip_obj else d["meydan_okuyan"]
            dal_ad = DUELLO_DALLARI.get(d["hedef_stat"], d["hedef_stat"])
            dc1, dc2, dc3 = st.columns([4, 1.5, 1.5])
            dc1.info(f"⚔️ **{rakip_ad}** sana **{dal_ad}** dalında meydan okudu! (Ödül: **🪙 {d['odul_altin']} Altın**)")
            if dc2.button("✅ Kabul Et", key=f"kabul_{d['id']}", use_container_width=True):
                simdi = datetime.now(TR_SAAT)
                sure_saat = 72 if d["odul_altin"] >= 100 else 24
                d["durum"] = "AKTIF"
                d["baslangic_tarihi"] = simdi.isoformat()
                d["bitis_tarihi"] = (simdi + timedelta(hours=sure_saat)).isoformat()
                d["baslangic_skor_1"] = duello_skor_getir(kullanicilar_ozet[d["meydan_okuyan"]], d["hedef_stat"])
                d["baslangic_skor_2"] = duello_skor_getir(kullanici_bilgisi, d["hedef_stat"])
                duello_kaydet(d, duellolar)
                if aktif_klan_kodu:
                    klan_akisi_ekle(aktif_klan_kodu, f"⚔️ **{rakip_ad}** vs **{gorunen_ad(kullanici_bilgisi)}** 1v1 Düellosu başladı! ({dal_ad})", klanlar)
                st.rerun()
            if dc3.button("❌ Reddet", key=f"red_{d['id']}", use_container_width=True):
                d["durum"] = "RED"
                duello_kaydet(d, duellolar)
                st.rerun()

    aktif_duellolarim = [
        d for d in duellolar
        if d.get("durum") == "AKTIF" and aktif_email in (d.get("meydan_okuyan"), d.get("rakip"))
    ]
    if aktif_duellolarim:
        st.markdown("**🔥 Devam Eden Düelloların**")
        for d in aktif_duellolarim:
            e1, e2 = d["meydan_okuyan"], d["rakip"]
            u1, u2 = kullanicilar_ozet.get(e1), kullanicilar_ozet.get(e2)
            if not u1 or not u2:
                continue
            stat = d.get("hedef_stat", "GENEL")
            s1 = max(0, duello_skor_getir(u1, stat) - d.get("baslangic_skor_1", 0))
            s2 = max(0, duello_skor_getir(u2, stat) - d.get("baslangic_skor_2", 0))
            bitis = datetime.fromisoformat(d["bitis_tarihi"])
            if bitis.tzinfo is None:
                bitis = bitis.replace(tzinfo=TR_SAAT)
            kalan = bitis - datetime.now(TR_SAAT)
            kalan_saat = max(0, int(kalan.total_seconds() // 3600))
            kalan_dk = max(0, int((kalan.total_seconds() % 3600) // 60))

            st.markdown(
                f"⚔️ **{gorunen_ad(u1)}** (`{s1} XP`)  **vs**  **{gorunen_ad(u2)}** (`{s2} XP`) • "
                f"Dal: **{DUELLO_DALLARI.get(stat, stat)}** • Ödül: **🪙 {d['odul_altin']}** • "
                f"⏳ Kalan: `{kalan_saat}s {kalan_dk}dk`"
            )
            toplam_s = s1 + s2
            oran = 0.5 if toplam_s == 0 else (s1 / toplam_s)
            st.progress(oran, text=f"{u1['ad']} {s1} — {s2} {u2['ad']}")

    diger_oyuncular = {
        e: b for e, b in kullanicilar_ozet.items()
        if e != aktif_email and (not aktif_klan_kodu or b.get("klan_kodu") == aktif_klan_kodu)
    }
    if not diger_oyuncular:
        diger_oyuncular = {e: b for e, b in kullanicilar_ozet.items() if e != aktif_email}

    if not diger_oyuncular:
        st.caption("Düello göndermek için sistemde başka bir oyuncu kayıtlı olmalı. Arkadaşını davet et!")
    else:
        with st.expander("➕ Yeni 1v1 Meydan Okuma Gönder"):
            du_c1, du_c2, du_c3 = st.columns(3)
            with du_c1:
                secilen_rakip = st.selectbox(
                    "Rakip Seç:",
                    list(diger_oyuncular.keys()),
                    format_func=lambda e: gorunen_ad(diger_oyuncular[e])
                )
            with du_c2:
                secilen_dal = st.selectbox(
                    "Yarış Dalı:",
                    list(DUELLO_DALLARI.keys()),
                    format_func=lambda k: DUELLO_DALLARI[k]
                )
            with du_c3:
                secilen_sure = st.selectbox("Süre & Ödül:", ["24 Saat (🪙 60 Altın)", "72 Saat (🪙 120 Altın)"])

            if st.button("⚔️ Meydan Oku!", type="primary", use_container_width=True):
                odul_miktari = 120 if "72 Saat" in secilen_sure else 60
                simdi_iso = datetime.now(TR_SAAT).isoformat()
                yeni_duello = {
                    "id": str(uuid.uuid4())[:8],
                    "klan_kodu": aktif_klan_kodu,
                    "meydan_okuyan": aktif_email,
                    "rakip": secilen_rakip,
                    "hedef_stat": secilen_dal,
                    "baslangic_tarihi": simdi_iso,
                    "bitis_tarihi": simdi_iso,
                    "durum": "BEKLIYOR",
                    "odul_altin": odul_miktari,
                    "kazanan": None,
                    "baslangic_skor_1": 0,
                    "baslangic_skor_2": 0
                }
                duello_kaydet(yeni_duello, duellolar)
                st.success(f"⚔️ **{diger_oyuncular[secilen_rakip]['ad']}** adlı oyuncuya meydan okuma gönderildi!")
                st.rerun()

    st.divider()
    st.subheader(f"🌍 Global Lig — {lig_modu}")
    if not kullanicilar_ozet:
        st.info("Henüz sıralamada kimse yok.")
    else:
        st.dataframe(
            liderlik_tablosu_olustur(kullanicilar_ozet, aktif_email, haftalik_mod=haftalik_secili),
            use_container_width=True,
            hide_index=True
        )
