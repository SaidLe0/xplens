import streamlit as st
from PIL import Image
from google import genai
import plotly.graph_objects as go
from datetime import datetime, timedelta, timezone
import json
import os
import hashlib
import time
import uuid

# --- AYARLAR: GÜVENLİ API KEY VE TÜRKİYE SAATİ ---
try:
    SABIT_API_KEY = st.secrets["GEMINI_API_KEY"]
except Exception:
    SABIT_API_KEY = ""

TR_SAAT = timezone(timedelta(hours=3))
DB_DOSYASI = "kullanicilar.json"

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

# --- 1. VERİTABANI (JSON) VE ŞİFRELEME ---
def sifre_hashle(sifre):
    return hashlib.sha256(sifre.encode()).hexdigest()

def veritabani_yukle():
    if not os.path.exists(DB_DOSYASI):
        return {}
    with open(DB_DOSYASI, "r", encoding="utf-8") as f:
        return json.load(f)

def veritabani_kaydet(veriler):
    with open(DB_DOSYASI, "w", encoding="utf-8") as f:
        json.dump(veriler, f, ensure_ascii=False, indent=4)

def kullanici_alanlarini_dogrula(bilgi):
    degisti = False
    varsayilanlar = {
        "todos": [],
        "stats": {"STR": 0, "INT": 0, "VIT": 0, "DIS": 0},
        "streak": 0,
        "son_gorev_tarihi": None,
        "hakem_kisiligi": "😎 Mizahi / Alaycı Hakem",
        "gecmis": []
    }
    for anahtar, deger in varsayilanlar.items():
        if anahtar not in bilgi:
            bilgi[anahtar] = deger
            degisti = True
    return degisti

# --- 2. RPG HESAPLAMA FONKSİYONLARI ---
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
        pass  # Bugün zaten seri işlenmiş
    elif son_tarih == dun_str:
        bilgi["streak"] = bilgi.get("streak", 0) + 1
    else:
        bilgi["streak"] = 1

    bilgi["son_gorev_tarihi"] = bugun_str
    return bilgi["streak"]

def unvan_hesapla(stats):
    toplam = sum(stats.values())
    if toplam == 0:
        return "🌱 Çaylak Maceracı"

    en_yuksek = max(stats.values())
    en_dusuk = min(stats.values())

    # 4 stat da kasılıp dengede tutulursa gizli unvan açılır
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

# --- 3. OTURUM KONTROLÜ ---
if "aktif_kullanici" not in st.session_state:
    st.session_state.aktif_kullanici = None
if "secili_todo_id" not in st.session_state:
    st.session_state.secili_todo_id = None

kullanicilar = veritabani_yukle()

# --- 4. GİRİŞ YAP / KAYIT OL EKRANI ---
if st.session_state.aktif_kullanici is None:
    st.title("🔐 XPLens'e Hoş Geldin")
    st.write("Görevlerini yapay zekaya kanıtla, RPG statlarını geliştir, serini koru ve sıralamada zirveye çık!")

    sekme_giris, sekme_kayit = st.tabs(["Giriş Yap", "Kayıt Ol"])

    with sekme_giris:
        giris_email = st.text_input("Gmail / E-posta Adresi", key="giris_email")
        giris_sifre = st.text_input("Şifre", type="password", key="giris_sifre")

        if st.button("Giriş Yap"):
            if giris_email in kullanicilar and kullanicilar[giris_email]["sifre"] == sifre_hashle(giris_sifre):
                st.session_state.aktif_kullanici = giris_email
                st.rerun()
            else:
                st.error("E-posta veya şifre hatalı!")

    with sekme_kayit:
        kayit_ad = st.text_input("Kullanıcı Adın (Örn: Said)", key="kayit_ad")
        kayit_email = st.text_input("Gmail / E-posta Adresi", key="kayit_email")
        kayit_sifre = st.text_input("Şifre Belirle", type="password", key="kayit_sifre")

        if st.button("Kayıt Ol"):
            if not kayit_email or not kayit_sifre or not kayit_ad:
                st.warning("Lütfen tüm alanları doldur.")
            elif "@" not in kayit_email:
                st.warning("Lütfen geçerli bir e-posta adresi gir.")
            elif kayit_email in kullanicilar:
                st.error("Bu e-posta adresi zaten kayıtlı!")
            else:
                kullanicilar[kayit_email] = {
                    "ad": kayit_ad,
                    "sifre": sifre_hashle(kayit_sifre),
                    "xp": 0,
                    "todos": [],
                    "stats": {"STR": 0, "INT": 0, "VIT": 0, "DIS": 0},
                    "streak": 0,
                    "son_gorev_tarihi": None,
                    "hakem_kisiligi": "😎 Mizahi / Alaycı Hakem",
                    "gecmis": []
                }
                veritabani_kaydet(kullanicilar)
                st.success("Hesabın oluşturuldu! Şimdi 'Giriş Yap' sekmesinden giriş yapabilirsin.")

    st.stop()

# --- 5. ANA UYGULAMA ---
aktif_email = st.session_state.aktif_kullanici
kullanici_bilgisi = kullanicilar[aktif_email]

if kullanici_alanlarini_dogrula(kullanici_bilgisi):
    veritabani_kaydet(kullanicilar)

mevcut_xp = kullanici_bilgisi["xp"]
level, kalan_xp, gereken_xp = level_hesapla(mevcut_xp)
guncel_streak = aktif_streak_getir(kullanici_bilgisi)
carpan = streak_carpani(guncel_streak)
unvan = unvan_hesapla(kullanici_bilgisi["stats"])

with st.sidebar:
    st.subheader(f"👤 {kullanici_bilgisi['ad']}")
    st.caption(f"**{unvan}**")
    st.caption(f"📧 {aktif_email}")
    st.divider()

    # Hakem kişiliği seçimi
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
        veritabani_kaydet(kullanicilar)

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
tab_gorev, tab_profil, tab_liderlik = st.tabs([
    "📝 To-Do & Görev Doğrula",
    "📊 Karakter & Statlar",
    "🏆 Liderlik Tablosu"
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
            kullanicilar[aktif_email]["todos"].append({
                "id": str(uuid.uuid4())[:8],
                "metin": yeni_gorev.strip(),
                "tamamlandi": False
            })
            veritabani_kaydet(kullanicilar)
            st.rerun()

    todos = kullanicilar[aktif_email]["todos"]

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
                    kullanicilar[aktif_email]["todos"] = [t for t in todos if t["id"] != todo["id"]]
                    if st.session_state.secili_todo_id == todo["id"]:
                        st.session_state.secili_todo_id = None
                    veritabani_kaydet(kullanicilar)
                    st.rerun()

    st.divider()

    # --- BÖLÜM B: KAMERA VE YAPAY ZEKA DOĞRULAMA ---
    st.subheader("📸 Görevi Kanıtla")
    st.caption(
        f"💡 **Taban XP:** Kolay 20 | Orta 50 | Zor 100 XP • "
        f"**Aktif Seri Çarpanın:** `{carpan}x` • **Hakem:** {secilen_kisilik}"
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
                with st.spinner("Gemini fotoğrafı, zorluğu ve RPG statını analiz ediyor..."):
                    try:
                        img = Image.open(kanit_dosyasi)
                        client = genai.Client(api_key=api_key)
                        kisilik_talimati = HAKEM_KISILIKLERI[secilen_kisilik]

                        prompt = f"""
                        Sen oyunlaştırılmış bir görev takip uygulamasının (XPLens) hakemisin.
                        Kişiliğin ve üslubun: {kisilik_talimati}
                        Kullanıcı şu görevi yaptığını iddia ediyor: "{gorev_metni}"

                        Fotoğrafı dikkatlice incele:
                        1. Fotoğraf doğrudan başka bir telefon/bilgisayar ekranından çekilmiş bariz bir sahte fotoğraf ise RED ver.
                        2. Fotoğraftaki nesne, ortam veya durum bu görevin yapıldığına dair mantıklı bir kanıt içeriyor mu?
                        3. Eğer kanıt geçerliyse zorluk derecesini belirle:
                           - KOLAY (20 XP): Su içmek, meyve yemek, masa başına oturmak gibi basit eylemler.
                           - ORTA (50 XP): Kitap okumak, oda/yatak toplamak, yürüyüş yapmak, hafif egzersiz gibi orta düzey eylemler.
                           - ZOR (100 XP): Dambıl/spor salonu antrenmanı, sayfalarca test/kod çözmek, büyük temizlik veya yüksek efor gerektiren işler.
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
                                taban_xp, zorluk_etiketi = 20, "KOLAY 🟢"
                            elif zorluk == "ZOR":
                                taban_xp, zorluk_etiketi = 100, "ZOR 🔴"
                            else:
                                taban_xp, zorluk_etiketi = 50, "ORTA 🟡"

                            yeni_streak = streak_guncelle(kullanicilar[aktif_email])
                            guncel_carpan = streak_carpani(yeni_streak)
                            kazanilan_xp = round(taban_xp * guncel_carpan)

                            kullanicilar[aktif_email]["xp"] += kazanilan_xp
                            kullanicilar[aktif_email]["stats"][stat] += kazanilan_xp

                            # Son 20 görevi geçmişe kaydet
                            kullanicilar[aktif_email]["gecmis"].insert(0, {
                                "tarih": datetime.now(TR_SAAT).strftime("%d.%m.%Y %H:%M"),
                                "gorev": gorev_metni,
                                "stat": stat,
                                "xp": kazanilan_xp,
                                "zorluk": zorluk
                            })
                            kullanicilar[aktif_email]["gecmis"] = kullanicilar[aktif_email]["gecmis"][:20]

                            if secili_todo_obj:
                                for t in kullanicilar[aktif_email]["todos"]:
                                    if t["id"] == secili_todo_obj["id"]:
                                        t["tamamlandi"] = True
                                st.session_state.secili_todo_id = None

                            veritabani_kaydet(kullanicilar)

                            carpan_notu = f" ({guncel_carpan}x Seri Bonusu!)" if guncel_carpan > 1.0 else ""
                            st.success(
                                f"✅ Görev Onaylandı! | **{zorluk_etiketi}** | **{STAT_ISIMLERI[stat]}** | "
                                f"**+{kazanilan_xp} XP**{carpan_notu}\n\n"
                                f"**Hakem ({secilen_kisilik}):** {aciklama}"
                            )
                            st.balloons()
                            if st.button("Profili ve Tabloyu Güncelle"):
                                st.rerun()
                        else:
                            st.error(f"❌ Kanıt Yetersiz Bulundu!\n\n**Hakem ({secilen_kisilik}):** {aciklama}")

                    except Exception as e:
                        st.error(f"Sunucular şu an çok yoğun, birkaç saniye sonra tekrar dene. (Detay: {e})")

with tab_profil:
    st.subheader(f"📊 {kullanici_bilgisi['ad']} — {unvan}")

    stats = kullanici_bilgisi["stats"]
    s1, s2, s3, s4 = st.columns(4)
    s1.metric("⚔️ STR (Güç)", f"{stats['STR']} XP")
    s2.metric("🧠 INT (Zeka)", f"{stats['INT']} XP")
    s3.metric("🛡️ VIT (Sağlık)", f"{stats['VIT']} XP")
    s4.metric("⏳ DIS (Disiplin)", f"{stats['DIS']} XP")

    # Plotly Radar Grafiği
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

with tab_liderlik:
    st.subheader("🏆 XPLens Şampiyonlar Ligi")

    if not kullanicilar:
        st.info("Henüz sıralamada kimse yok.")
    else:
        sirali_liste = sorted(kullanicilar.items(), key=lambda x: x[1]["xp"], reverse=True)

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

        st.dataframe(tablo_verisi, use_container_width=True, hide_index=True)
