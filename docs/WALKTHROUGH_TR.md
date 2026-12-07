# Kod Rehberi: Bloom Filter Benchmark

Bu belge, projeyi ikinci sınıf Bilgisayar Mühendisliği seviyesinde ve kod sırasına göre açıklar. Amaç her satırı ezberlemek değil; programın hangi işi neden yaptığını anlamaktır.

## 1. Projenin sorusu

Toplam bellek bütçesi aynı kalırken, belleği sorgu yoğunluğuna göre gruplar arasında yeniden dağıtmak yanlış pozitifleri azaltıyor mu? Azaltıyorsa, filtreleri yeniden kurmanın maliyetine değer mi?

Karşılaştırdığımız üç sürüm:

- **V0:** Bütün anahtarlar tek Bloom filter içinde.
- **V1:** Veriler gruplara ayrılmış; her grupta ayrı filtre var. Bellek, gruptaki anahtar sayısına göre sabit dağıtılıyor.
- **V2:** V1 ile aynı gruplar var; gözlenen sorgu sayımlarına göre bellek belirli aralıklarla yeniden dağıtılıyor ve filtreler yeniden kuruluyor.

Burada veri kümesi deney boyunca sabit. Değişen, sorguların hangi gruplara ne sıklıkta geldiği.

## 2. Bloom filter fikri

Bloom filter, özgün anahtarları içinde saklamaz. Anahtarı eklerken hash değerlerinden bit dizisinde bazı konumlar bulur ve bu bitleri 1 yapar. Sorguda aynı konumlara tekrar bakar.

- Kontrol edilen konumlardan biri 0 ise anahtar kesinlikle eklenmemiştir.
- Bütün konumlar 1 ise anahtar eklenmiş olabilir. Başka anahtarlar da aynı bitleri 1 yapmış olabileceğinden yanlış pozitif oluşabilir.
- Ekleme işlemi bitleri yalnızca 0'dan 1'e çevirdiği için, normal kullanımda eklenmiş bir anahtar için yanlış negatif beklemeyiz.

## 3. BloomFilter sınıfı — `benchmark.py`

### Filtreyi oluşturma

`BloomFilter(bit_count, hash_count)` iki ayar alır:

- `bit_count` = (m): filtredeki mantıksal bit konumu sayısı.
- `hash_count` = (k): her anahtar için hesaplanan bit konumu sayısı.

`bytearray((bit_count + 7) // 8)` bu bitleri tutacak sıfırlarla dolu byte dizisini ayırır. Bir byte 8 bit tuttuğundan, istenen bit sayısı 8'in katı değilse son byte'ta birkaç boş bit kalabilir.

### Uygun hash sayısı

Kodun genel kuralı:

\[
k = \max\left(1,\operatorname{round}\left(\frac{m}{n}\ln 2\right)\right)
\]

Burada (n), filtreye eklenmesi beklenen anahtar sayısıdır. Bu, Bloom filter için teorik olarak uygun hash sayısına yakın bir tam sayı verir. Çok fazla hash her zaman daha iyi değildir; çok fazla bit 1 olursa yanlış pozitif oranı artabilir.

`BloomFilter.sized_for(n, p)` hedef yanlış pozitif oranı (p) verilince boyut hesabı yapabilen yardımcı bir fonksiyondur. Benchmark'ın ana deney yolu sabit bellek karşılaştırdığı için çoğunlukla doğrudan (m) bütçesini kullanır.

### BLAKE2b ve indeksler

Kod `hashlib.blake2b` ile anahtar metninden 16 byte'lık bir özet alır. İlk 8 byte `a`, sonraki 8 byte `b` tamsayısına çevrilir; kod `b`'nin son bitini 1 yaparak onu tek sayıya dönüştürür.

Sonra şu kodla konumlar üretilir:

\[
g_i(x)=(a+i\,b)\bmod m,\quad i=0,1,\ldots,k-1
\]

BLAKE2b hazır Python hash algoritmasıdır. Özeti iki sayıya ayırma ve bu sayılardan konum üretme yöntemi ise bizim uygulama tercihimizdir. Bu yaklaşım double hashing olarak bilinir. `b`'yi tek yapmak, çift boyutlu bit dizilerinde çift adımın bazı konumları tamamen atlamasını önler; fakat her `m` için tüm olası konumları dolaşmayı tek başına garanti etmez. Bu benchmark'ta (k) küçük ve (m) büyük tutuluyor; stride-coprime iyileştirmesi sonraki mühendislik işi olarak not edilmiştir.

### Bit ekleme ve sorgu

`add(key)`, hesaplanan her indeksi byte numarası ve byte içindeki bit sırasına çevirip yalnızca o biti 1 yapar. Byte'ın geri kalan bitlerine dokunmaz.

`possibly_contains(key)`, aynı konumları yeniden hesaplar. `all(...)` bütün konumlar 1 ise doğru, herhangi biri 0 ise yanlış döndürür. Buradaki `True`, kesin üyelik değil “olabilir” anlamındadır.

## 4. Bellek tahsisi

`proportional_bits` V1 içindir. En az bir byte'ı her filtreye ayırır, kalan bütçeyi gruplardaki kayıt sayısına göre dağıtır. Böylece tahsis, sorgu sıklığından bağımsız ve sabit kalır.

`allocate_bits` V2 içindir. Teorik yanlış pozitif yaklaşımı:

\[
p_i\approx\exp\left(- (\ln 2)^2\frac{m_i}{n_i}\right)
\]

Toplam beklenen yanlış pozitifleri azaltmak için ağırlıklı amaç:

\[
\min\sum_i w_i\exp\left(- (\ln 2)^2\frac{m_i}{n_i}\right),
\quad \sum_i m_i=M,\quad m_i\ge 8
\]

Burada (n_i) gruptaki kayıt sayısı, (w_i) o gruba gelen sorguların gözlenen payı, (m_i) ayrılan bit, (M) toplam bit bütçesidir. Kod kapalı formüldeki Lagrange çarpanını ikili aramayla yaklaşık bulur; sonra tahsisleri byte sınırına yuvarlayıp toplam bütçeyi korur.

Gerçek sistem filtreye gelen sorgunun pozitif mi negatif mi olduğunu bilemez. Bu yüzden V2 yalnızca gruba gelen toplam istekleri sayar; üyelik etiketini algoritmaya vermez. Sentetik üreticide pozitif/negatif seçimi partition seçiminden bağımsız olduğundan, toplam istek payı negatif sorgu payı için makul bir vekildir. Bu varsayım gerçek veride her zaman doğru olmayabilir.

## 5. İş yükü ve deney akışı

`Config`, komut satırından gelen ayarları bir arada tutar: kayıt/sorgu sayıları, partition sayısı, bit bütçesi, negatif sorgu oranı, dağılım ve rastgele seed.

`distribution_weights`, sorgu olasılığını gruplara verir:

- `uniform`: yaklaşık eşit dağılım.
- `zipf`: bazı gruplar daha sık sorgulanır; `zipf_alpha` çarpıklığı ayarlar.
- `hotspot`: sorgu trafiği az sayıda grupta yoğunlaşır.

`run` önce örnek anahtarları gruplara koyar, sonra tüm sorgu izini bir defa üretir. Aynı iz V0, V1 ve V2'ye verilir; bu karşılaştırmayı adil tutar. Bir sorguda hangi partition'a bakılacağı üretilen sorgu ile birlikte bellidir.

V2, `adaptation_interval` sorguda bir kez, son pencerenin gözlenen grup istek payını kullanıp bellek dağıtımını yeniden hesaplar ve her filtreyi saklanan özgün anahtarlardan yeniden kurar. Bu projede yeniden kurulum maliyeti ölçülür; özgün anahtarları saklama ve yeniden kurulum anındaki tepe bellek ise mevcut bellek metriğine dahil değildir.

## 6. Ölçümler ve CSV

Özet CSV'de:

- `false_positives`: eklenmemiş anahtara “olabilir” denilen sorgu sayısı.
- `false_negatives`: eklenmiş anahtarın kaçırıldığı sorgu sayısı; beklenen değer sıfır.
- `fpr`: yanlış pozitif / negatif sorgu sayısı.
- `filter_memory_bytes`: bit dizilerinin byte sayısı; Python nesne ve anahtar belleğini içermez.
- `avg_query_us`, `p95_query_us`, `p99_query_us`: Python'daki sorgu ölçüm süreleri.
- `rebuilds`, `rebuild_ms`: V2'nin yeniden kurulum sayısı ve toplam süresi.

Zaman serisi CSV her sorgu penceresinde ölçülen yanlış pozitif oranını kaydeder. Grafik betiği gerçek CSV'yi çizer; sonuç uydurmaz.

## 7. Tercihler ve sınırlar

- Python seçimi, deneyi kolay anlaşılır ve değiştirilebilir tutmak içindir. Python gecikmeleri C++ üretim performansı olarak yorumlanmamalıdır.
- Aynı hash yöntemi ve aynı sorgu izi V0/V1/V2 içinde kullanılır. Böylece ölçülen farklar sürüm stratejilerinden kaynaklanır.
- BLAKE2b sabit ve tekrarlanabilir bir başlangıç tercihi; kriptografik güvenlik Bloom filter için zorunlu değildir. Başka bir hash ile karşılaştırma yapılacaksa tüm sürümlerde birlikte değiştirilmelidir.
- `filter_memory_bytes` yalnızca packed byte dizilerini sayar. Python nesne overhead'i, saklanan özgün anahtarlar ve query trace belleği dahil değildir.
- Tüm iz bellekte tutulduğu için çok büyük sorgu sayılarında ek bellek gerekir.
- Negatif sorgu oranı 1 ise pozitif sorgu olmadığı için false negative kontrolü yapılmaz; `fpr` negatif sorgular üzerinden hesaplanır.
- İş yükü kayma türleri kod ve testlerle doğrulanmadan sonuç üretiminde kullanılmamalıdır. Özellikle abrupt/periodic/gradual tanımlarını ayrı ve net deney senaryoları haline getirmek gerekir.
- Bu proje klasöründeki C++ taslak aktif Python deposundan ayrılmıştır. Bu README'deki sonuç/komutlar Python sürümüne aittir.

## 8. Bu araştırmanın iddia sınırı

Deney, kontrollü sentetik iş yüklerinde statik ve dinamik bellek dağıtımının yanlış pozitif oranı üzerindeki etkisini inceleyebilir. Gerçek hizmetlerde aynı kazanç olacağını tek başına kanıtlamaz. Sonuçları raporlarken seed'ler, ayarlar, bellek tanımı ve V2'nin negatif sorgu dağılımı vekili açıkça yazılmalıdır.
