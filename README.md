# Kart Fiyat Projesi (cardgrid + card-pages)

Pokémon ve One Piece TCG kartlarını görsel bir ızgarada gösteren, her kartın piyasa fiyatlarını ve market linklerini veren küçük bir araç seti. Çıktılar GitHub Pages'te yayınlanıyor:

- Canlı arama sitesi: https://kcglr.github.io/card-pages/
- Repo: https://github.com/kcglr/card-pages

## Windows'ta yerel çalıştırma

Proje klasöründeki **`start.cmd`** dosyasına çift tıkla. İlk açılışta Python 3.10+ bulunur, projeye özel `.venv` oluşturulur ve bağımlılıklar kurulur. Tarayıcıda **http://127.0.0.1:8000/** açılır. Terminal penceresi açık kaldığı sürece site çalışır; durdurmak için Ctrl+C kullan.

Vaporeon, Umbreon veya Pikachu arayabilirsin. Katalog ve seçtiğin Pokémon'un verileri ilk kullanımda yayınlanmış siteden indirilip `cache/local-catalog/` altında saklanır. Tam kataloğu yeniden oluşturman veya GitHub token ayarlaman gerekmez. Kart görselleri ve canlı fiyatlar için internet gerekir.

PowerShell'den alternatif port ile başlatmak için:

```powershell
.\start.cmd -Port 8001
```

Hazır One Piece örneği: http://127.0.0.1:8000/sample/grid.html

Kurulumdan sonra örnek çıktıyı yeniden üretmek için:

```powershell
.\.venv\Scripts\python.exe render.py sample/input.json out/demo
.\.venv\Scripts\python.exe masterset.py Vaporeon out/vaporeon --regions ENG,JP,CN
```

Windows ayrıntıları ve sorun giderme: [docs/WINDOWS.md](docs/WINDOWS.md).

## Ne yapıyor?

1. **Kart ızgarası (`render.py`)**: Bir JSON kart listesini alıp `grid.jpg`, `grid.png` ve etkileşimli `grid.html` üretir. HTML sayfasında sıralama, dil (ENG/JP/CN) ve nadirlik filtreleri, arama kutusu var. Karta dokununca o baskının marketlere göre fiyatları ve linkleri açılır.
2. **Fiyatlar (`prices.py`)**: Kart fiyatlarını toplayan yardımcı kod (TCGplayer verisi, USD ve TL çevirisi).
3. **Master set modu (`masterset.py`)**: Bir Pokémon'un PokéCottage'daki tüm kartlarını (İngilizce, Japonca, Çince, tüm varyantlar) sınırsız çeker, en önemli kartları fiyatlar ve ızgara sayfası üretir.
4. **Yayınlama (`publish.sh`)**: Üretilen `grid.html` dosyasını GitHub Pages reposuna gönderir ve paylaşılabilir linki yazdırır.
5. **Canlı arama sitesi Pullfolio (`search/`)**: 1.025 Pokémon türünü kapsayan statik bir site. İsim yazınca o Pokémon'un kartları bir klasörde (binder) açılır; sayfalar çevrilir, bir karta tıklayınca kart kılıfından çıkıp büyük görünüme gelir ve imleçle eğilir. Fiyatlar tarayıcıda canlı olarak çekilir. Site İngilizce ve Türkçe; sağ üstteki EN/TR düğmesiyle dil değişir, seçim tarayıcıda hatırlanır. Logo ve klasör dokuları Higgsfield ile üretildi (ayrıntılar: [docs/PULLFOLIO.md](docs/PULLFOLIO.md)).

## Veri kaynakları

- **Kart listesi**: PokéCottage master set verisi (`pokecottagecdn.com/mastersets/data/...`)
- **Canlı fiyat**: PokéCottage'ın TCGplayer fiyat servisi (market / mid / low)
- **Döviz (₺)**: open.er-api.com
- **eBay, PriceCharting, Cardmarket**: sadece link. Yerel aramada PriceCharting ve Cardmarket doğrulanmış eşleşmelerde doğrudan kart sayfasını açar. Cardmarket ürün kimlikleri TCGdex varyant verisinden alınır. Kesin eşleşme yoksa ayrı bir arama bağlantısı gösterilir. eBay satılan/aktif ilan aramaları ayrıdır.

## Klasörler

| Yol | İçerik |
|---|---|
| `render.py` | Izgara görsel + HTML üretici |
| `prices.py` | Fiyat toplama yardımcıları |
| `masterset.py` | Master set modu |
| `publish.sh` | GitHub Pages'e tek sayfa yayınlama |
| `search/` | Canlı arama sitesinin kaynak kodu ve veri oluşturucu |
| `start.cmd`, `start.ps1`, `setup.ps1` | Windows kurulumu ve yerel başlatıcı |
| `local_server.py` | Yerel HTTP sunucusu ve isteğe bağlı katalog indirme |
| `requirements.txt` | Python bağımlılıkları |
| `sample/`, `sample_single/` | Örnek girdi ve çıktılar |
| `docs/TECHNICAL.md` | Teknik detaylar (JSON formatı, parametreler, İngilizce) |
| `docs/PULLFOLIO.md` | Site adı, üretilen logo ve dokular, Collectr notları (İngilizce) |

## Kullanım

Python 3.10+ gerekli. İlk çalıştırmada `.venv` oluşturulup Playwright, Pillow ve tzdata kuruluyor; ekran görüntüleri için Chrome kullanılıyor. Örnekler:

```bash
# JSON'dan ızgara üret
python3 render.py sample/input.json out/deneme

# Bir Pokémon'un master set sayfası (fiyatlı)
python3 masterset.py "Vaporeon" out/vaporeon --regions ENG,JP,CN

# Üretilen sayfayı yayınla
./publish.sh out/vaporeon vaporeon-master
```

Arama sitesini yeniden oluşturmak ve yayınlamak için:

```bash
python3 search/build_index.py --out search/dist
./search/publish.sh search/dist
```

`build_index.py` tüm türlerin verisini `search/dist/data/` içine indirir (yaklaşık 50 MB). Bu veri zip'e dahil değil, komutla yeniden oluşturulur.

## Yayınlama ayarı

`publish.sh` scriptleri GitHub'a göndermek için `GH_PAGES_TOKEN` ortam değişkenini kullanır. Bu, sadece `kcglr/card-pages` reposuna Contents ve Pages yazma yetkisi olan bir fine-grained token. Token zip'te yok; kendi ortamında ayarlaman gerekir:

```bash
export GH_PAGES_TOKEN=...
```

## Otomatik güncelleme

Her pazartesi sabah 05:00 civarı (İstanbul) arama sitesinin verisi yeniden oluşturulup yayınlanıyor. Sadece hata olursa haber veriliyor.

## Notlar

- Fiyatlar TCGplayer kaynaklı, yani ağırlıklı ABD piyasası. Diğer marketler için linklere tıklayıp bakmak gerekiyor.
- Çince kartların çoğu PriceCharting'de yok, orada boş sonuç normal.
- "Search PriceCharting" yalnızca kart adı, numarası ve diliyle arar (ör. `Bulbasaur 1 Japanese`). "No results found" çıkarsa o baskı PriceCharting'de listelenmiyor demektir.
