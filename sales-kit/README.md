# Satış Masası · Haritalar

Türkiye ve ihracat için ticari mobilya satış takibi. Ana menüden, firma aramasından veya anahtar kelime sonuç ekranından açılır. Uygulama 32 sektör, 35 faaliyet örneği ve 15 etkinlikle birlikte çalışır. Ürün bağlantıları Kahve Köşem ve POURBLOCK'a gider.

## Kullanım

1. Özel sağlık filtresiyle Türkiye'deki 484 özel tesise, sağlık turizmi filtresiyle 680 tesise ulaşın. Körfez otelleri filtresinde 267 kayıt var. Avrupa kahve ekipmanı ve kongre kısayolları seçili örnekleri getirir.
2. Bir firmanın ayrıntısından ürün, muhatap ve proje sinyalini kontrol edin. Haritalar araması şehir ve sektör alanlarını hazırlar. Firma ve anahtar kelime sayfalarında yalnızca açık sayfayı içe aktarabilirsiniz. Daha geniş kapsam için CSV veya şehir dosyalarını kullanın.
3. Yeni proje tarihini, ölçüleri, satın alma yetkilisini ve adedi teyit edin. Proje büyüklüğü, tekrar ve erişim bir satış varsayımıdır. Başlangıç puanı en çok 75'tir. Doğrudan görüşme aşaması en çok 25 puan ekler. Aşama ve kanıt kullanıcı beyanıdır. Kayıt veya web adresi alım talebi anlamına gelmez.
4. Takibe alınan kayıtlar tarayıcının IndexedDB alanında saklanır. Aynı site ve profil içinde kullanılır. Cihaz veya profil değişikliğinden önce takip yedeği alın. Bir yedeği geri yüklemek var olan kayıtların üzerine yazmaz. İçe aktarılan diğer geçici sonuçları CSV ile saklayın. Kişisel verileri, dışa aktarımları ve yerel yedekleri depoya eklemeyin.

## Veri ve lisans

26 Aralık 2026 kesiti 43.782 kaynak satırı ve 35 örnek içerir. Aynı kurum birden fazla dizinde görünebilir. Kurum bazında tekil müşteri sayısı hesaplanmaz. Etkinlik tarihlerini ve muhatabı iletiden önce kontrol edin.

| Kaynak | Seçim ve dönüşüm | Kayıt | Lisans |
| --- | --- | ---: | --- |
| [TurkClinics Guide (2026)](https://github.com/turkclinicsguide/licensed-health-tourism-facilities-turkey) · [sağlayıcı](https://www.turkclinicsguide.com/open-data) | 29.10.2026 sağlık turizmi kesiti, 55 il, tür ve adres | 680 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [Research Organization Registry](https://github.com/ror-community/ror-data) | v2.17, sağlık, seçili eğitim ve adıyla sınıflandırılan şirketler | 34.252 | CC0 |
| [EVENTTHING](https://github.com/eventthing-ai/venue-library) | Açık durumdaki oteller, seçili fuar alanları, AVM ve spor tesisleri | 5.580 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [OurAirports](https://github.com/davidmegginson/ourairports-data) | Tarifeli orta ve büyük havalimanları | 3.270 | Public domain |

Kayıtlar sadeleştirildi. Ülke kodları ve bazı şehir adları eşleştirildi, ürün grupları eklendi. İlaç ve biyoteknolojideki 1.875 ROR satırı şirket adı eşleşmesine dayanır. Tam kapsamlı sektör sicili olarak kullanmayın. Kaynak sürümleri ve Git nesneleri sources.json içindedir. GitHub dizinlerinin yenilenmesi kontrollü yeniden derleme gerektirir. Otomatik veri toplama yoktur. Tarayıcıya eklenen [Fuse.js](https://github.com/krisk/Fuse) ve [Papa Parse](https://github.com/mholt/PapaParse) sürümleri kilitlidir. Lisans metinleri derlenmiş betiğin başındadır.

## Yayın ve geri alma

Mevcut Haritalar kurulumunun şehir dosyaları ve API ayarları korunmalıdır. Yeni kurulumda da hosting/data dizini ayrıca sağlanır. Bu dizin Git'e dahil değildir. Yalnızca modül verileri ile çalışmak için şehir dosyaları zorunlu değildir. HTTPS veya localhost, güncel Chrome ya da Edge, DecompressionStream, Web Crypto ve kalıcı takip için IndexedDB gerekir.

- Python hizmetinde bu sürümün app.py, hosting/index.html, hosting/satis.js ve beş adet hosting/satis-*.json.gz dosyasını birlikte yayınlayın. Hizmeti mevcut yöneticisi üzerinden yeniden başlatın. İnternete açık Python erişim politikasını değiştirmeyin.
- Ayrı bir v12.2.0 statik yayın dizininde aşağıdaki komutları deponun kökünden çalıştırın. İlk komut salt okunur. Kurucu hedef index.html ve app.js içeriklerini denetler. Mevcut farklı dosya varsa durur. Paketler önce, giriş sayfası en son yayınlanır. Veriler, uygulamanın diğer dosyaları ve API'ler değişmez.

~~~sh
python3 sales-kit/install_static.py "$WEBROOT"
python3 sales-kit/install_static.py "$WEBROOT" --apply
~~~

WEBROOT gerçek statik yayın dizinidir. Sıkıştırılmış paketler HTTP'de ham gzip dosyası olarak sunulmalıdır. Sunucu ikinci kez Content-Encoding eklememelidir. Ana sayfayı yenileyip 43.817 başlangıç kaydını, Özel sağlık filtresinde 484 satırı ve mevcut şehir taramasını kontrol edin. Hatalı veya eksik paketler ekranda isimle gösterilir. Geri dönüş için aynı kurucuyu --undo ile çalıştırın. Bu işlem giriş satırını kaldırır ve önbellekteki sayfalar için paketleri yerinde bırakır. Depodan yapılan dağıtımda ilgili commit'i git revert ile geri alıp yeniden yayınlayın. Tarayıcı kayıtlarını önce yedekleyin.

## Geliştirme

Python 3.11+, Node 20+. Derlenmiş paketler hazırdır. Veriyi yenilemek için kaynak sürümlerini, ilgili lisansları, sayıları ve testleri birlikte kontrol edin. Kaynaklar değişirse yeni ve boş bir SOURCE_CACHE kullanın. Çalışma dizini dışa aktarımlarını sürüm kontrolüne eklemeyin.

~~~sh
cd sales-kit
npm ci --ignore-scripts
python3 datasets.py
python3 build.py --portable
cd ..
node --check hosting/satis.js
node --test tests/sales_masasi.test.cjs
~~~

Yerel sürümler tmp/portable altında oluşur. Tarayıcı eklentisi sadece belirtilen Haritalar adresinde çalışır. Ana menüde modül doğrudan açılıyorsa eklentiyi devre dışı bırakın.

## Sınırlar

Tek şehir dosyasının açılmış boyut sınırı 140 MiB. Tarama başına en fazla 20.000 satır aday ekranına alınır. Çok geniş aramalarda pay şehirler arasında bölünür. Sonuç sayısı sınıra ulaşırsa ülke, şehir ve sektör bazında taramayı bölün. Eksik dosyalar ayrıca gösterilir. Bir satırdaki web alanı adres biçimi bakımından denetlenir. Alan adının çalışması veya karar sahibine ait olması garanti edilmez. İçe aktarım UTF-8 CSV, 25 MB ve 50.000 satırla sınırlıdır. Çıktılar formül başlangıçlarına karşı kaçış uygular. Ortak kullanıcı, merkezi satış veritabanı, otomatik ileti gönderimi ve ödeme doğrulaması kapsam dışındadır.
