import streamlit as st
from PIL import Image
from google import genai
import json
import os
import hashlib
import time
import uuid

# --- AYARLAR: GÜVENLİ API KEY OKUMA ---
try:
    SABIT_API_KEY = st.secrets["GEMINI_API_KEY"]
except Exception:
    SABIT_API_KEY = ""

# --- 1. VERİTABANI (JSON) VE ŞİFRELEME İŞLEMLERİ ---
DB_DOSYASI = "kullanicilar.json"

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

# --- 2. %15 ARTAN LEVEL HESAPLAMA FONKSİYONU ---
def level_hesapla(toplam_xp):
    level = 1
    gereken_xp = 100
    kalan_xp = toplam_xp
    
    while kalan_xp >= gereken_xp:
        kalan_xp -= gereken_xp
        level += 1
        gereken_xp = round(gereken_xp * 1.15)  # Her seviyede %15 artış
        
    return level, kalan_xp, gereken_xp

# --- 3. OTURUM (SESSION) KONTROLÜ ---
if "aktif_kullanici" not in st.session_state:
    st.session_state.aktif_kullanici = None
if "secili_todo_id" not in st.session_state:
    st.session_state.secili_todo_id = None

kullanicilar = veritabani_yukle()

# --- 4. GİRİŞ YAP / KAYIT OL EKRANI ---
if st.session_state.aktif_kullanici is None:
    st.title("🔐 XPLens'e Hoş Geldin")
    st.write("To-Do listeni oluştur, görevlerini yapay zekaya kanıtla, zorluk seviyesine göre XP kazan ve sıralamada yüksel!")
    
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
                    "todos": []
                }
                veritabani_kaydet(kullanicilar)
                st.success("Hesabın oluşturuldu! Şimdi 'Giriş Yap' sekmesinden giriş yapabilirsin.")

    st.stop()

# --- 5. ANA UYGULAMA ---
aktif_email = st.session_state.aktif_kullanici
kullanici_bilgisi = kullanicilar[aktif_email]

# Eski kayıtlarda 'todos' anahtarı yoksa otomatik oluştur
if "todos" not in kullanici_bilgisi:
    kullanici_bilgisi["todos"] = []
    veritabani_kaydet(kullanicilar)

mevcut_xp = kullanici_bilgisi["xp"]
level, kalan_xp, gereken_xp = level_hesapla(mevcut_xp)

with st.sidebar:
    st.subheader(f"👤 Hoş geldin, {kullanici_bilgisi['ad']}!")
    st.caption(f"📧 {aktif_email}")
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

col1, col2 = st.columns(2)
col1.metric("🏅 Mevcut Level", f"Level {level}")
col2.metric("✨ Toplam XP", f"{mevcut_xp} XP")
st.progress(min(kalan_xp / gereken_xp, 1.0), text=f"Level {level + 1} için: {kalan_xp} / {gereken_xp} XP ({gereken_xp - kalan_xp} XP kaldı)")
st.divider()

# --- 6. SEKMELER: TO-DO & GÖREV DOĞRULA | LİDERLİK TABLOSU ---
tab_gorev, tab_liderlik = st.tabs(["📝 To-Do & Görev Doğrula", "🏆 Liderlik Tablosu"])

with tab_gorev:
    # --- BÖLÜM A: KİŞİSEL TO-DO LİSTESİ ---
    st.subheader("📋 Yapılacaklar Listem (To-Do)")
    
    col_ekle_input, col_ekle_btn = st.columns([4, 1])
    with col_ekle_input:
        yeni_gorev = st.text_input("Listeye yeni hedef ekle:", placeholder="Örn: 30 dk dambıl çalış, 20 soru matematik çöz...", label_visibility="collapsed")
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
    st.caption("💡 **XP Sistemi:** Basit görevler **20 XP**, orta görevler **50 XP**, zorlu görevler **100 XP** kazandırır.")

    # Eğer To-Do listesinden bir görev seçildiyse kutuyu otomatik doldur
    secili_todo_obj = next((t for t in todos if t["id"] == st.session_state.secili_todo_id and not t["tamamlandi"]), None)
    
    if secili_todo_obj:
        col_bilgi, col_iptal = st.columns([4, 1])
        col_bilgi.info(f"🎯 Seçili To-Do Görevi: **{secili_todo_obj['metin']}**")
        if col_iptal.button("Seçimi Kaldır"):
            st.session_state.secili_todo_id = None
            st.rerun()
        gorev_metni = secili_todo_obj["metin"]
    else:
        gorev_metni = st.text_input("Veya anlık bir görev yaz:", placeholder="Örn: Su içtim, Odamı topladım...")

    secim = st.radio("Kanıt Yöntemi Seç:", ["📸 Kamerayla Fotoğraf Çek", "📁 Bilgisayardan/Telefondan Fotoğraf Yükle"], horizontal=True)

    if secim == "📸 Kamerayla Fotoğraf Çek":
        kanit_dosyasi = st.camera_input("Görevinin kanıtını kameraya göster ve fotoğraf çek")
    else:
        kanit_dosyasi = st.file_uploader("Kanıt fotoğrafını yükle", type=["jpg", "jpeg", "png"])

    if kanit_dosyasi is not None and gorev_metni:
        if st.button("🚀 Yapay Zekaya Doğrulat", type="primary"):
            if not api_key:
                st.error("API Key bulunamadı! Streamlit ayarlarından Secrets kısmını kontrol et.")
            else:
                with st.spinner("Gemini fotoğrafı ve görevin zorluğunu analiz ediyor..."):
                    try:
                        img = Image.open(kanit_dosyasi)
                        client = genai.Client(api_key=api_key)
                        
                        prompt = f"""
                        Sen oyunlaştırılmış bir görev takip uygulamasının (XPLens) esprili ama adil hakemisin.
                        Kullanıcı şu görevi yaptığını iddia ediyor: "{gorev_metni}"
                        
                        Fotoğrafı dikkatlice incele. Fotoğraftaki nesne, ortam veya durum bu görevin yapıldığına dair mantıklı bir kanıt içeriyor mu?
                        Eğer kanıt geçerliyse, görevin ve fotoğraftaki eforun zorluk derecesini belirle:
                        - KOLAY (20 XP): Su içmek, meyve yemek, masa başına oturmak gibi birkaç saniyelik basit eylemler.
                        - ORTA (50 XP): Kitap okumak, oda/yatak toplamak, yürüyüş yapmak, hafif egzersiz gibi orta düzey eylemler.
                        - ZOR (100 XP): Dambıl/spor salonu antrenmanı, sayfalarca test/kod çözmek, büyük temizlik veya yüksek fiziksel/zihinsel efor gerektiren işler.
                        
                        Cevabını tam olarak şu 3 satırlık formatta ver:
                        DURUM: [Kanıt geçerliyse ONAY, geçersizse RED]
                        ZORLUK: [ONAY ise sadece KOLAY, ORTA veya ZOR yaz. RED ise YOK yaz]
                        ACIKLAMA: [Kullanıcıya Türkçe olarak 1-2 cümleyle neden onayladığını/reddettiğini ve zorluk derecesini neden seçtiğini samimi bir dille söyle]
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
                        
                        cevap_metni = response.text.strip()
                        
                        if "DURUM: ONAY" in cevap_metni:
                            kazanilan_xp = 50
                            zorluk_etiketi = "ORTA 🟡"
                            
                            if "ZORLUK: KOLAY" in cevap_metni:
                                kazanilan_xp = 20
                                zorluk_etiketi = "KOLAY 🟢"
                            elif "ZORLUK: ZOR" in cevap_metni:
                                kazanilan_xp = 100
                                zorluk_etiketi = "ZOR 🔴"
                                
                            kullanicilar[aktif_email]["xp"] += kazanilan_xp
                            
                            # Eğer To-Do listesinden seçilmiş bir görevse tamamlandı olarak işaretle
                            if secili_todo_obj:
                                for t in kullanicilar[aktif_email]["todos"]:
                                    if t["id"] == secili_todo_obj["id"]:
                                        t["tamamlandi"] = True
                                st.session_state.secili_todo_id = None
                                
                            veritabani_kaydet(kullanicilar)
                            
                            aciklama = cevap_metni.split('ACIKLAMA:')[-1].strip() if 'ACIKLAMA:' in cevap_metni else ""
                            st.success(f"✅ Görev Onaylandı! | Zorluk: **{zorluk_etiketi}** | **+{kazanilan_xp} XP** Kazanıldı!\n\n**Hakem Yorumu:** {aciklama}")
                            st.balloons()
                            if st.button("Tabloyu ve Listeyi Güncelle"):
                                st.rerun()
                        else:
                            aciklama = cevap_metni.split('ACIKLAMA:')[-1].strip() if 'ACIKLAMA:' in cevap_metni else cevap_metni
                            st.error(f"❌ Kanıt Yetersiz Bulundu!\n\n**Hakem Yorumu:** {aciklama}")
                            
                    except Exception as e:
                        st.error(f"Sunucular şu an çok yoğun, birkaç saniye sonra tekrar dene. (Detay: {e})")

with tab_liderlik:
    st.subheader("🏆 XPLens Şampiyonlar Ligi")
    
    if not kullanicilar:
        st.info("Henüz sıralamada kimse yok.")
    else:
        sirali_liste = sorted(kullanicilar.items(), key=lambda x: x[1]["xp"], reverse=True)
        
        tablo_verisi = []
        for sira, (email, bilgi) in enumerate(sirali_liste, start=1):
            if sira == 1:
                madalya = "🥇 1."
            elif sira == 2:
                madalya = "🥈 2."
            elif sira == 3:
                madalya = "🥉 3."
            else:
                madalya = f"#{sira}"
                
            kullanici_level, _, _ = level_hesapla(bilgi["xp"])
            ad_gosterim = f"{bilgi['ad']} (Sen)" if email == aktif_email else bilgi["ad"]
            
            tablo_verisi.append({
                "Sıra": madalya,
                "Oyuncu": ad_gosterim,
                "Level": f"Level {kullanici_level}",
                "Toplam XP": f"{bilgi['xp']} XP"
            })
            
        st.dataframe(tablo_verisi, use_container_width=True, hide_index=True)
