from flask import Flask, jsonify, request
from flask_cors import CORS
import mysql.connector

app = Flask(__name__)
CORS(app)

# MySQL bağlantı ayarları
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': '187256Fk.',  # kendi şifreni yaz
    'database': 'depo_yonetim'
}

def get_db():
    return mysql.connector.connect(**DB_CONFIG)

# ── GENEL ÖZET ──────────────────────────────────────────
@app.route('/api/ozet', methods=['GET'])
def ozet():
    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("SELECT SUM(kapasite_palet) AS toplam, SUM(mevcut_palet) AS dolu FROM depo_bolumler")
    depo = cursor.fetchone()
    doluluk = round((depo['dolu'] / depo['toplam']) * 100, 1)

    cursor.execute("SELECT COUNT(*) AS sayi FROM tirlar WHERE durum IN ('Bekliyor','Aliniyor')")
    bekleyen = cursor.fetchone()['sayi']

    cursor.execute("""
        SELECT COUNT(*) AS sayi FROM tirlar t
        JOIN urunler u ON t.urun_id = u.id
        JOIN iller i ON t.cikis_il_id = i.id
        WHERE u.raf_omru_gun <= 5
        AND t.durum != 'Tamamlandi'
    """)
    risk = cursor.fetchone()['sayi']

    cursor.execute("SELECT COUNT(*) AS sayi FROM tirlar WHERE DATE(gelis_tarihi) = CURDATE()")
    bugun = cursor.fetchone()['sayi']

    cursor.close()
    db.close()

    return jsonify({
        'doluluk_yuzde': doluluk,
        'toplam_palet': depo['toplam'],
        'dolu_palet': depo['dolu'],
        'bekleyen_tir': bekleyen,
        'risk_sayisi': risk,
        'bugun_gelen': bugun
    })

# ── ÜRÜNLER ─────────────────────────────────────────────
@app.route('/api/urunler', methods=['GET'])
def urunler():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM urunler ORDER BY ad")
    data = cursor.fetchall()
    cursor.close()
    db.close()
    return jsonify(data)

# ── İLLER ───────────────────────────────────────────────
@app.route('/api/iller', methods=['GET'])
def iller():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM iller ORDER BY ad")
    data = cursor.fetchall()
    cursor.close()
    db.close()
    return jsonify(data)

# ── LOJİSTİK SORGULAMA ──────────────────────────────────
@app.route('/api/sorgula', methods=['GET'])
def sorgula():
    urun_id = request.args.get('urun_id')
    il_id = request.args.get('il_id')
    miktar = request.args.get('miktar', 1)

    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("""
        SELECT
            u.ad AS urun,
            i.ad AS il,
            i.mesafe_km,
            i.sure_saat,
            u.raf_omru_gun,
            u.soguk_zincir,
            ROUND(u.raf_omru_gun - (i.sure_saat / 24), 1) AS varista_kalan_gun,
            CASE
                WHEN (i.sure_saat / 24) >= u.raf_omru_gun THEN 'KRİTİK'
                WHEN (i.sure_saat / 24) >= u.raf_omru_gun * 0.7 THEN 'DİKKAT'
                ELSE 'UYGUN'
            END AS risk_durumu
        FROM urunler u, iller i
        WHERE u.id = %s AND i.id = %s
    """, (urun_id, il_id))
    data = cursor.fetchone()

    # depo doluluk
    cursor.execute("""
        SELECT
            SUM(kapasite_palet - mevcut_palet) AS bos_palet,
            ROUND(AVG((mevcut_palet / kapasite_palet) * 100), 1) AS doluluk
        FROM depo_bolumler
        WHERE soguk_depo = %s
    """, (data['soguk_zincir'],))
    depo = cursor.fetchone()

    cursor.close()
    db.close()

    data['bos_palet'] = depo['bos_palet']
    data['depo_doluluk'] = depo['doluluk']
    data['miktar'] = miktar

    return jsonify(data)

# ── BEKLEYEN TIRLAR ─────────────────────────────────────
@app.route('/api/tirlar', methods=['GET'])
def tirlar():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("""
        SELECT
            t.id, t.plaka, u.ad AS urun, i.ad AS cikis_ili,
            t.miktar_ton, t.bekleme_dakika, t.durum,
            u.raf_omru_gun, i.sure_saat,
            t.gelis_tarihi,
            CASE
                WHEN (i.sure_saat / 24) >= u.raf_omru_gun THEN 'KRİTİK'
                WHEN (i.sure_saat / 24) >= u.raf_omru_gun * 0.7 THEN 'DİKKAT'
                ELSE 'UYGUN'
            END AS risk_durumu
        FROM tirlar t
        JOIN urunler u ON t.urun_id = u.id
        JOIN iller i ON t.cikis_il_id = i.id
        ORDER BY t.bekleme_dakika DESC
    """)
    data = cursor.fetchall()
    for row in data:
        if row.get('gelis_tarihi'):
            row['gelis_tarihi'] = str(row['gelis_tarihi'])
    cursor.close()
    db.close()
    return jsonify(data)

# ── TIR DURUM GÜNCELLE ──────────────────────────────────
@app.route('/api/tirlar/<int:tir_id>/durum', methods=['PUT'])
def tir_durum_guncelle(tir_id):
    yeni_durum = request.json.get('durum')
    db = get_db()
    cursor = db.cursor()
    cursor.execute("UPDATE tirlar SET durum = %s WHERE id = %s", (yeni_durum, tir_id))
    db.commit()
    cursor.close()
    db.close()
    return jsonify({'mesaj': 'Durum güncellendi'})

# ── DEPO BÖLÜMLERI ──────────────────────────────────────
@app.route('/api/depo', methods=['GET'])
def depo():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("""
        SELECT *,
        ROUND((mevcut_palet / kapasite_palet) * 100, 1) AS doluluk_yuzde
        FROM depo_bolumler
    """)
    data = cursor.fetchall()
    cursor.close()
    db.close()
    return jsonify(data)
# ── GİRİŞ ───────────────────────────────────────────────
@app.route('/api/giris', methods=['POST'])
def giris():
    data = request.json
    kullanici_adi = data.get('kullanici_adi')
    sifre = data.get('sifre')

    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute(
        "SELECT * FROM kullanicilar WHERE kullanici_adi = %s AND sifre = %s",
        (kullanici_adi, sifre)
    )
    kullanici = cursor.fetchone()
    cursor.close()
    db.close()

    if kullanici:
        return jsonify({
            'basarili': True,
            'rol': kullanici['rol'],
            'ad_soyad': kullanici['ad_soyad']
        })
    else:
        return jsonify({'basarili': False, 'mesaj': 'Kullanıcı adı veya şifre hatalı!'}), 401
# ── YENİ TIR EKLE ───────────────────────────────────────
@app.route('/api/tirlar/ekle', methods=['POST'])
def tir_ekle():
    data = request.json
    db = get_db()
    cursor = db.cursor()
    cursor.execute("""
        INSERT INTO tirlar (plaka, urun_id, cikis_il_id, miktar_ton, bekleme_dakika, durum)
        VALUES (%s, %s, %s, %s, 0, 'Yolda')
    """, (
        data['plaka'],
        data['urun_id'],
        data['cikis_il_id'],
        data['miktar_ton']
    ))
    db.commit()
    cursor.close()
    db.close()
    return jsonify({'mesaj': 'Tır başarıyla eklendi!'})  
# ── TIR SİL ─────────────────────────────────────────────
@app.route('/api/tirlar/<int:tir_id>/sil', methods=['DELETE'])
def tir_sil(tir_id):
    db = get_db()
    cursor = db.cursor()
    cursor.execute("DELETE FROM tirlar WHERE id = %s", (tir_id,))
    db.commit()
    cursor.close()
    db.close()
    return jsonify({'mesaj': 'Tır silindi!'})  
# ── KRİTİK UYARILAR ─────────────────────────────────────
@app.route('/api/uyarilar', methods=['GET'])
def uyarilar():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("""
        SELECT
            t.plaka,
            u.ad AS urun,
            i.ad AS cikis_ili,
            u.raf_omru_gun,
            i.sure_saat,
            ROUND(u.raf_omru_gun - (i.sure_saat / 24), 1) AS varista_kalan_gun,
            CASE
                WHEN (i.sure_saat / 24) >= u.raf_omru_gun THEN 'KRİTİK'
                WHEN (i.sure_saat / 24) >= u.raf_omru_gun * 0.7 THEN 'DİKKAT'
            END AS risk
        FROM tirlar t
        JOIN urunler u ON t.urun_id = u.id
        JOIN iller i ON t.cikis_il_id = i.id
        WHERE (i.sure_saat / 24) >= u.raf_omru_gun * 0.7
        AND t.durum != 'Tamamlandi'
        ORDER BY varista_kalan_gun ASC
    """)
    data = cursor.fetchall()
    cursor.close()
    db.close()
    return jsonify(data)    
# ── HTML DOSYALARI ───────────────────────────────────────
from flask import send_from_directory

@app.route('/')
def index():
    return send_from_directory('.', 'index.html')
@app.route('/logo.png')
def logo():
    return send_from_directory('.', 'logo.png')    

@app.route('/giris')
def giris_sayfasi():
    return send_from_directory('.', 'giris.html')            
if __name__ == '__main__':
    app.run(debug=True, port=5000)
