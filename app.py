import streamlit as st
from PIL import Image
from google import genai
from supabase import create_client
import plotly.graph_objects as go
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse
import json
import os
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

HAFTALIK_BOSSLAR = {
    "ejderha": {
        "ad": "🐉 Tembellik Ejderhası",
        "hp": 350,
        "zayif_stat": "STR",
        "odul_xp": 150,
        "rozet": "🐉 Ejderha Avcısı",
        "aciklama": "Fiziksel efor ve antrenmandan nefret eder. STR görevleri 1.5x Kritik Hasar vurur!"
    },
    "gozcu": {
        "ad": "👁️ Dikkat Dağınıklığı Gözcüsü",
        "hp": 350,
        "zayif_stat": "INT",
        "odul_xp": 150,
        "rozet": "👁️ Zihin Bükücü",
        "aciklama": "Odaklanmanı bozmaya çalışır. INT (ders, kitap, kod) görevleri 1.5x Kritik Hasar vurur!"
    },
    "golem": {
        "ad": "🧪 Abur Cubur Golemi",
        "hp": 300,
        "zayif_stat": "VIT",
        "odul_xp": 130,
        "rozet": "🛡️ Demir Sağlık",
        "aciklama": "Sağlıksız alışkanlıkların bekçisi. VIT (su, sağlıklı öğün) görevleri 1.5x Kritik Hasar vurur!"
    },
    "hayalet": {
        "ad": "🕸️ Erteleme Hayaleti",
        "hp": 350,
        "zayif_stat": "DIS",
        "odul_xp": 150,
        "rozet": "⏳ Zaman Efendisi",
        "aciklama": "'Yarın yaparım' diyenlerin kabusu. DIS (düzen, rutin) görevleri 1.5x Kritik Hasar vurur!"
    }
}

# --- 1. VERİTABANI (SUPABASE BULUT + YEREL JSON YEDEK) ---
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

def sifre_hashle(sifre):
    return hashlib.sha256(sifre.encode()).hexdigest()

def foto_hashle(dosya_baytlari):
    return hashlib.sha256(dosya_baytlari).hexdigest()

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
        # Haftaya göre varsayılan boss seçimi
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
        "boss_verisi": {}
    }
    for anahtar, deger in varsayilanlar.items():
        if anahtar not in bilgi or (anahtar != "klan_kodu" and anahtar != "son_gorev_tarihi" and bilgi[anahtar] is None):
            bilgi[anahtar] = deger
            degisti = True
    if boss_verisi_hazirla(bilgi):
        degisti = True
    return degisti

def veritabani_yukle():
    if supabase is not None:
        try:
            yanit = supabase.table("kullanicilar").select("*").execute()
            veriler = {}
            for satir in (yanit.data or []):
                email = satir["email"]
                bilgi = {k: v for k, v in satir.items() if k != "email"}
                kullanici_alanlarini_dogrula(bilgi)
                veriler[email] = bilgi
            return veriler
        except Exception as e:
            st.error(f"Supabase okuma hatası: {e}")
            return {}

    if not os.path.exists(DB_DOSYASI):
        return {}
    with open(DB_DOSYASI, "r", encoding="utf-8") as f:
        return json.load(f)

def kullanici_kaydet(email, bilgi, tum_kullanicilar):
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
            "boss_verisi": bilgi.get("boss_verisi", {})
        }
        supabase.table("kullanicilar").upsert(kayit).execute()
    else:
        with open(DB_DOSYASI, "w", encoding="utf-8") as f:
            json.dump(tum_kullanicilar, f, ensure_ascii=False, indent=4)

def klanlari_yukle():
    if supabase is not None:
        try:
            yanit = supabase.table("klanlar").select("*").execute()
            return {satir["kod"]: satir for satir in (yanit.data or [])}
        except Exception:
            return {}

    if not os.path.exists(KLAN_DOSYASI):
        return {}
    with open(KLAN_DOSYASI, "r", encoding="utf-8") as f:
        return json.load(f)

def klan_kaydet(klan_obj, tum_klanlar):
    if supabase is not None:
        supabase.table("klanlar").upsert(klan_obj).execute()
    else:
        with open(KLAN_DOSYASI, "w", encoding="utf-8") as f:
            json.dump(tum_klanlar, f, ensure_ascii=False, indent=4)

def yeni_klan_kodu_uret(mevcut_klanlar):
    karakterler = string.ascii_uppercase + string.digits
    for _ in range(20):
        kod = "XPL-" + "".join(random.choices(karakterler, k=4))
        if kod not in mevcut_klanlar:
            return kod
    return "XPL-" + str(uuid.uuid4())[:4].upper()

# --- 2. RPG VE AZALAN VERİM HESAPLAMALARI ---
def level_hesapla(toplam_xp):
    level = 1
    gereken_xp = 100
    kalan_xp = toplam_xp
    while kalan_xp >= gereken_xp:
        kalan_xp -= gereken_xp
        level += 1
        gereken_xp = round(gereken_xp * 1.15)
    return level, kalan_xp, gereken_xp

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

def kolay_taban_xp_hesapla(bugunku_adet):
    tablo = [20, 15, 10, 5]
    if bugunku_adet < len(tablo):
        return tablo[bugunku_adet]
    return 2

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

def liderlik_tablosu_olustur(oyuncu_sozlugu, aktif_email):
    sirali_liste = sorted(oyuncu_sozlugu.items(), key=lambda x: x[1]["xp"], reverse=True)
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
        ad_gosterim = f"{bilgi['ad']} (Sen)" if email == aktif_email else bilgi["ad"]

        tablo_verisi.append({
            "Sıra": madalya,
            "Oyuncu": ad_gosterim,
            "Unvan": k_unvan,
            "Seri": f"🔥 {k_streak} gün",
            "Level": f"Level {k_level}",
            "Toplam XP": f"{bilgi['xp']} XP"
        })
    return tablo_verisi

# --- 3. OTURUM KONTROLÜ ---
if "aktif_kullanici" not in st.session_state:
    st.session_state.aktif_kullanici = None
if "secili_todo_id" not in st.session_state:
    st.session_state.secili_todo_id = None

kullanicilar = veritabani_yukle()
klanlar = klanlari_yukle()

# --- 4. GİRİŞ YAP / KAYIT OL EKRANI ---
if st.session_state.aktif_kullanici is None:
    st.title("🔐 XPLens'e Hoş Geldin")
    st.write("Görevlerini yapay zekaya kanıtla, haftalık Boss'ları indir, arkadaş klanını kur ve zirveye çık!")

    if supabase is not None:
        st.caption("☁️ Bulut veritabanı aktif — verilerin kalıcı olarak korunuyor.")
    else:
        st.caption("💾 Yerel mod aktif (Supabase Secrets ayarlanmamış).")

    sekme_giris, sekme_kayit = st.tabs(["Giriş Yap", "Kayıt Ol"])

    with sekme_giris:
        giris_email = st.text_input("Gmail / E-posta Adresi", key="giris_email").strip().lower()
        giris_sifre = st.text_input("Şifre", type="password", key="giris_sifre")

        if st.button("Giriş Yap"):
            if giris_email in kullanicilar and kullanicilar[giris_email]["sifre"] == sifre_hashle(giris_sifre):
                st.session_state.aktif_kullanici = giris_email
                st.rerun()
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
            elif kayit_email in kullanicilar:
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
                    "boss_verisi": {}
                }
                kullanici_alanlarini_dogrula(yeni_hesap)
                kullanicilar[kayit_email] = yeni_hesap
                kullanici_kaydet(kayit_email, yeni_hesap, kullanicilar)
                st.success("Hesabın oluşturuldu! Şimdi 'Giriş Yap' sekmesinden giriş yapabilirsin.")

    st.stop()

# --- 5. ANA UYGULAMA ---
aktif_email = st.session_state.aktif_kullanici
if aktif_email not in kullanicilar:
    st.session_state.aktif_kullanici = None
    st.rerun()

kullanici_bilgisi = kullanicilar[aktif_email]
if kullanici_alanlarini_dogrula(kullanici_bilgisi):
    kullanici_kaydet(aktif_email, kullanici_bilgisi, kullanicilar)

mevcut_xp = kullanici_bilgisi["xp"]
level, kalan_xp, gereken_xp = level_hesapla(mevcut_xp)
guncel_streak = aktif_streak_getir(kullanici_bilgisi)
carpan = streak_carpani(guncel_streak)
unvan = unvan_hesapla(kullanici_bilgisi["stats"])
bugunku_kolay = bugunku_kolay_sayisi(kullanici_bilgisi)
siradaki_kolay_xp = kolay_taban_xp_hesapla(bugunku_kolay)

aktif_klan_kodu = kullanici_bilgisi.get("klan_kodu")
aktif_klan = klanlar.get(aktif_klan_kodu) if aktif_klan_kodu else None

boss_verisi = kullanici_bilgisi["boss_verisi"]
aktif_boss = HAFTALIK_BOSSLAR[boss_verisi["boss_id"]]

with st.sidebar:
    st.subheader(f"👤 {kullanici_bilgisi['ad']}")
    st.caption(f"**{unvan}**")
    if aktif_klan:
        st.caption(f"🛡️ Klan: **{aktif_klan['ad']}** (`{aktif_klan_kodu}`)")
    st.caption(f"📧 {aktif_email}")
    st.caption("☁️ Bulut DB: Bağlı" if supabase else "💾 Yerel JSON Modu")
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
        kullanici_kaydet(aktif_email, kullanici_bilgisi, kullanicilar)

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

col1, col2, col3 = st.columns(3)
col1.metric("🏅 Level", f"Level {level}", unvan)
col2.metric("✨ Toplam XP", f"{mevcut_xp} XP")
col3.metric("🔥 Günlük Seri", f"{guncel_streak} Gün", f"{carpan}x XP Çarpanı")

st.progress(
    min(kalan_xp / gereken_xp, 1.0),
    text=f"Level {level + 1} için: {kalan_xp} / {gereken_xp} XP ({gereken_xp - kalan_xp} XP kaldı)"
)
st.divider()

# --- 6. SEKMELER ---
tab_gorev, tab_boss, tab_profil, tab_lig = st.tabs([
    "📝 To-Do & Görev",
    "⚔️ Haftalık Boss",
    "📊 Karakter & Statlar",
    "🏆 Ligler & Klan"
])

with tab_gorev:
    # --- BÖLÜM A: KİŞİSEL TO-DO LİSTESİ ---
    st.subheader("📋 Yapılacaklar Listem (To-Do)")

    col_ekle_input, col_ekle_btn = st.columns([4, 1])
    with col_ekle_input:
        yeni_gorev = st.text_input(
            "Listeye yeni hedef ekle:",
            placeholder="Örn: 30 dk dambıl çalış, 20 soru matematik çöz...",
            label_visibility="collapsed"
        )
    with col_ekle_btn:
        if st.button("➕ Ekle", use_container_width=True) and yeni_gorev.strip():
            kullanici_bilgisi["todos"].append({
                "id": str(uuid.uuid4())[:8],
                "metin": yeni_gorev.strip(),
                "tamamlandi": False
            })
            kullanici_kaydet(aktif_email, kullanici_bilgisi, kullanicilar)
            st.rerun()

    todos = kullanici_bilgisi["todos"]

    if not todos:
        st.info("Listen şu an boş. Yukarıdan günlük hedeflerini ekleyebilir veya aşağıdan doğrudan anlık görev kanıtlayabilirsin.")
    else:
        for todo in todos:
            c1, c2, c3 = st.columns([5, 2, 1])
            with c1:
                if todo["tamamlandi"]:
                    st.markdown(f"✅ ~~{todo['metin']}~~")
                else:
                    isaretli = (st.session_state.secili_todo_id == todo["id"])
                    etiket = f"👉 **{todo['metin']}** *(Seçili)*" if isaretli else f"⬜ {todo['metin']}"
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
                    kullanici_kaydet(aktif_email, kullanici_bilgisi, kullanicilar)
                    st.rerun()

    st.divider()

    # --- BÖLÜM B: KAMERA VE YAPAY ZEKA DOĞRULAMA ---
    st.subheader("📸 Görevi Kanıtla")
    st.caption(
        f"💡 **Taban XP:** Sıradaki Kolay **{siradaki_kolay_xp} XP** (Bugün {bugunku_kolay} kolay yapıldı) | "
        f"Orta **50 XP** | Zor **100 XP** • **Aktif Boss:** {aktif_boss['ad']} (Zayıflık: `{aktif_boss['zayif_stat']}`)"
    )

    secili_todo_obj = next(
        (t for t in todos if t["id"] == st.session_state.secili_todo_id and not t["tamamlandi"]),
        None
    )

    if secili_todo_obj:
        col_bilgi, col_iptal = st.columns([4, 1])
        col_bilgi.info(f"🎯 Seçili To-Do Görevi: **{secili_todo_obj['metin']}**")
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
                    with st.spinner("Gemini fotoğrafı, zorluğu ve RPG statını analiz ediyor..."):
                        try:
                            img = Image.open(kanit_dosyasi)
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

                                kullanici_bilgisi["xp"] += kazanilan_xp
                                kullanici_bilgisi["stats"][stat] += kazanilan_xp

                                # --- HAFTALIK BOSS HASAR HESAPLAMA ---
                                kritik_mi = (stat == aktif_boss["zayif_stat"])
                                boss_hasar = round(kazanilan_xp * 1.5) if kritik_mi else kazanilan_xp
                                boss_verisi["hasar"] = boss_verisi.get("hasar", 0) + boss_hasar
                                boss_mesaji = f"⚔️ **{aktif_boss['ad']}** hedefine **-{boss_hasar} HP** vurdun!"
                                if kritik_mi:
                                    boss_mesaji = f"💥 **KRİTİK VURUŞ (1.5x)!** {aktif_boss['ad']} hedefine **-{boss_hasar} HP** vurdun!"

                                boss_yeni_yenildi = False
                                if not boss_verisi.get("yenildi") and boss_verisi["hasar"] >= aktif_boss["hp"]:
                                    boss_verisi["yenildi"] = True
                                    boss_yeni_yenildi = True
                                    kullanici_bilgisi["xp"] += aktif_boss["odul_xp"]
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
                                kullanici_bilgisi["gecmis"] = kullanici_bilgisi["gecmis"][:30]

                                if secili_todo_obj:
                                    for t in kullanici_bilgisi["todos"]:
                                        if t["id"] == secili_todo_obj["id"]:
                                            t["tamamlandi"] = True
                                    st.session_state.secili_todo_id = None

                                kullanici_kaydet(aktif_email, kullanici_bilgisi, kullanicilar)

                                carpan_notu = f" ({guncel_carpan}x Seri Bonusu!)" if guncel_carpan > 1.0 else ""
                                st.success(
                                    f"✅ Görev Onaylandı! | **{zorluk_etiketi}** | **{STAT_ISIMLERI[stat]}** | "
                                    f"**+{kazanilan_xp} XP**{carpan_notu}\n\n"
                                    f"{boss_mesaji}\n\n"
                                    f"**Hakem ({secilen_kisilik}):** {aciklama}"
                                )
                                if boss_yeni_yenildi:
                                    st.success(
                                        f"🏆 **HAFTALIK BOSS YENİLDİ!** {aktif_boss['ad']} yere serildi!\n\n"
                                        f"🎁 **+{aktif_boss['odul_xp']} Bonus XP** ve **{aktif_boss['rozet']}** rozeti profiline eklendi!"
                                    )
                                st.balloons()

                                if st.button("Profili ve Tabloyu Güncelle"):
                                    st.rerun()
                            else:
                                st.error(f"❌ Kanıt Yetersiz Bulundu!\n\n**Hakem ({secilen_kisilik}):** {aciklama}")

                        except Exception as e:
                            st.error(f"Sunucular şu an çok yoğun, birkaç saniye sonra tekrar dene. (Detay: {e})")

with tab_boss:
    st.subheader(f"⚔️ Haftalık Boss — {aktif_boss['ad']}")
    st.caption(f"📅 Hafta: `{boss_verisi['hafta']}` • {aktif_boss['aciklama']}")

    toplam_hp = aktif_boss["hp"]
    verilen_hasar = boss_verisi.get("hasar", 0)
    kalan_hp = max(toplam_hp - verilen_hasar, 0)

    b1, b2, b3 = st.columns(3)
    b1.metric("❤️ Kalan Boss HP", f"{kalan_hp} / {toplam_hp}")
    b2.metric("🎯 Zayıf Stat (1.5x)", STAT_ISIMLERI[aktif_boss["zayif_stat"]])
    b3.metric("🎁 Ödül", f"+{aktif_boss['odul_xp']} XP", aktif_boss["rozet"])

    st.progress(kalan_hp / toplam_hp, text=f"Boss Can Barı: %{round((kalan_hp / toplam_hp) * 100)} kaldı (Toplam Vurduğun Hasar: {verilen_hasar} HP)")

    if boss_verisi.get("yenildi"):
        st.success(f"🎉 Bu haftanın Boss'unu yendin ve **{aktif_boss['rozet']}** rozetini kaptın! Pazartesi yeni Boss gelecek.")
    elif verilen_hasar == 0:
        st.info("Bu hafta henüz Boss'a vurmadın. İstersen aşağıdan bu hafta savaşacağın Boss'u değiştirebilirsin:")
        boss_secenekleri = {k: f"{v['ad']} (Zayıflık: {v['zayif_stat']} | {v['hp']} HP)" for k, v in HAFTALIK_BOSSLAR.items()}
        yeni_boss_id = st.selectbox(
            "Haftalık Boss Seç:",
            list(boss_secenekleri.keys()),
            format_func=lambda x: boss_secenekleri[x],
            index=list(boss_secenekleri.keys()).index(boss_verisi["boss_id"])
        )
        if yeni_boss_id != boss_verisi["boss_id"]:
            boss_verisi["boss_id"] = yeni_boss_id
            kullanici_kaydet(aktif_email, kullanici_bilgisi, kullanicilar)
            st.rerun()

    st.divider()

    # --- CO-OP KLAN BOSS'U ---
    st.subheader("👹 Co-op Klan Boss'u (Ekip Savaşı)")
    if not aktif_klan:
        st.info("Bir klana katıldığında veya kendi klanını kurduğunda arkadaşlarınla birlikte dev **Klan Boss'una** saldırabilirsin! (🏆 Ligler & Klan sekmesine git)")
    else:
        klan_uyeleri = {e: b for e, b in kullanicilar.items() if b.get("klan_kodu") == aktif_klan_kodu}
        klan_boss_hp = max(len(klan_uyeleri), 1) * 400
        bu_hafta = hafta_anahtari()
        klan_toplam_hasar = sum(
            b.get("boss_verisi", {}).get("hasar", 0)
            for b in klan_uyeleri.values()
            if b.get("boss_verisi", {}).get("hafta") == bu_hafta
        )
        klan_kalan_hp = max(klan_boss_hp - klan_toplam_hasar, 0)

        st.markdown(f"**🛡️ {aktif_klan['ad']}** klanının bu haftaki ortak hedefi ({len(klan_uyeleri)} üye × 400 HP):")
        st.progress(
            klan_kalan_hp / klan_boss_hp,
            text=f"Klan Boss'u Kalan HP: {klan_kalan_hp} / {klan_boss_hp} (Ekip Toplam Hasarı: {klan_toplam_hasar} HP)"
        )
        if klan_kalan_hp == 0:
            st.success(f"🔥 TEBRİKLER! **{aktif_klan['ad']}** klanı bu haftaki Dev Klan Boss'unu ekipçe indirdi!")

with tab_profil:
    st.subheader(f"📊 {kullanici_bilgisi['ad']} — {unvan}")

    stats = kullanici_bilgisi["stats"]
    s1, s2, s3, s4 = st.columns(4)
    s1.metric("⚔️ STR (Güç)", f"{stats['STR']} XP")
    s2.metric("🧠 INT (Zeka)", f"{stats['INT']} XP")
    s3.metric("🛡️ VIT (Sağlık)", f"{stats['VIT']} XP")
    s4.metric("⏳ DIS (Disiplin)", f"{stats['DIS']} XP")

    # Rozet Vitrini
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
                for g in gecmis
            ],
            use_container_width=True,
            hide_index=True
        )

with tab_lig:
    st.subheader("🛡️ Arkadaş Ligi (Klanın)")

    if aktif_klan:
        klan_uyeleri = {e: b for e, b in kullanicilar.items() if b.get("klan_kodu") == aktif_klan_kodu}
        klan_toplam_xp = sum(b["xp"] for b in klan_uyeleri.values())

        k1, k2, k3 = st.columns(3)
        k1.metric("🛡️ Klan Adı", aktif_klan["ad"])
        k2.metric("🔑 Davet Kodu", aktif_klan_kodu)
        k3.metric("✨ Klan Toplam XP", f"{klan_toplam_xp} XP", f"{len(klan_uyeleri)} Üye")

        st.caption(f"Arkadaşlarını davet etmek için bu kodu paylaş: **`{aktif_klan_kodu}`**")
        st.dataframe(liderlik_tablosu_olustur(klan_uyeleri, aktif_email), use_container_width=True, hide_index=True)

        if st.button("🚪 Klandan Ayrıl"):
            kullanici_bilgisi["klan_kodu"] = None
            kullanici_kaydet(aktif_email, kullanici_bilgisi, kullanicilar)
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
                        "olusturma_tarihi": datetime.now(TR_SAAT).strftime("%d.%m.%Y")
                    }
                    klanlar[yeni_kod] = klan_obj
                    klan_kaydet(klan_obj, klanlar)
                    kullanici_bilgisi["klan_kodu"] = yeni_kod
                    kullanici_kaydet(aktif_email, kullanici_bilgisi, kullanicilar)
                    st.success(f"Klan kuruldu! Davet kodun: **{yeni_kod}**")
                    st.rerun()

        with col_katil:
            st.markdown("**🔑 Davet Koduyla Katıl**")
            girilen_kod = st.text_input("Klan Kodu:", placeholder="Örn: XPL-4K9A", key="girilen_kod").strip().upper()
            if st.button("Klana Katıl", use_container_width=True):
                if girilen_kod in klanlar:
                    kullanici_bilgisi["klan_kodu"] = girilen_kod
                    kullanici_kaydet(aktif_email, kullanici_bilgisi, kullanicilar)
                    st.success(f"**{klanlar[girilen_kod]['ad']}** klanına katıldın!")
                    st.rerun()
                else:
                    st.error("Bu koda ait bir klan bulunamadı!")

    st.divider()
    st.subheader("🌍 Global Şampiyonlar Ligi")

    if not kullanicilar:
        st.info("Henüz sıralamada kimse yok.")
    else:
        st.dataframe(liderlik_tablosu_olustur(kullanicilar, aktif_email), use_container_width=True, hide_index=True)
