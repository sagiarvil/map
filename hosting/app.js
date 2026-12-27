'use strict';

(function () {
  const $ = id => document.getElementById(id);
  const fmt = n => Number(n || 0).toLocaleString('tr-TR');
  const PAGE_SIZE = 100;
  let LOCAL_API = (
    typeof window !== 'undefined' &&
    window.location &&
    (window.location.hostname === '127.0.0.1' || window.location.hostname === 'localhost')
  ) ? window.location.origin : 'http://127.0.0.1:8765';

  const TR_PROVINCES = [
    'Adana', 'Adıyaman', 'Afyonkarahisar', 'Ağrı', 'Aksaray', 'Amasya', 'Ankara', 'Antalya',
    'Ardahan', 'Artvin', 'Aydın', 'Balıkesir', 'Bartın', 'Batman', 'Bayburt', 'Bilecik',
    'Bingöl', 'Bitlis', 'Bolu', 'Burdur', 'Bursa', 'Çanakkale', 'Çankırı', 'Çorum',
    'Denizli', 'Diyarbakır', 'Düzce', 'Edirne', 'Elazığ', 'Erzincan', 'Erzurum', 'Eskişehir',
    'Gaziantep', 'Giresun', 'Gümüşhane', 'Hakkari', 'Hatay', 'Iğdır', 'Isparta', 'İstanbul',
    'İzmir', 'Kahramanmaraş', 'Karabük', 'Karaman', 'Kars', 'Kastamonu', 'Kayseri', 'Kırıkkale',
    'Kırklareli', 'Kırşehir', 'Kilis', 'Kocaeli', 'Konya', 'Kütahya', 'Malatya', 'Manisa',
    'Mardin', 'Mersin', 'Muğla', 'Muş', 'Nevşehir', 'Niğde', 'Ordu', 'Osmaniye',
    'Rize', 'Sakarya', 'Samsun', 'Siirt', 'Sinop', 'Sivas', 'Şanlıurfa', 'Şırnak',
    'Tekirdağ', 'Tokat', 'Trabzon', 'Tunceli', 'Uşak', 'Van', 'Yalova', 'Yozgat', 'Zonguldak'
  ];

  // West, South, East, North full-province boxes for fast discovery
  const CITY_BOXES = {
    'İzmir': '26.22,37.88,28.50,39.38',
    'İstanbul': '28.00,40.80,29.95,41.55',
    'Ankara': '31.80,39.40,33.60,40.45',
    'Bursa': '28.15,39.75,29.95,40.60',
    'Kayseri': '34.90,38.40,36.00,39.05',
    'Konya': '32.10,37.45,33.15,38.30',
    'Antalya': '29.60,36.15,32.30,37.25',
    'Gaziantep': '36.95,36.80,38.05,37.45',
    'Adana': '34.80,36.55,36.15,37.65',
    'Mersin': '33.20,36.10,35.10,37.15',
    'Kocaeli': '29.20,40.60,30.35,41.20',
    'Denizli': '28.65,37.35,29.95,38.25',
    'Manisa': '27.15,38.30,28.90,39.25',
    'Sakarya': '30.10,40.45,31.05,41.15',
    'Eskişehir': '30.20,39.40,31.50,40.10',
    'Aydın': '27.15,37.30,28.85,38.10',
    'Muğla': '27.20,36.35,29.35,37.45',
    'Samsun': '35.40,41.00,37.15,41.75',
    'Hatay': '35.75,35.85,36.70,36.95',
    'Tekirdağ': '26.85,40.75,28.15,41.55',
    'Balıkesir': '26.60,39.15,28.65,40.45',
    'Kahramanmaraş': '36.15,37.20,37.75,38.35',
    'Şanlıurfa': '37.85,36.65,40.15,37.95',
    'Diyarbakır': '39.50,37.45,41.25,38.65',
    'Trabzon': '39.15,40.55,40.45,41.15'
  };

  const DEFAULT_DISTRICTS = {
    'İzmir': [
      'Aliağa', 'Balçova', 'Bayındır', 'Bayraklı', 'Bergama', 'Beydağ', 'Bornova', 'Buca',
      'Çeşme', 'Çiğli', 'Dikili', 'Foça', 'Gaziemir', 'Güzelbahçe', 'Karabağlar', 'Karaburun',
      'Karşıyaka', 'Kemalpaşa', 'Kınık', 'Kiraz', 'Konak', 'Menderes', 'Menemen', 'Narlıdere',
      'Ödemiş', 'Seferihisar', 'Selçuk', 'Tire', 'Torbalı', 'Urla'
    ],
    'İstanbul': [
      'Arnavutköy', 'Ataşehir', 'Avcılar', 'Bağcılar', 'Bahçelievler', 'Bakırköy', 'Başakşehir',
      'Bayrampaşa', 'Beşiktaş', 'Beykoz', 'Beylikdüzü', 'Beyoğlu', 'Büyükçekmece', 'Çekmeköy',
      'Esenler', 'Esenyurt', 'Eyüpsultan', 'Fatih', 'Gaziosmanpaşa', 'Güngören', 'Kadıköy',
      'Kağıthane', 'Kartal', 'Küçükçekmece', 'Maltepe', 'Pendik', 'Sancaktepe', 'Sarıyer',
      'Silivri', 'Sultanbeyli', 'Sultangazi', 'Şişli', 'Tuzla', 'Ümraniye', 'Üsküdar', 'Zeytinburnu'
    ],
    'Ankara': [
      'Altındağ', 'Çankaya', 'Etimesgut', 'Gölbaşı', 'Kahramankazan', 'Keçiören', 'Mamak',
      'Polatlı', 'Pursaklar', 'Sincan', 'Yenimahalle', 'Akyurt', 'Çubuk', 'Elmadağ'
    ],
    'Bursa': [
      'İnegöl', 'Nilüfer', 'Osmangazi', 'Yıldırım', 'Gemlik', 'Gürsu', 'Kestel',
      'Mudanya', 'Mustafakemalpaşa', 'Karacabey', 'Orhangazi'
    ],
    'Kayseri': ['Melikgazi', 'Kocasinan', 'Talas', 'İncesu', 'Develi']
  };

  // 46 Global Trade Countries -> English Name, ISO-2 & Major Commercial Cities
  const GLOBAL_COUNTRIES = {
    'Türkiye': { en: 'Turkey', iso: 'TR', cities: TR_PROVINCES },
    'Almanya': { en: 'Germany', iso: 'DE', cities: ['Berlin', 'München', 'Hamburg', 'Köln', 'Frankfurt', 'Stuttgart', 'Düsseldorf', 'Dortmund', 'Essen', 'Nürnberg', 'Hannover', 'Bremen', 'Leipzig'] },
    'İngiltere': { en: 'United Kingdom', iso: 'GB', cities: ['London', 'Manchester', 'Birmingham', 'Leeds', 'Glasgow', 'Liverpool', 'Bristol', 'Sheffield', 'Edinburgh', 'Leicester'] },
    'Hollanda': { en: 'Netherlands', iso: 'NL', cities: ['Amsterdam', 'Rotterdam', 'Den Haag', 'Utrecht', 'Eindhoven', 'Tilburg', 'Groningen', 'Breda', 'Arnhem'] },
    'Fransa': { en: 'France', iso: 'FR', cities: ['Paris', 'Lyon', 'Marseille', 'Toulouse', 'Nice', 'Nantes', 'Strasbourg', 'Bordeaux', 'Lille', 'Montpellier'] },
    'İtalya': { en: 'Italy', iso: 'IT', cities: ['Milano', 'Roma', 'Torino', 'Napoli', 'Bologna', 'Firenze', 'Genova', 'Verona', 'Bari', 'Brescia'] },
    'İspanya': { en: 'Spain', iso: 'ES', cities: ['Madrid', 'Barcelona', 'Valencia', 'Sevilla', 'Zaragoza', 'Málaga', 'Bilbao', 'Alicante', 'Murcia'] },
    'Belçika': { en: 'Belgium', iso: 'BE', cities: ['Brussels', 'Antwerp', 'Ghent', 'Charleroi', 'Liège', 'Bruges', 'Leuven'] },
    'Avusturya': { en: 'Austria', iso: 'AT', cities: ['Wien', 'Graz', 'Linz', 'Salzburg', 'Innsbruck', 'Klagenfurt'] },
    'İsviçre': { en: 'Switzerland', iso: 'CH', cities: ['Zürich', 'Genève', 'Basel', 'Bern', 'Lausanne', 'Winterthur', 'Luzern'] },
    'Polonya': { en: 'Poland', iso: 'PL', cities: ['Warszawa', 'Kraków', 'Wrocław', 'Poznań', 'Gdańsk', 'Łódź', 'Katowice'] },
    'Romanya': { en: 'Romania', iso: 'RO', cities: ['București', 'Cluj-Napoca', 'Timișoara', 'Iași', 'Constanța', 'Brașov'] },
    'Bulgaristan': { en: 'Bulgaria', iso: 'BG', cities: ['Sofia', 'Plovdiv', 'Varna', 'Burgas', 'Ruse', 'Stara Zagora'] },
    'Yunanistan': { en: 'Greece', iso: 'GR', cities: ['Athens', 'Thessaloniki', 'Patras', 'Heraklion', 'Larissa'] },
    'Çekya': { en: 'Czechia', iso: 'CZ', cities: ['Praha', 'Brno', 'Ostrava', 'Plzeň'] },
    'Macaristan': { en: 'Hungary', iso: 'HU', cities: ['Budapest', 'Debrecen', 'Szeged', 'Győr'] },
    'İsveç': { en: 'Sweden', iso: 'SE', cities: ['Stockholm', 'Göteborg', 'Malmö', 'Uppsala'] },
    'Danimarka': { en: 'Denmark', iso: 'DK', cities: ['Copenhagen', 'Aarhus', 'Odense', 'Aalborg'] },
    'Norveç': { en: 'Norway', iso: 'NO', cities: ['Oslo', 'Bergen', 'Stavanger', 'Trondheim'] },
    'Portekiz': { en: 'Portugal', iso: 'PT', cities: ['Lisboa', 'Porto', 'Braga', 'Coimbra'] },
    'İrlanda': { en: 'Ireland', iso: 'IE', cities: ['Dublin', 'Cork', 'Limerick', 'Galway'] },
    'Sırbistan': { en: 'Serbia', iso: 'RS', cities: ['Belgrade', 'Novi Sad', 'Niš'] },
    'Bosna Hersek': { en: 'Bosnia and Herzegovina', iso: 'BA', cities: ['Sarajevo', 'Banja Luka', 'Tuzla', 'Mostar'] },
    'Arnavutluk': { en: 'Albania', iso: 'AL', cities: ['Tirana', 'Durrës', 'Vlorë'] },
    'Hırvatistan': { en: 'Croatia', iso: 'HR', cities: ['Zagreb', 'Split', 'Rijeka', 'Osijek'] },
    'BAE': { en: 'United Arab Emirates', iso: 'AE', cities: ['Dubai', 'Abu Dhabi', 'Sharjah', 'Ajman', 'Ras Al Khaimah'] },
    'Suudi Arabistan': { en: 'Saudi Arabia', iso: 'SA', cities: ['Riyadh', 'Jeddah', 'Dammam', 'Mecca', 'Medina', 'Khobar'] },
    'Katar': { en: 'Qatar', iso: 'QA', cities: ['Doha', 'Al Rayyan', 'Al Wakrah'] },
    'Kuveyt': { en: 'Kuwait', iso: 'KW', cities: ['Kuwait City', 'Hawalli', 'Salmiya'] },
    'Umman': { en: 'Oman', iso: 'OM', cities: ['Muscat', 'Salalah', 'Sohar'] },
    'Bahreyn': { en: 'Bahrain', iso: 'BH', cities: ['Manama', 'Riffa', 'Muharraq'] },
    'Irak': { en: 'Iraq', iso: 'IQ', cities: ['Erbil', 'Baghdad', 'Basra', 'Sulaymaniyah', 'Duhok', 'Mosul'] },
    'Ürdün': { en: 'Jordan', iso: 'JO', cities: ['Amman', 'Zarqa', 'Irbid', 'Aqaba'] },
    'Azerbaycan': { en: 'Azerbaijan', iso: 'AZ', cities: ['Bakü', 'Ganja', 'Sumqayit', 'Lankaran'] },
    'KKTC': { en: 'Northern Cyprus', iso: 'CY', cities: ['Lefkoşa', 'Girne', 'Gazimağusa', 'Güzelyurt'] },
    'Kazakistan': { en: 'Kazakhstan', iso: 'KZ', cities: ['Almaty', 'Astana', 'Shymkent', 'Atyrau'] },
    'Özbekistan': { en: 'Uzbekistan', iso: 'UZ', cities: ['Tashkent', 'Samarkand', 'Bukhara', 'Namangan'] },
    'Gürcistan': { en: 'Georgia', iso: 'GE', cities: ['Tbilisi', 'Batumi', 'Kutaisi'] },
    'Rusya': { en: 'Russia', iso: 'RU', cities: ['Moscow', 'Saint Petersburg', 'Kazan', 'Novosibirsk', 'Yekaterinburg', 'Krasnodar'] },
    'ABD': { en: 'United States', iso: 'US', cities: ['New York', 'Los Angeles', 'Chicago', 'Houston', 'Miami', 'Dallas', 'Atlanta', 'Boston', 'San Francisco', 'Seattle'] },
    'Kanada': { en: 'Canada', iso: 'CA', cities: ['Toronto', 'Montreal', 'Vancouver', 'Calgary', 'Ottawa'] },
    'Çin': { en: 'China', iso: 'CN', cities: ['Shanghai', 'Guangzhou', 'Shenzhen', 'Beijing', 'Yiwu', 'Hangzhou', 'Foshan'] },
    'Japonya': { en: 'Japan', iso: 'JP', cities: ['Tokyo', 'Osaka', 'Yokohama', 'Nagoya'] },
    'Güney Kore': { en: 'South Korea', iso: 'KR', cities: ['Seoul', 'Busan', 'Incheon'] },
    'Hindistan': { en: 'India', iso: 'IN', cities: ['Mumbai', 'New Delhi', 'Bengaluru', 'Chennai', 'Ahmedabad'] },
    'Mısır': { en: 'Egypt', iso: 'EG', cities: ['Cairo', 'Alexandria', 'Giza', 'New Cairo'] },
    'Fas': { en: 'Morocco', iso: 'MA', cities: ['Casablanca', 'Rabat', 'Tanger', 'Marrakech'] },
    'Cezayir': { en: 'Algeria', iso: 'DZ', cities: ['Algiers', 'Oran', 'Constantine'] }
  };

  // Zero-latency global city coordinates [lat, lon, halfSpan]
  const GLOBAL_CITY_COORDS = {
    'berlin': [52.5200, 13.4050, 0.16], 'munchen': [48.1351, 11.5820, 0.14], 'hamburg': [53.5511, 9.9937, 0.15],
    'koln': [50.9375, 6.9603, 0.13], 'frankfurt': [50.1109, 8.6821, 0.13], 'stuttgart': [48.7758, 9.1829, 0.12],
    'dusseldorf': [51.2277, 6.7735, 0.12], 'dortmund': [51.5136, 7.4653, 0.11], 'essen': [51.4556, 7.0116, 0.11],
    'nurnberg': [49.4521, 11.0767, 0.11], 'hannover': [52.3759, 9.7320, 0.12], 'bremen': [53.0793, 8.8017, 0.11],
    'leipzig': [51.3397, 12.3731, 0.11], 'london': [51.5074, -0.1278, 0.18], 'manchester': [53.4808, -2.2426, 0.13],
    'birmingham': [52.4862, -1.8904, 0.13], 'leeds': [53.8008, -1.5491, 0.12], 'glasgow': [55.8642, -4.2518, 0.12],
    'amsterdam': [52.3676, 4.9041, 0.13], 'rotterdam': [51.9244, 4.4777, 0.12], 'den haag': [52.0705, 4.3007, 0.10],
    'utrecht': [52.0907, 5.1214, 0.10], 'eindhoven': [51.4416, 5.4697, 0.10], 'paris': [48.8566, 2.3522, 0.15],
    'lyon': [45.7640, 4.8357, 0.12], 'marseille': [43.2965, 5.3698, 0.12], 'milano': [45.4642, 9.1900, 0.14],
    'roma': [41.9028, 12.4964, 0.16], 'torino': [45.0703, 7.6869, 0.12], 'bologna': [44.4949, 11.3426, 0.11],
    'madrid': [40.4168, -3.7038, 0.16], 'barcelona': [41.3874, 2.1686, 0.14], 'valencia': [39.4699, -0.3763, 0.11],
    'brussels': [50.8503, 4.3517, 0.12], 'antwerp': [51.2194, 4.4025, 0.11], 'wien': [48.2082, 16.3738, 0.14],
    'zurich': [47.3769, 8.5417, 0.11], 'geneve': [46.2044, 6.1432, 0.10], 'warszawa': [52.2297, 21.0122, 0.15],
    'bucuresti': [44.4268, 26.1025, 0.14], 'sofia': [42.6977, 23.3219, 0.13], 'plovdiv': [42.1354, 24.7453, 0.10],
    'athens': [37.9838, 23.7275, 0.14], 'thessaloniki': [40.6401, 22.9444, 0.11], 'praha': [50.0755, 14.4378, 0.14],
    'budapest': [47.4979, 19.0402, 0.14], 'stockholm': [59.3293, 18.0686, 0.14], 'copenhagen': [55.6761, 12.5683, 0.13],
    'oslo': [59.9139, 10.7522, 0.12], 'lisboa': [38.7223, -9.1393, 0.13], 'dublin': [53.3498, -6.2603, 0.13],
    'belgrade': [44.7866, 20.4489, 0.13], 'sarajevo': [43.8563, 18.4131, 0.10], 'tirana': [41.3275, 19.8187, 0.10],
    'zagreb': [45.8150, 15.9819, 0.12], 'dubai': [25.2048, 55.2708, 0.18], 'abu dhabi': [24.4539, 54.3773, 0.16],
    'sharjah': [25.3463, 55.4209, 0.12], 'riyadh': [24.7136, 46.6753, 0.18], 'jeddah': [21.4858, 39.1925, 0.16],
    'doha': [25.2854, 51.5310, 0.14], 'kuwait city': [29.3759, 47.9774, 0.14], 'muscat': [23.5880, 58.3829, 0.14],
    'manama': [26.2285, 50.5860, 0.10], 'erbil': [36.1901, 44.0091, 0.13], 'baghdad': [33.3152, 44.3661, 0.16],
    'amman': [31.9454, 35.9284, 0.14], 'baku': [40.4093, 49.8671, 0.15], 'lefkosa': [35.1856, 33.3823, 0.10],
    'girne': [35.3364, 33.3199, 0.09], 'almaty': [43.2220, 76.8512, 0.15], 'astana': [51.1694, 71.4491, 0.14],
    'tashkent': [41.2995, 69.2401, 0.15], 'tbilisi': [41.7151, 44.8271, 0.13], 'batumi': [41.6168, 41.6367, 0.09],
    'moscow': [55.7558, 37.6173, 0.20], 'saint petersburg': [59.9311, 30.3609, 0.18],
    'new york': [40.7128, -74.0060, 0.18], 'los angeles': [34.0522, -118.2437, 0.18], 'chicago': [41.8781, -87.6298, 0.16],
    'houston': [29.7604, -95.3698, 0.16], 'miami': [25.7617, -80.1918, 0.15], 'toronto': [43.6532, -79.3832, 0.16],
    'shanghai': [31.2304, 121.4737, 0.18], 'guangzhou': [23.1291, 113.2644, 0.16], 'shenzhen': [22.5431, 114.0579, 0.16],
    'tokyo': [35.6762, 139.6503, 0.18], 'seoul': [37.5665, 126.9780, 0.16], 'mumbai': [19.0760, 72.8777, 0.16],
    'cairo': [30.0444, 31.2357, 0.17], 'casablanca': [33.5731, -7.5898, 0.14], 'algiers': [36.7538, 3.0588, 0.13]
  };

  const OSM_SECTOR_TAGS = {
    mobilya: ['["shop"="furniture"]', '["craft"="carpenter"]', '["craft"="upholsterer"]', '["shop"="kitchen"]', '["shop"="bed"]', '["shop"="interior_decoration"]'],
    mutfak: ['["shop"="kitchen"]', '["craft"="cabinet_maker"]', '["shop"="appliance"]', '["shop"="furniture"]'],
    ahsap: ['["craft"="carpenter"]', '["craft"="sawmill"]', '["shop"="timber"]', '["shop"="doityourself"]'],
    dekorasyon: ['["shop"="interior_decoration"]', '["shop"="curtain"]', '["shop"="carpet"]', '["shop"="lighting"]', '["office"="interior_design"]'],
    insaat: ['["office"="construction_company"]', '["shop"="trade"]', '["shop"="building_materials"]', '["shop"="hardware"]'],
    muteahhit: ['["office"="construction_company"]', '["office"="architect"]', '["office"="engineer"]'],
    mimar: ['["office"="architect"]', '["office"="interior_design"]'],
    mimarlik: ['["office"="architect"]', '["office"="interior_design"]'],
    metal: ['["craft"="metal_construction"]', '["industrial"="metal"]', '["craft"="welder"]'],
    makina: ['["industrial"="machine_shop"]', '["craft"="machinist"]', '["industrial"="factory"]'],
    plastik: ['["industrial"="plastic"]', '["industrial"="packaging"]', '["industrial"="factory"]'],
    tekstil: ['["shop"="fabric"]', '["craft"="tailor"]', '["shop"="clothes"]', '["industrial"="textile"]'],
    giyim: ['["shop"="clothes"]', '["shop"="boutique"]', '["shop"="shoes"]'],
    lojistik: ['["office"="logistics"]', '["office"="transport"]', '["building"="warehouse"]', '["industrial"="logistics"]'],
    otomotiv: ['["shop"="car_repair"]', '["shop"="car_parts"]', '["shop"="car"]', '["shop"="tyres"]'],
    gida: ['["shop"="wholesale"]', '["shop"="supermarket"]', '["shop"="bakery"]', '["shop"="butcher"]', '["shop"="deli"]'],
    restoran: ['["amenity"="restaurant"]', '["amenity"="fast_food"]', '["amenity"="cafe"]'],
    otel: ['["tourism"="hotel"]', '["tourism"="guest_house"]', '["tourism"="apartment"]'],
    turizm: ['["shop"="travel_agency"]', '["tourism"="hotel"]'],
    elektrik: ['["craft"="electrician"]', '["shop"="electronics"]', '["shop"="lighting"]', '["office"="energy_supplier"]'],
    medikal: ['["shop"="medical_supply"]', '["amenity"="clinic"]', '["amenity"="doctors"]', '["amenity"="dentist"]', '["amenity"="hospital"]'],
    eczane: ['["amenity"="pharmacy"]', '["healthcare"="pharmacy"]'],
    kozmetik: ['["shop"="cosmetics"]', '["shop"="perfumery"]', '["shop"="beauty"]'],
    kuyumcu: ['["shop"="jewelry"]', '["craft"="jeweller"]'],
    kimya: ['["industrial"="chemical"]', '["shop"="chemist"]'],
    mermer: ['["craft"="stonemason"]', '["shop"="tiles"]'],
    cam: ['["craft"="glaziery"]', '["craft"="window_construction"]'],
    boya: ['["shop"="paint"]', '["craft"="painter"]'],
    isitma: ['["craft"="hvac"]', '["craft"="plumber"]'],
    asansor: ['["craft"="elevator"]', '["office"="company"]'],
    yazilim: ['["office"="it"]', '["office"="software"]', '["office"="telecommunication"]'],
    banka: ['["amenity"="bank"]', '["office"="financial"]'],
    tutun: ['["shop"="tobacco"]', '["shop"="e-cigarette"]'],
    avukat: ['["office"="lawyer"]', '["office"="notary"]'],
    emlak: ['["office"="estate_agent"]', '["office"="property_management"]'],
    sigorta: ['["office"="insurance"]'],
    kapi: ['["shop"="doors"]', '["craft"="carpenter"]', '["craft"="locksmith"]'],
    pencere: ['["craft"="window_construction"]', '["craft"="glaziery"]', '["shop"="window_blind"]'],
    seramik: ['["shop"="tiles"]', '["craft"="tiler"]', '["shop"="bathroom_furnishing"]'],
    hali: ['["shop"="carpet"]', '["shop"="flooring"]', '["shop"="interior_decoration"]'],
    forklift: ['["industrial"="machine_shop"]', '["shop"="trade"]', '["industrial"="logistics"]'],
    ambalaj: ['["industrial"="packaging"]', '["industrial"="plastic"]'],
    matbaa: ['["craft"="printer"]', '["shop"="copyshop"]']
  };

  const OVERPASS_MIRRORS = [
    'https://overpass.private.coffee/api/interpreter',
    'https://overpass-api.de/api/interpreter',
    'https://overpass.kumi.systems/api/interpreter',
    'https://maps.mail.ru/osm/tools/overpass/api/interpreter'
  ];

  // State
  let manifest = { shards: {}, districts: {}, taxonomy: {} };
  const shardCache = new Map(); // key -> { city, region, records }
  const mxCache = new Map();    // domain -> 'mx' | 'none'
  let turboConnected = false;
  let cloudApiConnected = false;
  let turboToken = '';
  let turboPollTimer = null;

  let activeRecords = [];       // All filtered records in Cloud/Memory mode
  let turboPageData = null;     // Server-side page response when using Turbo DB directly
  let currentOffset = 0;
  let activeMode = 'cloud';     // 'cloud' | 'turbo-db'
  let hasStartedSearch = false; // Never auto-populate results before user clicks "Firmaları Bul & Getir"
  let searchInFlight = false;
  let activeSearchSeq = 0;
  let activeSearchAbort = null;
  let turboIsPaused = false;
  let feedbackSortActive = false;
  let searchMapInstance = null;
  let searchMapMarkers = [];
  let h3MapInstance = null;

  const CATEGORY_TR = {
    'furniture store': 'Mobilya Mağazası',
    'furniture manufacturer': 'Mobilya Üreticisi',
    'furniture wholesaler': 'Toptan Mobilya',
    'furniture assembly': 'Mobilya Montaj & Uygulama',
    'office furniture store': 'Ofis Mobilyaları',
    'mattress store': 'Yatak & Baza Mağazası',
    'home goods store': 'Ev & Dekorasyon',
    'carpet store': 'Halı & Zemin Mağazası',
    'rug store': 'Halı & Kilim Mağazası',
    'lighting store': 'Aydınlatma & Avize',
    'interior design': 'İç Mimarlık & Tasarım',
    'kitchen remodeling': 'Mutfak & Dolap Tasarım',
    'cabinet maker': 'Mutfak & Mobilya İmalatı',
    'carpenter': 'Marangoz & Ahşap Atölyesi',
    'upholstery service': 'Koltuk Döşeme & İmalat',
    'woodworking': 'Ahşap İşleme & Doğrama',
    'hardware store': 'Yapı Market & Hırdavat',
    'building supply store': 'İnşaat & Yapı Malzemeleri',
    'general contractor': 'Müteahhitlik & İnşaat',
    'construction company': 'İnşaat Firması',
    'architectural designer': 'Mimarlık Ofisi',
    'metal fabricator': 'Metal & Çelik İmalat',
    'machine shop': 'Makina & Torna Sanayi',
    'industrial equipment': 'Endüstriyel Ekipman'
  };

  function formatCategoryLabel(cat, fallbackSector) {
    const raw = String(cat || '').trim();
    if (!raw) return fallbackSector || 'İşletme';
    const key = raw.toLowerCase();
    return CATEGORY_TR[key] || raw;
  }

  function resetResultsView(bannerMsg = '') {
    activeRecords = [];
    turboPageData = null;
    $('resultsSection').hidden = true;
    if ($('searchMapWrap')) $('searchMapWrap').hidden = true;
    if ($('toggleSearchMapBtn')) $('toggleSearchMapBtn').textContent = '🗺️ Haritada Göster';
    $('emptyPrompt').hidden = false;
    $('districtStrip').replaceChildren();
    $('resultsBody').replaceChildren();

    if (bannerMsg) {
      setStatus(bannerMsg, 'Hazır', false, null);
    } else {
      $('statusBanner').hidden = true;
    }
  }

  // Helpers
  function fold(s) {
    if (!s) return '';
    return String(s)
      .replace(/İ/g, 'i')
      .replace(/I/g, 'i')
      .replace(/ı/g, 'i')
      .toLowerCase()
      .normalize('NFKD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/[^a-z0-9]+/g, ' ')
      .trim();
  }

  function slugify(s) {
    return fold(s).replace(/\s+/g, '-');
  }

  function el(tag, text, cls) {
    const n = document.createElement(tag);
    if (text !== undefined && text !== null) n.textContent = text;
    if (cls) n.className = cls;
    return n;
  }

  function setStatus(msg, badgeText = '', isError = false, progress = null) {
    const banner = $('statusBanner');
    if (!msg) {
      banner.hidden = true;
      return;
    }
    banner.hidden = false;
    banner.classList.toggle('error', Boolean(isError));
    $('statusText').textContent = msg;
    $('statusSub').textContent = badgeText || '';
    $('statusSub').hidden = !badgeText;
    const track = $('progressTrack');
    const bar = $('progressBar');
    if (progress === null) {
      track.hidden = true;
    } else {
      track.hidden = false;
      bar.style.width = `${Math.max(4, Math.min(100, progress))}%`;
    }
  }

  const CLIENT_SECTOR_ALIASES = {
    mobilya: ['furniture', 'furniture store', 'cabinet maker', 'carpenter', 'meuble', 'meubles', 'mobilier', 'menuiserie', 'literie', 'moebel', 'schreinerei', 'tischlerei', 'mobili', 'arredamento', 'muebles', 'carpinteria', 'meubel', 'interieur', 'koltuk', 'yatak', 'marangoz'],
    mutfak: ['kitchen', 'kitchen furniture', 'cabinet maker', 'cuisine', 'cuisiniste', 'kueche', 'keuken', 'cucine', 'cocinas', 'ankastre'],
    ahsap: ['carpenter', 'woodworking', 'timber', 'menuiserie', 'bois', 'holz', 'schreinerei', 'legno', 'madera', 'hout', 'marangoz', 'kereste'],
    dekorasyon: ['interior design', 'home decor', 'decoration', 'luminaire', 'inneneinrichtung', 'arredamento', 'decoracion', 'interieur', 'perde', 'hali'],
    insaat: ['construction', 'contractor', 'building materials', 'batiment', 'travaux', 'bau', 'baustoffe', 'edilizia', 'costruzioni', 'construccion', 'bouw', 'yapi', 'muteahhit'],
    muteahhit: ['general contractor', 'construction company', 'batiment', 'travaux', 'bauunternehmen', 'costruzioni', 'construccion', 'bouwbedrijf', 'insaat'],
    tadilat: ['renovation', 'remodeling', 'travaux', 'sanierung', 'innenausbau', 'ristrutturazione', 'reformas', 'renovatie', 'dekorasyon'],
    mimar: ['architect', 'architecture', 'interior design', 'architecte', 'architekt', 'architetto', 'arquitecto', 'mimarlik'],
    mimarlik: ['architect', 'architecture', 'interior design', 'architecte', 'architekt', 'architetto', 'arquitecto'],
    metal: ['metal fabrication', 'steel', 'welder', 'metallerie', 'acier', 'metallbau', 'stahlbau', 'carpenteria metallica', 'metalurgia', 'celik', 'torna'],
    makina: ['machinery', 'machine shop', 'automation', 'mecanique', 'maschinenbau', 'meccanica', 'maquinaria', 'machinefabriek', 'endustriyel'],
    plastik: ['plastics', 'packaging', 'plasturgie', 'plastique', 'kunststoff', 'materie plastiche', 'plasticos', 'kunststof', 'ambalaj'],
    tekstil: ['textile', 'fabric', 'garment', 'tissu', 'confection', 'stoffe', 'tessuti', 'tejidos', 'textiel', 'konfeksiyon', 'kumas'],
    giyim: ['clothing', 'apparel', 'boutique', 'vetement', 'mode', 'bekleidung', 'abbigliamento', 'ropa', 'kleding', 'butik'],
    lojistik: ['logistics', 'transport', 'freight', 'warehouse', 'logistique', 'spedition', 'logistik', 'trasporti', 'transporte', 'logistiek', 'nakliyat', 'kargo'],
    otomotiv: ['automotive', 'auto repair', 'auto parts', 'car dealer', 'automobile', 'garage', 'autohaus', 'autowerkstatt', 'autofficina', 'taller', 'oto'],
    gida: ['food', 'bakery', 'wholesaler', 'supermarket', 'agroalimentaire', 'boulangerie', 'lebensmittel', 'alimentari', 'alimentacion', 'voeding'],
    restoran: ['restaurant', 'bistro', 'brasserie', 'ristorante', 'restaurante', 'cafe', 'lokanta'],
    otel: ['hotel', 'resort', 'hostel', 'lodging', 'auberge', 'albergo', 'konaklama'],
    elektrik: ['electrician', 'electronics', 'solar', 'electricite', 'elektrotechnik', 'elettricista', 'electricidad', 'enerji', 'aydinlatma'],
    medikal: ['medical', 'clinic', 'hospital', 'dentist', 'materiel medical', 'clinique', 'medizintechnik', 'klinik', 'ortopedia', 'saglik'],
    kozmetik: ['cosmetics', 'perfume', 'beauty', 'cosmetique', 'parfumerie', 'kosmetik', 'profumeria', 'perfumeria'],
    kuyumcu: ['jewelry', 'jeweler', 'watch', 'bijouterie', 'joaillerie', 'juwelier', 'gioielleria', 'joyeria'],
    kimya: ['chemical', 'paint', 'chimie', 'chemie', 'chimica', 'quimica', 'boya'],
    mermer: ['marble', 'granite', 'stone', 'marbrerie', 'marbre', 'naturstein', 'marmi', 'marmoles', 'dogaltas'],
    cam: ['glass', 'glazier', 'window', 'vitrerie', 'glaserei', 'vetreria', 'cristaleria'],
    boya: ['paint', 'hardware', 'peinture', 'quincaillerie', 'farben', 'ferramenta', 'pinturas', 'ferreteria'],
    isitma: ['hvac', 'heating', 'plumbing', 'air conditioning', 'chauffage', 'climatisation', 'heizung', 'klimatechnik', 'termoidraulica', 'klima'],
    yazilim: ['software', 'information technology', 'it service', 'logiciel', 'informatique', 'softwarehaus', 'informatica', 'bilisim'],
    banka: ['bank', 'finance', 'banque', 'sparkasse', 'banca', 'banco', 'finans'],
    tutun: ['tobacco', 'tabac', 'tabak', 'tabaccheria', 'estanco', 'tekel'],
    avukat: ['lawyer', 'law firm', 'notary', 'avocat', 'rechtsanwalt', 'kanzlei', 'avvocato', 'abogado', 'hukuk'],
    emlak: ['real estate', 'property', 'immobilier', 'immobilien', 'immobiliare', 'inmobiliaria', 'makelaar', 'gayrimenkul'],
    sigorta: ['insurance', 'assurance', 'versicherung', 'assicurazioni', 'seguros', 'verzekering'],
    kapi: ['door', 'doors', 'porte', 'portail', 'tueren', 'tore', 'puertas', 'deuren', 'celik kapi', 'kepenk', 'panjur'],
    pencere: ['window', 'windows', 'fenetre', 'volet', 'fenster', 'rollladen', 'finestre', 'infissi', 'ventanas', 'ramen', 'pvc'],
    seramik: ['ceramic', 'tile', 'tiles', 'carrelage', 'ceramique', 'fliesen', 'keramik', 'ceramiche', 'piastrelle', 'azulejos', 'fayans'],
    hali: ['carpet', 'rug', 'flooring', 'tapis', 'moquette', 'teppich', 'tappeti', 'alfombras', 'tapijt', 'kilim', 'parke'],
    forklift: ['forklift', 'material handling', 'chariot elevateur', 'manutention', 'gabelstapler', 'carrelli elevatori', 'heftruck', 'istif', 'transpalet'],
    gunes: ['solar', 'solar energy', 'solaire', 'photovoltaique', 'photovoltaik', 'solaranlagen', 'fotovoltaico', 'zonnepanelen', 'gunes paneli'],
    otomasyon: ['automation', 'robotics', 'automatisme', 'robotique', 'automatisierung', 'automazione', 'cnc', 'plc'],
    dokum: ['foundry', 'fonderie', 'giesserei', 'fonderia', 'fundicion', 'gieterij'],
    kalip: ['mold', 'tool and die', 'moule', 'outillage', 'werkzeugbau', 'formenbau', 'stampi', 'moldes'],
    hidrolik: ['hydraulic', 'pneumatics', 'hydraulique', 'hydraulik', 'oleodinamica', 'hidraulica', 'pnomatik'],
    rulman: ['bearing', 'roulement', 'kugellager', 'cuscinetti', 'rodamientos', 'lagers'],
    yalitim: ['insulation', 'waterproofing', 'isolation', 'etancheite', 'daemmung', 'isolamento', 'aislamiento', 'izolasyon', 'epoksi'],
    ambalaj: ['packaging', 'emballage', 'carton', 'verpackung', 'imballaggi', 'embalaje', 'verpakking', 'etiket', 'koli'],
    matbaa: ['print shop', 'imprimerie', 'druckerei', 'tipografia', 'imprenta', 'drukkerij', 'reklam', 'tabela'],
    ilac: ['ilac sanayi', 'pharma', 'pharmaceutical', 'pharmaceuticals', 'farma', 'biofarma', 'biopharma', 'biyoteknoloji', 'biotech', 'ecza deposu', 'arzneimittel', 'pharmaindustrie'],
    ecza: ['ecza deposu', 'pharmaceutical wholesaler', 'ilac dagitim', 'alliance healthcare', 'selcuk ecza'],
    biyoteknoloji: ['biotechnology', 'biotech', 'biofarma', 'biopharma', 'biyomedikal', 'genetik', 'klinik arastirma'],
    tibbi: ['tibbi cihaz', 'medical device', 'medizintechnik', 'biyomedikal', 'cerrahi alet', 'implant', 'ortopedi', 'medikal'],
    hastane: ['ozel hastane', 'hospital', 'saglik grubu', 'tip merkezi', 'healthcare group', 'krankenhaus', 'klinikum'],
    saglik: ['healthcare', 'saglik grubu', 'ozel hastane', 'hospital', 'tip merkezi', 'medical center', 'medikal', 'klinik'],
    laboratuvar: ['laboratory', 'diagnostik', 'klinik laboratuvar', 'analiz laboratuvari', 'biyolab'],
    holding: ['holding', 'group of companies', 'yatirim holding', 'endustri holding', 'sirketler grubu', 'conglomerate', 'konzern'],
    osb: ['organize sanayi', 'organize sanayi bolgesi', 'industrial zone', 'industrial park', 'serbest bolge', 'teknopark', 'teknokent'],
    savunma: ['savunma sanayi', 'defense industry', 'defense systems', 'savunma teknolojileri', 'aerospace defense', 'aselsan', 'roketsan', 'havelsan', 'tusas'],
    havacilik: ['aerospace', 'aviation', 'aircraft', 'havayolu', 'airline', 'ucak sanayi', 'luftfahrt'],
    tersane: ['shipyard', 'shipbuilding', 'gemi insa', 'denizcilik', 'maritime', 'marine engineering', 'liman isletmeleri', 'werft'],
    petrokimya: ['petrochemical', 'rafineri', 'refinery', 'oil and gas', 'dogalgaz', 'polimer sanayi', 'lng', 'lpg', 'akaryakit'],
    demir: ['demir celik', 'iron and steel', 'celik fabrikasi', 'haddehane', 'steel mill', 'steelworks', 'paslanmaz celik', 'boru profil', 'metalurji', 'stahlwerk'],
    cimento: ['cimento', 'cement', 'hazir beton', 'ready mix concrete', 'beton santrali', 'prefabrik yapi', 'zement'],
    madencilik: ['maden', 'mining', 'quarry', 'cevher', 'komur', 'bakir', 'krom', 'bor madeni', 'bergbau'],
    enerji: ['energy', 'power plant', 'elektrik uretim', 'yenilenebilir enerji', 'renewable energy', 'termik', 'hidroelektrik', 'ruzgar enerjisi', 'jeotermal'],
    verimerkezi: ['veri merkezi', 'data center', 'datacenter', 'cloud infrastructure', 'bulut bilisim', 'colocation'],
    telekom: ['telekomunikasyon', 'telecommunications', 'telecom', 'fiber altyapi', 'operator', 'gsm'],
    finans: ['banka', 'finans', 'leasing', 'faktoring', 'factoring', 'yatirim menkul', 'portfoy yonetimi', 'fintech'],
    gyo: ['gayrimenkul yatirim ortakligi', 'reit', 'avm', 'alisveris merkezi', 'shopping mall', 'ticari gayrimenkul'],
    fmcg: ['zincir market', 'supermarket', 'retail chain', 'hizli tuketim', 'consumer goods', 'toptan dagitim'],
    disticaret: ['dis ticaret', 'foreign trade', 'import export', 'ihracat', 'ithalat', 'trading company'],
    antrepo: ['antrepo', 'gumruklu depo', 'bonded warehouse', 'soguk hava deposu', 'cold storage', 'fulfillment', 'konteyner terminal'],
    catering: ['endustriyel yemek', 'toplu yemek', 'catering', 'food service', 'kurumsal yemek'],
    beyazesya: ['beyaz esya', 'home appliances', 'household appliances', 'ev aletleri', 'ankastre', ' sogutma sanayi'],
    trafo: ['trafo', 'transformer', 'jenerator', 'generator', 'orta gerilim', 'yuksek gerilim', 'switchgear', 'elektrik panosu'],
    kablo: ['kablo', 'cable', 'wire and cable', 'fiber optik kablo', 'enerji kablosu'],
    kagit: ['kagit sanayi', 'paper mill', 'seluloz', 'oluklu mukavva', 'corrugated', 'karton ambalaj'],
    kompozit: ['kompozit', 'composite', 'karbon fiber', 'fiberglass', 'cam elyaf', 'teknik tekstil'],
    gubre: ['gubre', 'fertilizer', 'agrochemical', 'tarim kimyasallari', 'tohumculuk']
  };

  const CLIENT_STOPWORDS = new Set([
    've', 'ile', 'icin', 'de', 'da', 'den', 'dan',
    'of', 'and', 'for', 'the', 'in', 'to', 'by', 'on', 'at', 'with',
    'du', 'des', 'la', 'le', 'les', 'et', 'en', 'au', 'aux', 'd', 'l', 'sur', 'pour',
    'und', 'der', 'die', 'das', 'dem', 'fur', 'fuer', 'von', 'mit', 'im',
    'di', 'del', 'della', 'delle', 'dei', 'degli', 'ed', 'per', 'con',
    'el', 'los', 'las', 'por', 'para', 'y', 'van', 'het', 'een', 'voor', 'met'
  ]);

  const CLIENT_GENERIC_MODIFIERS = new Set([
    'imalat', 'imalati', 'imalatci', 'imalatcisi', 'imalatcilari', 'uretim', 'uretici', 'ureticisi', 'ureticileri',
    'fabrika', 'fabrikasi', 'fabrikalari', 'sanayi', 'ticaret', 'toptan', 'perakende', 'satis', 'bayi', 'bayii',
    'magaza', 'magazasi', 'magazalari', 'dukkan', 'atolye', 'atolyesi', 'merkezi', 'hizmet', 'hizmetleri',
    'sistem', 'sistemleri', 'urun', 'urunleri', 'malzeme', 'malzemeleri', 'ekipman', 'ekipmanlari',
    'sirket', 'sirketi', 'sirketler', 'sirketleri', 'firma', 'firmasi', 'firmalar', 'firmalari',
    'sektor', 'sektoru', 'sektorleri', 'kurum', 'kurumlari', 'kurulus', 'kuruluslari',
    'merkezleri', 'deposu', 'depolari', 'grubu', 'gruplari', 'grup', 'kurumsal', 'sector', 'industry',
    'manufacturer', 'manufacturers', 'manufacturing', 'maker', 'makers', 'factory', 'factories',
    'wholesaler', 'wholesalers', 'wholesale', 'supplier', 'suppliers', 'supply', 'supplies',
    'store', 'stores', 'shop', 'shops', 'company', 'companies', 'service', 'services', 'equipment',
    'fabricant', 'fabricants', 'fabrication', 'usine', 'usines', 'grossiste', 'grossistes',
    'fournisseur', 'fournisseurs', 'magasin', 'magasins', 'entreprise', 'entreprises', 'societe',
    'hersteller', 'fabrik', 'grosshandel', 'haendler', 'handler', 'geschaeft', 'unternehmen',
    'produttore', 'produttori', 'fabbrica', 'ingrosso', 'fornitore', 'negozio', 'impresa', 'azienda',
    'fabricante', 'fabricantes', 'mayorista', 'proveedor', 'tienda', 'empresa'
  ]);

  function stemTr(word) {
    let s = String(word || '').trim();
    s = s.replace(/(?:cilar|ciler|cular|culer|lar[i]?|ler[i]?)$/, '').trim();
    if (s.length >= 6 && !CLIENT_SECTOR_ALIASES[s]) {
      s = s.replace(/(?:ci|cu|lik|luk|si|su)$/, '').trim();
    }
    return s || String(word || '').trim();
  }

  function stemIntlClient(word) {
    let s = String(word || '').trim();
    if (s.length < 5) return s;
    for (const deSuf of ['hersteller', 'grosshandel', 'industrie', 'fabrik', 'handel', 'werke', 'werk']) {
      if (s.endsWith(deSuf) && s.length - deSuf.length >= 4) {
        s = s.slice(0, -deSuf.length);
        break;
      }
    }
    if (s.length < 5) return s;
    if (s.endsWith('ies') && s.length >= 6) return s.slice(0, -3) + 'y';
    if (s.endsWith('aux') && s.length >= 6) return s.slice(0, -3) + 'al';
    if ((s.endsWith('eurs') || s.endsWith('euses')) && s.length >= 7) return s.slice(0, -1);
    if (s.endsWith('es') && s.length >= 6 && ['meuble', 'cuisine', 'porte', 'fenetre', 'usine', 'entreprise'].includes(s.slice(0, -1))) {
      return s.slice(0, -1);
    }
    if (s.endsWith('s') && !s.endsWith('ss') && !s.endsWith('is') && !s.endsWith('us')) {
      return s.slice(0, -1);
    }
    return s;
  }

  const REVERSE_CLIENT_ALIASES = (() => {
    const map = new Map();
    const add = (term, canon) => {
      if (!term || term.length < 3) return;
      if (!map.has(term)) map.set(term, []);
      const arr = map.get(term);
      if (!arr.includes(canon)) arr.push(canon);
    };
    for (const [canon, list] of Object.entries(CLIENT_SECTOR_ALIASES)) {
      add(canon, canon);
      for (const item of list) {
        const fi = fold(item);
        add(fi, canon);
        add(stemIntlClient(stemTr(fi)), canon);
        const words = fi.split(' ').filter(w => w.length >= 4 && !CLIENT_STOPWORDS.has(w) && !CLIENT_GENERIC_MODIFIERS.has(w));
        if (words.length === 1) {
          add(words[0], canon);
          add(stemIntlClient(stemTr(words[0])), canon);
        }
      }
    }
    return map;
  })();

  function resolveClientCanonicalSectors(phraseFolded) {
    if (!phraseFolded) return [];
    const found = [];
    const addHits = cand => {
      if (!cand) return;
      if (CLIENT_SECTOR_ALIASES[cand] && !found.includes(cand)) found.push(cand);
      for (const c of (REVERSE_CLIENT_ALIASES.get(cand) || [])) {
        if (!found.includes(c)) found.push(c);
      }
    };
    addHits(phraseFolded);
    addHits(stemTr(phraseFolded));
    addHits(stemIntlClient(phraseFolded));
    if (found.length) return found;

    const toks = phraseFolded.split(' ').filter(t => t.length >= 3 && !CLIENT_STOPWORDS.has(t));
    for (const tok of toks) {
      addHits(tok);
      addHits(stemTr(tok));
      addHits(stemIntlClient(tok));
      addHits(stemIntlClient(stemTr(tok)));
    }
    return found;
  }

  function expandSectorTerms(sectorRaw) {
    const parts = String(sectorRaw || '').split(/[|,;]+/).map(fold).filter(Boolean);
    const out = [];
    for (const p of parts) {
      out.push(p);
      const stem = stemIntlClient(stemTr(p));
      if (stem && stem !== p && stem.length >= 3) out.push(stem);

      const canons = resolveClientCanonicalSectors(p);
      for (const ck of canons) {
        out.push(ck);
        const taxList = manifest.taxonomy && manifest.taxonomy[ck];
        if (Array.isArray(taxList)) {
          for (const a of taxList) out.push(fold(a));
        }
        if (CLIENT_SECTOR_ALIASES[ck]) {
          for (const a of CLIENT_SECTOR_ALIASES[ck]) out.push(fold(a));
        }
      }

      const directTax = manifest.taxonomy && manifest.taxonomy[p];
      if (Array.isArray(directTax)) {
        for (const a of directTax) out.push(fold(a));
      }

      const mToks = p.split(' ').filter(t => t.length >= 3 && !CLIENT_STOPWORDS.has(t));
      const nonGen = mToks.filter(t => !CLIENT_GENERIC_MODIFIERS.has(t) && !CLIENT_GENERIC_MODIFIERS.has(stemIntlClient(stemTr(t))));
      const hasDirectMultiword = canons.some(ck => (CLIENT_SECTOR_ALIASES[ck] || []).some(a => fold(a) === p) && p.includes(' '));
      if (!hasDirectMultiword && nonGen.length && nonGen.length < mToks.length) {
        const strippedPhrase = nonGen.join(' ');
        out.push(strippedPhrase);
        for (const ck2 of resolveClientCanonicalSectors(strippedPhrase)) {
          out.push(ck2);
          if (CLIENT_SECTOR_ALIASES[ck2]) {
            for (const a2 of CLIENT_SECTOR_ALIASES[ck2]) out.push(fold(a2));
          }
        }
      }
      const allCanons = [...canons, ...(nonGen.length && nonGen.length < mToks.length ? resolveClientCanonicalSectors(nonGen.join(' ')) : [])];
      const hasMultiwordCanon = hasDirectMultiword || allCanons.some(ck => (CLIENT_SECTOR_ALIASES[ck] || []).some(a => fold(a) === p || fold(a) === nonGen.join(' ')) && p.includes(' '));
      const tokPool = hasMultiwordCanon ? [] : (nonGen.length ? nonGen : (!canons.length ? mToks : []));
      for (const tok of tokPool) {
        out.push(tok);
        const ts = stemIntlClient(stemTr(tok));
        if (ts && ts !== tok && ts.length >= 3) out.push(ts);
      }
    }
    return Array.from(new Set(out.filter(Boolean)));
  }

  function matchesTerms(searchText, termList) {
    if (!termList.length) return true;
    for (const t of termList) {
      if (t.includes(' ')) {
        if (searchText.includes(` ${t} `)) return true;
      } else if (t.length >= 7) {
        if (searchText.includes(` ${t}`)) return true;
      } else {
        if (searchText.includes(` ${t} `)) return true;
      }
    }
    return false;
  }

  const RE_EFATURA_NAME = /\b(a\.?\s*ş\.?|a\.?\s*s\.?|anonim|ltd\.?\s*şti\.?|ltd\.?|limited|şirketi|san\.?\s*ve\s*tic\.?|sanayi\s*ve\s*ticaret|holding|grup)\b/i;
  const RE_EFATURA_MAIL = /(@|\.)(kep\.tr|efatura@|e-fatura@|muhasebe@|finans@)/i;
  const FREE_MAIL_DOMAINS = new Set([
    'gmail.com', 'hotmail.com', 'yahoo.com', 'outlook.com', 'yandex.com', 'yandex.com.tr',
    'mynet.com', 'mail.ru', 'icloud.com', 'live.com', 'msn.com', 'aol.com'
  ]);
  const JUNK_EMAIL_LOCALS = new Set([
    'noreply', 'no-reply', 'no_reply', 'donotreply', 'do-not-reply', 'do_not_reply',
    'mailer-daemon', 'postmaster', 'hostmaster', 'bounce', 'bounces', 'unsubscribe',
    'notifications', 'notification', 'alerts', 'alert', 'automated', 'auto-reply', 'autoreply',
    'daemon', 'devnull', 'null', 'root', 'nobody', 'abuse', 'spam', 'webmaster',
    'test', 'testing', 'demo', 'sample', 'example', 'ornek', 'deneme', 'placeholder',
    'user', 'username', 'yourname', 'your.email', 'youremail', 'email', 'mail',
    'isim', 'soyisim', 'adiniz', 'eposta', 'e-posta', 'kullanici', 'name', 'firstname', 'lastname',
    'john.doe', 'jane.doe', 'foo', 'bar', 'asdf', 'qwerty'
  ]);
  const JUNK_EMAIL_DOMAINS = new Set([
    'kep.tr', 'example.com', 'example.org', 'example.net', 'example.com.tr', 'test.com',
    'domain.com', 'domain.com.tr', 'email.com', 'alanadi.com', 'alanadi.com.tr',
    'siteadi.com', 'yoursite.com', 'yourdomain.com', 'websiteniz.com',
    'yilmaz.com', 'soyad.com', 'isim.com', 'ornek.com', 'ornek.com.tr', 'ornekfirma.com', 'placeholder.com',
    'wixpress.com', 'wix.com', 'sentry.io', 'sentry.wixpress.com', 'sentry-next.wixpress.com', 'squarespace.com',
    'wordpress.org', 'w3.org', 'schema.org', 'creativecommons.org', 'cloudflare.com', 'gravatar.com',
    'destek.yandex.com.tr', 'support.yandex.ru', 'yandex-team.ru', 'support.google.com',
    'search-engine-record.com', 'searxng.org', 'bing.com', 'duckduckgo.com',
    'trendyol.com', 'hepsiburada.com', 'n11.com', 'sahibinden.com', 'pazarama.com',
    'pttavm.com', 'ciceksepeti.com', 'idefix.com', 'koctas.com.tr', 'teknosa.com',
    'amazon.com', 'amazon.de', 'amazon.co.uk', 'amazon.com.tr', 'amazon.fr', 'amazon.it', 'amazon.es',
    'alibaba.com', 'alibaba-inc.com', 'aliexpress.com', 'made-in-china.com', 'indiamart.com',
    'ebay.com', 'ebay.de', 'ebay.co.uk', 'etsy.com', 'mercadolibre.com', 'mercadolibre.com.mx',
    'mercadolivre.com.br', 'allegro.pl', 'otto.de', 'walmart.com', 'rakuten.co.jp', 'rakuten.com',
    'europages.com', 'kompass.com', 'globalsources.com',
    'noreply.github.com', 'users.noreply.github.com', 'mailinator.com', 'tempmail.com', 'guerrillamail.com', 'yopmail.com'
  ]);
  const JUNK_EMAIL_SUBDOMAIN_ROOTS = [
    'kep.tr', 'sentry.io', 'wixpress.com', 'mailinator.com', 'tempmail.com',
    'guerrillamail.com', '10minutemail.com', 'yopmail.com',
    'destek.yandex.com.tr', 'support.yandex.ru', 'yandex-team.ru', 'support.google.com'
  ];
  const JUNK_EMAIL_TLDS = new Set([
    'png', 'jpg', 'jpeg', 'svg', 'css', 'js', 'mjs', 'webp', 'gif', 'ico',
    'woff', 'woff2', 'ttf', 'eot', 'map', 'pdf', 'zip', 'mp4', 'mp3',
    'php', 'html', 'htm', 'asp', 'aspx', 'py', 'ts', 'tsx', 'jsx', 'vue',
    'json', 'xml', 'txt', 'csv', 'log', 'sql', 'bak', 'min', 'exe', 'env',
    'example', 'invalid', 'test', 'local', 'sentry', 'localhost'
  ]);
  function isUsableCommercialEmail(raw) {
    if (typeof raw !== 'string') return false;
    let s = raw.trim().replace(/^[.,;:/'"<>()\[\]{}]+|[.,;:/'"<>()\[\]{}]+$/g, '');
    s = s.replace(/^mailto:/i, '').split('?')[0].trim().toLowerCase();
    const at = s.indexOf('@');
    if (!s || at < 2 || at !== s.lastIndexOf('@') || s.length > 120 || s.includes('..')) return false;
    const local = s.slice(0, at);
    const dom = s.slice(at + 1);
    if (!local || !dom || !dom.includes('.') || /^\d+$/.test(local)) return false;
    if (local.startsWith('.') || local.endsWith('.') || dom.startsWith('-') || dom.endsWith('-')) return false;
    if (!/^[a-z0-9._%+\-]+$/.test(local) || !/^[a-z0-9.\-]+$/.test(dom)) return false;
    if (JUNK_EMAIL_LOCALS.has(local) || /^(?:noreply|no-reply|donotreply|do-not-reply|mailer-daemon|bounce\+|unsubscribe\+|u00[0-9a-f]{2}|x[0-9a-f]{2})/.test(local) || /^[0-9a-f]{16,}$/.test(local)) return false;
    if (JUNK_EMAIL_DOMAINS.has(dom) || JUNK_EMAIL_SUBDOMAIN_ROOTS.some(bd => dom.endsWith('.' + bd))) return false;
    const parts = dom.split('.');
    const tld = parts[parts.length - 1] || '';
    if (parts.length < 2 || parts.some(p => !p) || !/^[a-z]{2,}$/.test(tld) || JUNK_EMAIL_TLDS.has(tld)) return false;
    if (['mail', 'email', 'test', 'ornek', 'demo'].includes(local) && local === parts[0]) return false;
    return true;
  }

  const PROCUREMENT_EMAIL_RE = /(?:satinalma|satin[._-]?alma|tedarik|purchasing|procurement|sourcing|supplychain|supply|buyer|vendor|einkauf|beschaffung|achats|acquisti|compras|inkoop|ihale|dogrudan[._-]?temin|teklif|rfq|tender)/i;
  const SECONDARY_BUYER_EMAIL_RE = /(?:idari[._-]?isler|idari|tesis|facility|facilities|teknik[._-]?ofis|teknik|yatirim|insaat|proje|destek|imid)/i;

  function isProcurementEmail(raw) {
    if (typeof raw !== 'string') return false;
    const local = raw.trim().toLowerCase().split('@')[0] || '';
    return PROCUREMENT_EMAIL_RE.test(local);
  }

  function prioritizeProcurementEmails(emails, websiteHint) {
    if (!Array.isArray(emails) || !emails.length) return [];
    let domHint = '';
    if (websiteHint) {
      try {
        domHint = new URL(String(websiteHint)).hostname.toLowerCase().replace(/^www\./, '');
      } catch {
        domHint = String(websiteHint).toLowerCase().replace(/^https?:\/\/(www\.)?/, '').split('/')[0];
      }
    }
    const unique = [];
    const seen = new Set();
    for (const raw of emails) {
      if (!isUsableCommercialEmail(raw)) continue;
      const clean = String(raw).trim().toLowerCase();
      if (!seen.has(clean)) {
        seen.add(clean);
        unique.push(clean);
      }
    }
    const rankOf = em => {
      const [local, dom = ''] = em.split('@');
      const sameDom = (domHint && (dom === domHint || dom.endsWith('.' + domHint))) ? 0 : 1;
      if (PROCUREMENT_EMAIL_RE.test(local)) {
        const isExactBuy = /(?:satinalma|satin[._-]?alma|purchasing|procurement|tedarik|sourcing|einkauf|achats)/i.test(local) ? 0 : 1;
        return isExactBuy * 2 + sameDom;
      }
      if (SECONDARY_BUYER_EMAIL_RE.test(local)) return 10 + sameDom;
      if (/^(?:kurumsal|merkez|genelmudurluk|info|iletisim|contact|bilgi|office|satis|sales)/i.test(local)) return 20 + sameDom;
      return 30 + sameDom;
    };
    return unique.sort((a, b) => {
      const diff = rankOf(a) - rankOf(b);
      return diff !== 0 ? diff : a.localeCompare(b);
    });
  }

  const NACE_RULES = [
    { re: /ecza\s+deposu|ilaç\s+dağıtım|ilac\s+dagitim|alliance\s+healthcare|selçuk\s+ecza/i, code: '46.46.01', title: 'İlaç ve eczacılık ürünlerinin toptan ticareti (Ecza Deposu)' },
    { re: /biyoteknoloji|biotech|biofarma|biopharma|etken\s+madde/i, code: '21.10.01', title: 'Temel eczacılık ürünleri ve biyoteknolojik etken madde imalatı' },
    { re: /\b(ilaç|ilac|pharma|pharmaceutical|farma|arzneimittel)\b/i, code: '21.20.01', title: 'İlaç ve farmasötik müstahzarların imalatı' },
    { re: /hastane|hospital|sağlık\s+grubu|saglik\s+grubu|tıp\s+merkezi|tip\s+merkezi|klinikum|krankenhaus/i, code: '86.10.01', title: 'Özel hastane ve yataklı sağlık kurumu faaliyetleri' },
    { re: /laboratuvar|laboratory|diagnostik/i, code: '86.90.01', title: 'Tıbbi laboratuvar ve tanı merkezi faaliyetleri' },
    { re: /medikal|tıbbi|tibbi|biyomedikal|medizintechnik|ortopedi|implant/i, code: '32.50.01', title: 'Tıbbi ve dişçilik ile ilgili araç, gereç ve cihaz imalatı' },
    { re: /\b(holding|şirketler\s+grubu|sirketler\s+grubu|conglomerate|konzern)\b/i, code: '64.20.01', title: 'Holding şirketlerinin faaliyetleri' },
    { re: /savunma\s+sanayi|defense|aselsan|roketsan|havelsan|tusaş|tusas/i, code: '30.40.01', title: 'Savunma sanayi ve askeri sistemlerin imalatı' },
    { re: /havacılık|havacilik|aerospace|aviation|uçak|ucak|havayolu/i, code: '30.30.01', title: 'Hava ve uzay araçları ile ilgili makinelerin imalatı' },
    { re: /tersane|shipyard|gemi\s+inşa|gemi\s+insa|denizcilik|maritime/i, code: '30.11.01', title: 'Tersanecilik, gemi ve yüzer yapıların inşası' },
    { re: /rafineri|refinery|petrol\s+ofisi|tüpraş|tupras|akaryakıt\s+dağıtım/i, code: '19.20.01', title: 'Rafine edilmiş petrol ürünleri imalatı' },
    { re: /petrokimya|petrochemical|polimer\s+sanayi|lng|lpg/i, code: '20.14.01', title: 'Petrokimya ve temel organik kimyasalların imalatı' },
    { re: /gübre|gubre|fertilizer|agrochemical/i, code: '20.15.01', title: 'Gübre ve azot bileşiklerinin imalatı' },
    { re: /demir\s*çelik|demir\s*celik|haddehane|steel\s*mill|steelworks|metalürji|metalurji|stahlwerk/i, code: '24.10.01', title: 'Ana demir ve çelik ürünleri ile ferro alaşımların imalatı' },
    { re: /madencilik|maden\s+işletme|mining|quarry|cevher/i, code: '07.29.01', title: 'Metal cevheri ve endüstriyel madencilik faaliyetleri' },
    { re: /çimento|cimento|cement|zement/i, code: '23.51.01', title: 'Çimento imalatı' },
    { re: /hazır\s+beton|hazir\s+beton|beton\s+santral|ready\s+mix\s+concrete/i, code: '23.63.01', title: 'Hazır beton imalatı' },
    { re: /otomotiv\s+sanayi|automotive\s+oem|araç\s+üretim|yan\s+sanayi/i, code: '29.10.01', title: 'Motorlu kara taşıtlarının ve ana yan sanayinin imalatı' },
    { re: /iş\s+makina|is\s+makina|ekskavatör|vinc|vinç|crane/i, code: '28.92.01', title: 'Madencilik, taş ocağı ve inşaat makineleri imalatı' },
    { re: /raylı\s+sistem|rayli\s+sistem|lokomotif|tramvay|vagon/i, code: '30.20.01', title: 'Demiryolu lokomotifleri ve vagonlarının imalatı' },
    { re: /enerji\s+üretim|elektrik\s+üretim|power\s+plant|hidroelektrik|rüzgar\s+enerji|jeotermal/i, code: '35.11.01', title: 'Elektrik enerjisi üretimi ve enerji santralleri' },
    { re: /beyaz\s+eşya|beyaz\s+esya|home\s+appliances|ev\s+aletleri|ankastre/i, code: '27.51.01', title: 'Elektrikli ev aletleri ve beyaz eşya imalatı' },
    { re: /trafo|transformer|jeneratör|jenerator|generator|orta\s+gerilim|yüksek\s+gerilim/i, code: '27.11.01', title: 'Elektrik motorları, jeneratörler ve transformatörlerin imalatı' },
    { re: /\bkablo\b|fiber\s+optik\s+kablo|enerji\s+kablosu/i, code: '27.32.01', title: 'Diğer elektronik ve elektrik telleri ile kablolarının imalatı' },
    { re: /oluklu\s+mukavva|corrugated|karton\s+ambalaj/i, code: '17.21.01', title: 'Oluklu kağıt, oluklu mukavva ve karton ambalaj imalatı' },
    { re: /kağıt\s+sanayi|kagit\s+sanayi|paper\s+mill|selüloz|seluloz/i, code: '17.12.01', title: 'Kağıt ve karton imalatı' },
    { re: /kompozit|composite|karbon\s+fiber|fiberglass|cam\s+elyaf/i, code: '22.21.01', title: 'Kompozit, plastik levha ve teknik polimer profil imalatı' },
    { re: /antrepo|soğuk\s+hava\s+deposu|soguk\s+hava|bonded\s+warehouse|cold\s+storage/i, code: '52.10.01', title: 'Gümrüklü antrepo, soğuk hava deposu ve depolama faaliyetleri' },
    { re: /catering|endüstriyel\s+yemek|toplu\s+yemek/i, code: '56.29.01', title: 'Endüstriyel yemek ve kurumsal catering hizmetleri' },
    { re: /veri\s+merkezi|data\s*center|colocation|bulut\s+altyapı/i, code: '63.11.01', title: 'Veri işleme, barındırma (Data Center) ve bulut faaliyetleri' },
    { re: /telekom|telecommunications|telecom|fiber\s+altyapı/i, code: '61.10.01', title: 'Kablolu ve kablosuz telekomünikasyon faaliyetleri' },
    { re: /leasing|finansal\s+kiralama/i, code: '64.91.01', title: 'Finansal kiralama (Leasing) faaliyetleri' },
    { re: /faktoring|factoring/i, code: '64.99.01', title: 'Faktoring ve diğer kurumsal finansal hizmetler' },
    { re: /\bbanka\b|katılım\s+banka|yatırım\s+banka/i, code: '64.19.01', title: 'Bankacılık ve kurumsal parasal aracı kuruluş faaliyetleri' },
    { re: /\bgyo\b|gayrimenkul\s+yatırım\s+ortaklığı|\bavm\b|alışveriş\s+merkezi|shopping\s+mall/i, code: '68.10.01', title: 'Gayrimenkul yatırım ortaklığı (GYO) ve AVM yönetimi' },
    { re: /zincir\s+market|süpermarket|supermarket|fmcg|hızlı\s+tüketim/i, code: '47.11.01', title: 'Zincir market ve hızlı tüketim (FMCG) perakende/dağıtım' },
    { re: /dış\s+ticaret|dis\s+ticaret|foreign\s+trade|import\s+export/i, code: '46.90.02', title: 'Dış ticaret, uluslararası ihracat ve ithalat şirketleri' },
    { re: /yatak|baza|ev tekstil/i, code: '47.59.01', title: 'Yatak, baza ve ev tekstili perakende satışı' },
    { re: /ofis|büro|buro/i, code: '31.01.01', title: 'Büro ve mağaza mobilyaları imalatı' },
    { re: /mutfak|banyo|dolap/i, code: '31.02.01', title: 'Mutfak ve banyo mobilyaları imalatı' },
    { re: /marangoz|ahşap|ahsap|doğrama|dograma/i, code: '16.23.01', title: 'Ahşap yapı ve doğrama malzemeleri imalatı' },
    { re: /döşeme|doseme|koltuk|kanepe/i, code: '31.09.02', title: 'Koltuk, kanepe ve döşemeli mobilya imalatı' },
    { re: /mobilya|furniture/i, code: '31.09.01', title: 'Diğer mobilyaların imalatı (NACE Rev. 2)' },
    { re: /müteahhit|muteahhit|inşaat.*taahhüt|taahhut/i, code: '41.20.02', title: 'İkamet amaçlı binaların inşaatı (Müteahhitlik)' },
    { re: /inşaat|insaat|yapı|yapi|şantiye|santiye/i, code: '41.20.01', title: 'İkamet amaçlı olmayan binaların inşaatı' },
    { re: /mimarlık|mimarlik|mimar|iç mimar|ic mimar/i, code: '71.11.01', title: 'Mimarlık ve iç mimarlık faaliyetleri' },
    { re: /torna|tesviye|makina|makine|mekanik/i, code: '28.99.01', title: 'Özel amaçlı diğer makinelerin imalatı' },
    { re: /çelik|celik|demir|metal|ferforje/i, code: '25.11.01', title: 'Metal yapı ve yapı parçaları imalatı' },
    { re: /plastik|ambalaj|polimer|enjeksiyon/i, code: '22.29.01', title: 'Diğer plastik ürünlerin imalatı' },
    { re: /tekstil|konfeksiyon|kumaş|kumas|giyim/i, code: '13.92.01', title: 'Ev tekstili ve mefruşat ürünleri imalatı' },
    { re: /lojistik|nakliyat|taşıma|tasima|kargo/i, code: '49.41.01', title: 'Karayolu ile şehirler arası yük taşımacılığı (Lojistik)' },
    { re: /otomotiv|oto servis|yedek parça|oto tamir/i, code: '45.20.01', title: 'Motorlu kara taşıtlarının bakım ve onarımı' },
    { re: /gıda|gida|unlu mamul|fırın|firin|toptan gıda/i, code: '10.89.01', title: 'Diğer gıda maddelerinin imalatı ve toptan ticareti' },
    { re: /elektrik|enerji|pano|tesisat/i, code: '43.21.01', title: 'Bina ve diğer inşaat elektrik tesisatı' },
    { re: /yazılım|yazilim|software|bilişim|bilisim|siber\s+güvenlik/i, code: '62.01.01', title: 'Bilgisayar programlama, yazılım ve siber güvenlik faaliyetleri' },
    { re: /otel|hotel|resort|konaklama/i, code: '55.10.01', title: 'Otel ve benzeri konaklama yerleri' },
    { re: /sigorta|insurance/i, code: '65.12.01', title: 'Sigorta ve reasürans faaliyetleri' },
    { re: /hırdavat|hirdavat|yapı market|yapi market/i, code: '47.52.01', title: 'Hırdavat, boya ve cam perakende ticareti' }
  ];

  function resolveNaceClient(category, name) {
    const text = `${category || ''} ${name || ''}`;
    for (const rule of NACE_RULES) {
      if (rule.re.test(text)) return { code: rule.code, title: rule.title };
    }
    return { code: '46.90.01', title: 'Belirli bir mala tahsis edilmemiş toptan ticaret' };
  }

  const NACE_SECTOR_HINTS = {
    '21.20': 'İlaç',
    '21.10': 'Biyoteknoloji',
    '21': 'İlaç',
    '46.46': 'Ecza Deposu',
    '86.10': 'Özel Hastane',
    '86.90': 'Laboratuvar',
    '86': 'Sağlık',
    '32.50': 'Tıbbi Cihaz',
    '64.20': 'Holding',
    '64.19': 'Banka',
    '64.91': 'Leasing',
    '64.99': 'Faktoring',
    '64': 'Finans',
    '30.40': 'Savunma Sanayi',
    '30.30': 'Havacılık',
    '30.20': 'Raylı Sistemler',
    '30.11': 'Tersane',
    '19.20': 'Rafineri',
    '19': 'Petrokimya',
    '20.14': 'Petrokimya',
    '20.15': 'Gübre',
    '20': 'Kimya',
    '24.10': 'Demir Çelik',
    '24': 'Demir Çelik',
    '07.29': 'Madencilik',
    '07': 'Madencilik',
    '08': 'Mermer',
    '23.51': 'Çimento',
    '23.63': 'Hazır Beton',
    '23': 'Çimento',
    '29.10': 'Otomotiv Sanayi',
    '29': 'Otomotiv Sanayi',
    '28.92': 'İş Makinaları',
    '28.99': 'Makina',
    '28': 'Makina',
    '35.11': 'Enerji',
    '35': 'Enerji',
    '27.51': 'Beyaz Eşya',
    '27.11': 'Trafo',
    '27.32': 'Kablo',
    '27': 'Elektrik',
    '17.21': 'Oluklu Mukavva',
    '17.12': 'Kağıt',
    '17': 'Kağıt',
    '22.21': 'Kompozit',
    '22.29': 'Plastik',
    '22': 'Plastik',
    '52.10': 'Antrepo',
    '52': 'Lojistik',
    '55.10': 'Otel',
    '55': 'Otel',
    '56.29': 'Catering',
    '61.10': 'Telekom',
    '61': 'Telekom',
    '62.01': 'Yazılım',
    '62': 'Yazılım',
    '63.11': 'Veri Merkezi',
    '63': 'Veri Merkezi',
    '65.12': 'Sigorta',
    '65': 'Sigorta',
    '68.10': 'GYO',
    '68': 'Emlak',
    '47.11': 'Zincir Market',
    '46.90.02': 'Dış Ticaret',
    '47.59': 'Yatak',
    '31.01': 'Ofis Mobilyası',
    '31.02': 'Mutfak',
    '16.23': 'Ahşap',
    '31.09': 'Mobilya',
    '31': 'Mobilya',
    '41.20.02': 'Müteahhit',
    '41.20': 'İnşaat',
    '41': 'İnşaat',
    '71.11': 'Mimarlık',
    '25.11': 'Çelik',
    '25': 'Metal',
    '13.92': 'Tekstil',
    '13': 'Tekstil',
    '49.41': 'Lojistik',
    '49': 'Lojistik',
    '45.20': 'Otomotiv',
    '45': 'Otomotiv',
    '10.89': 'Gıda',
    '10': 'Gıda',
    '43.21': 'Elektrik',
    '43': 'Elektrik',
    '47.52': 'Hırdavat'
  };

  function normalizeNaceQuery(raw) {
    const val = String(raw || '').trim();
    if (!val) return '';
    const m = val.match(/^(\d{2}(?:\.\d{2})?(?:\.\d{2})?)/);
    return m ? m[1] : val;
  }

  function naceToSectorHint(naceQuery) {
    const q = normalizeNaceQuery(naceQuery);
    if (!q) return '';
    for (const prefix of Object.keys(NACE_SECTOR_HINTS).sort((a, b) => b.length - a.length)) {
      if (q.startsWith(prefix) || prefix.startsWith(q)) {
        return NACE_SECTOR_HINTS[prefix];
      }
    }
    return '';
  }

  function matchesNaceFilter(naceObj, naceQuery) {
    if (!naceQuery) return true;
    const q = normalizeNaceQuery(naceQuery);
    const code = String((naceObj && naceObj.code) || '').trim();
    const title = fold((naceObj && naceObj.title) || '');
    if (/^\d/.test(q)) {
      return code.startsWith(q);
    }
    const qFold = fold(q);
    return fold(code).includes(qFold) || title.includes(qFold);
  }

  function detectWhatsapp(phones) {
    if (!phones || !phones.length) return null;
    for (const ph of phones) {
      const clean = String(ph).replace(/\D+/g, '');
      let mobile = '';
      // Türkiye mobile (+90 5xx)
      if (clean.length === 10 && clean.startsWith('5')) mobile = '90' + clean;
      else if (clean.length === 11 && clean.startsWith('05')) mobile = '9' + clean;
      else if (clean.length === 12 && clean.startsWith('905')) mobile = clean;
      // International mobile prefixes (DE, GB, NL, FR, IT, ES, BE, AT, CH, PL, RO, BG, GR, AE, SA, QA, KW, IQ, AZ, RU, KZ, UZ, GE, EG, MA, DZ)
      else if (clean.length >= 10 && clean.length <= 15 && /^(491[567]|447\d|316\d|33[67]\d|393\d|34[67]\d|324\d|436\d|417\d|48[5678]\d|407\d|359[89]|3069|9715|9665|974[3567]|965[569]|9647|994[57]|79\d\d|77\d\d|9989|9955|201[0125]|212[67]|213[567])/.test(clean)) {
        mobile = clean;
      }
      if (mobile) {
        return {
          num: '+' + mobile,
          url: `https://wa.me/${mobile}`
        };
      }
    }
    return null;
  }

  function detectEfatura(name, emails) {
    if (RE_EFATURA_NAME.test(name || '')) return true;
    if (emails && emails.some(e => RE_EFATURA_MAIL.test(e))) return true;
    return false;
  }

  function detectEnterpriseMail(emails) {
    if (!emails || !emails.length) return false;
    for (const e of emails) {
      const dom = (e.split('@')[1] || '').toLowerCase().trim();
      if (dom && !FREE_MAIL_DOMAINS.has(dom) && dom.includes('.')) {
        return true;
      }
    }
    return false;
  }

  function matchesContact(hasEmail, hasPhone, mode, row) {
    switch (mode) {
      case 'has_whatsapp': return Boolean(row && (row.hasWhatsapp || row.whatsapp));
      case 'has_efatura': return Boolean(row && (row.isEfatura || row.efatura));
      case 'has_enterprise_mail': return Boolean(row && (row.isEnterpriseMail || row.tech));
      case 'has_email': return hasEmail;
      case 'has_phone': return hasPhone;
      case 'has_website': return Boolean(row && row.website);
      case 'both': return hasEmail && hasPhone;
      case 'email_only': return hasEmail && !hasPhone;
      case 'phone_only': return hasPhone && !hasEmail;
      default: return true;
    }
  }

  function resolveSelectedCity(countryVal, selectEl, customEl) {
    if (!selectEl) return '__all__';
    const raw = selectEl.value;
    if (raw === '__all__' || raw === '__all_country__') return '__all__';
    if (raw === '__custom__') {
      const typed = customEl ? customEl.value.trim() : '';
      return typed || '__empty_custom__';
    }
    return raw || '__all__';
  }

  function currentFilters() {
    const country = $('countrySelect').value || 'Türkiye';
    const cityRaw = resolveSelectedCity(country, $('citySelect'), $('cityCustomInput'));
    const isEmptyCustom = cityRaw === '__empty_custom__';
    const isAll = cityRaw === '__all__' || cityRaw === '__all_country__';
    const city = isEmptyCustom ? '__empty_custom__' : (isAll ? '__all__' : cityRaw);
    const cityDisplay = isEmptyCustom
      ? 'Özel Şehir Girilmedi'
      : (isAll ? (country === 'Türkiye' ? 'Tüm Şehirler (81 İl)' : `Tüm Şehirler (${country})`) : city);
    const district = $('districtSelect').value.trim();
    const sector = $('sectorInput').value.trim();
    const naceCode = ($('naceInput') ? $('naceInput').value.trim() : '');
    const contactMode = $('contactModeSelect').value;
    const feedbackFilter = ($('feedbackFilterSelect') ? $('feedbackFilterSelect').value : 'all') || 'all';
    const quick = fold($('quickSearchInput').value);
    const region = `${isEmptyCustom ? '__all__' : city}, ${country}`;
    return { country, city, cityDisplay, district, sector, naceCode, contactMode, feedbackFilter, quick, region, isEmptyCustom };
  }

  // Apple Motion Architecture (Scroll-Driven Staggered 80ms Reveal across Launchpad & Workspaces)
  function initMotion() {
    document.querySelectorAll('.flow-tile').forEach(tile => tile.classList.add('reveal'));
    const nodes = Array.from(document.querySelectorAll('.reveal'));
    if (!('IntersectionObserver' in window)) {
      nodes.forEach(n => n.classList.add('is-visible'));
      return;
    }
    let batch = [];
    let raf = null;
    const io = new IntersectionObserver(entries => {
      for (const e of entries) {
        if (e.isIntersecting) {
          batch.push(e.target);
          io.unobserve(e.target);
        }
      }
      if (batch.length && !raf) {
        raf = requestAnimationFrame(() => {
          batch.forEach((node, idx) => {
            node.style.setProperty('--stagger', `${idx * 80}ms`);
            node.classList.add('is-visible');
          });
          batch = [];
          raf = null;
        });
      }
    }, { threshold: 0.06 });
    nodes.forEach(n => io.observe(n));
  }

  function revealWorkspaceCards(sectionEl) {
    if (!sectionEl) return;
    const cards = Array.from(sectionEl.querySelectorAll(':scope > .card, :scope > .flow-help'));
    cards.forEach((card, idx) => {
      card.classList.add('reveal');
      card.style.setProperty('--stagger', `${idx * 80}ms`);
      requestAnimationFrame(() => card.classList.add('is-visible'));
    });
  }

  // Populate UI Selects (Supports 'Tüm Şehirler' on BOTH Türkiye 81 Provinces & all 46 Global Export Countries)
  function populateCitiesForCountry(countryVal, sel, customInput, forceReset = false, includeAll = true) {
    if (!sel) return;
    const isTr = countryVal === 'Türkiye';
    const meta = GLOBAL_COUNTRIES[countryVal] || { cities: ['Berlin'] };
    const cityList = isTr ? TR_PROVINCES : (meta.cities || []);
    let prev = forceReset ? '' : sel.value;
    if (prev === '__all_country__') prev = '__all__';
    const validSpecials = includeAll ? ['__all__', '__custom__'] : ['__custom__'];
    if (!prev || (!cityList.includes(prev) && !validSpecials.includes(prev))) {
      prev = includeAll ? '__all__' : (isTr ? 'İstanbul' : (cityList[0] || 'Berlin'));
    }
    sel.replaceChildren();
    if (includeAll) {
      const allLabel = isTr
        ? '🌍 Tüm Şehirler (81 İl Türkiye Geneli)'
        : `🌍 Tüm Şehirler (${countryVal} Geneli)`;
      const allOpt = el('option', allLabel);
      allOpt.value = '__all__';
      if (prev === '__all__') allOpt.selected = true;
      sel.append(allOpt);
    }
    for (const cName of cityList) {
      const opt = el('option', cName);
      opt.value = cName;
      if (cName === prev) opt.selected = true;
      sel.append(opt);
    }
    if (!isTr && customInput) {
      const customOpt = el('option', '✏️ Başka Şehir Yaz…');
      customOpt.value = '__custom__';
      if (prev === '__custom__') customOpt.selected = true;
      sel.append(customOpt);
    }
    sel.value = prev;
    if (sel.selectedIndex < 0 && sel.options.length > 0) {
      sel.selectedIndex = 0;
    }
    sel.hidden = false;
    if (customInput) {
      if (forceReset) customInput.value = '';
      customInput.hidden = (sel.value !== '__custom__');
    }
  }

  function populateCities() {
    if ($('exportCountrySelect') && $('countrySelect') && $('exportCountrySelect').options.length <= 2) {
      $('exportCountrySelect').innerHTML = $('countrySelect').innerHTML;
      $('exportCountrySelect').value = 'Türkiye';
    }
    populateCitiesForCountry($('countrySelect') ? $('countrySelect').value : 'Türkiye', $('citySelect'), $('cityCustomInput'), false, true);
    populateCitiesForCountry($('exportCountrySelect') ? $('exportCountrySelect').value : 'Türkiye', $('exportCitySelect'), $('exportCityCustomInput'), false, true);
    const h3Sel = $('h3CitySelect');
    if (h3Sel) {
      populateCitiesForCountry('Türkiye', h3Sel, null, false, true);
      h3Sel.value = 'İstanbul';
    }
  }

  function isCleanDistrictName(raw) {
    const s = String(raw || '').trim();
    if (s.length < 2 || s.length > 28) return false;
    if (/[0-9/?\\@#&*+=<>[\]{}|]/.test(s)) return false;
    return true;
  }

  function populateDistricts(city, extraDistricts = []) {
    const sel = $('districtSelect');
    if (!sel) return;
    const prev = sel.value;
    sel.replaceChildren();
    const allOpt = el('option', 'Tüm İlçeler');
    allOpt.value = '';
    sel.append(allOpt);

    const fromManifest = (manifest.districts && manifest.districts[city]) || [];
    const fromDefault = DEFAULT_DISTRICTS[city] || [];
    const merged = Array.from(
      new Set([...fromDefault, ...fromManifest, ...extraDistricts].filter(isCleanDistrictName))
    ).sort((a, b) => a.localeCompare(b, 'tr'));

    for (const d of merged) {
      const opt = el('option', d);
      opt.value = d;
      if (d === prev) opt.selected = true;
      sel.append(opt);
    }
    if (prev && merged.includes(prev)) {
      sel.value = prev;
    } else {
      sel.value = '';
    }
  }

  // Local Desktop Turbo + Same-Origin VPS Tier-0 Bridge Check
  async function probeTurboBridge(manualTrigger = false) {
    const isMobileUa = /(?:iPhone|iPad|iPod|Android)/i.test(navigator.userAgent || '');
    const isLocalHost = window.location.hostname === '127.0.0.1' || window.location.hostname === 'localhost';
    const candidates = [];
    if (isLocalHost) {
      candidates.push({ url: window.location.origin, mode: 'local', timeout: 5000 });
    } else {
      if (window.location.origin && window.location.origin.startsWith('http')) {
        candidates.push({ url: window.location.origin, mode: 'vps', timeout: 6000 });
      }
      if (manualTrigger === 'explicit_local' && !isMobileUa) {
        candidates.push({ url: 'http://127.0.0.1:8765', mode: 'local', timeout: 1200 });
      }
    }

    for (const cand of candidates) {
      try {
        const ctrl = new AbortController();
        const t = setTimeout(() => ctrl.abort(), cand.timeout);
        const res = await fetch(`${cand.url}/api/session`, { signal: ctrl.signal });
        clearTimeout(t);
        if (!res.ok) continue;
        const data = await res.json();
        if (data && data.token) {
          LOCAL_API = cand.url;
          turboConnected = true;
          turboToken = data.token;
          const badge = $('engineBadge');
          if (badge) badge.className = 'engine-badge turbo';
          $('engineText').textContent = cand.mode === 'vps' ? 'VPS Tier-0 Aktif' : 'Hızlı Tarama Aktif';
          if ($('enrichBtn')) $('enrichBtn').textContent = 'Web Sitelerinden E-posta Tara';
          window.dispatchEvent(new CustomEvent('tier0:bridge-ready'));

          // Probe Industrial & V8 Engine matrix in parallel without expensive selftest on initial page load
          if (data.engine === 'v8-apex') {
            Promise.allSettled([
              turboApi('industrial/status', undefined, 5000),
              turboApi('v8/health', undefined, 5000)
            ]).then(([indSettled, v8Settled]) => {
              const indRes = indSettled.status === 'fulfilled' ? indSettled.value : null;
              if (indRes && (indRes.status === 'active' || indRes.status === 'degraded')) {
                const indBadge = $('industrialBadge');
                if (indBadge) indBadge.style.display = 'inline-flex';
                const indText = $('industrialBadgeText');
                const actN = Number(indRes.active_engines || 0);
                const totN = Number(indRes.total_engines || 9);
                if (indText) {
                  indText.innerHTML = actN === totN
                    ? `<span class="badge-long">${actN}/${totN} Pro Motor (DuckDB · H3 · Splink · Go)</span><span class="badge-short">${actN}/${totN} Pro Motor</span>`
                    : `<span class="badge-long">${actN}/${totN} Pro Motor (${totN - actN} Devre Dışı)</span><span class="badge-short">${actN}/${totN} Pro Motor</span>`;
                }
                if (indRes.engines && typeof indRes.engines === 'object') {
                  for (const [key, eng] of Object.entries(indRes.engines)) {
                    const badgeEl = document.querySelector(`[data-engine-badge="${key}"]`);
                    if (badgeEl && eng) {
                      if (eng.verified || eng.installed) {
                        const ver = eng.version ? `v${eng.version}` : 'Aktif';
                        badgeEl.textContent = `● Doğrulandı (${ver})`;
                        badgeEl.className = 'badge mx-ok';
                      } else {
                        badgeEl.textContent = `⚠ Devre Dışı (${eng.state || 'Hata'})`;
                        badgeEl.className = 'badge dist';
                      }
                    }
                  }
                }
              }
              const v8h = v8Settled.status === 'fulfilled' ? v8Settled.value : null;
              if (v8h && typeof v8h === 'object') {
                const setV8Badge = (key, ok, labelOk, labelFail) => {
                  const elBadge = document.querySelector(`[data-engine-badge="${key}"]`);
                  if (!elBadge) return;
                  elBadge.textContent = ok ? labelOk : labelFail;
                  elBadge.className = ok ? 'badge mx-ok' : 'badge dist';
                };
                setV8Badge(
                  'aftership_go',
                  Boolean(v8h.aftership_sidecar_running),
                  '● Canlı SMTP Yan Servisi (:8089)',
                  '⚠ Yan Servis Beklemede (DNS MX Yedeği)'
                );
                setV8Badge(
                  'crawl4ai_scrapling',
                  Boolean(v8h.crawl4ai && v8h.scrapling),
                  `● Aktif (Crawl4AI + Scrapling${v8h.patchright ? ' + Patchright' : ''})`,
                  '⚠ Kısmi / Devre Dışı'
                );
                setV8Badge(
                  'fastembed_model2vec',
                  Boolean(v8h.fastembed && v8h.model2vec && v8h.usearch_hnsw),
                  `● Aktif (Potion-128M${v8h.potion_multilingual_cached ? ' Çevrimdışı Önbellekli' : ''} + HNSW)`,
                  '⚠ Devre Dışı'
                );
                setV8Badge(
                  'libpostal_c',
                  Boolean(v8h.libpostal),
                  '● Doğrulandı (C NLP Adres Motoru)',
                  '⚠ Regex Adres Yedeği'
                );
                setV8Badge(
                  'docling_pdf',
                  Boolean(v8h.docling),
                  '● Aktif (Docling 2 Layout + OCR)',
                  '⚠ Kurulu Değil'
                );
                const pd = v8h.projectdiscovery || {};
                const pdCnt = ['dnsx', 'httpx', 'katana'].filter(k => Boolean(pd[k])).length;
                setV8Badge(
                  'projectdiscovery',
                  pdCnt === 3,
                  '● Aktif (3/3 Go İkili: dnsx · httpx · katana)',
                  pdCnt > 0 ? `⚠ Kısmi (${pdCnt}/3 İkili)` : '⚠ İkililer Eksik'
                );
                const mlxOk = Boolean(v8h.mlx_lm && v8h.mlx_model_cached);
                setV8Badge(
                  'mlx_apple_silicon',
                  mlxOk,
                  `● Aktif (Qwen2.5-7B-4bit${v8h.mlx_loaded_in_memory ? ' · GPU Bellekte Hazır' : ' · Önbellekte'})`,
                  v8h.mlx_lm ? '⚠ Ağırlık İndirilmedi (Kural Yedeği)' : '⚠ Desteklenmiyor'
                );
              }
            }).catch(() => {});
          }

          try {
            const st = await turboApi('status', undefined, 4000);
            if (st) {
              turboIsPaused = Boolean(st.paused);
              if ($('enrichPauseBtn')) {
                $('enrichPauseBtn').textContent = turboIsPaused ? '▶ Devam Ettir' : '⏸ Duraklat';
              }
              if ($('enrichLiveStatus')) {
                $('enrichLiveStatus').textContent =
                  `Durum: 128-Korutin Turbo Motor ${turboIsPaused ? 'Duraklatıldı' : 'Hazır'} · Doğrulanmış E-posta: ${fmt(st.contacts || 0)} · Tel: ${fmt(st.phones || 0)}`;
              }
            }
          } catch (err) { console.debug(err); }

          return true;
        }
      } catch {
        // Expected on remote PCs/phones where local desktop server is not running
      }
    }
    turboConnected = false;
    turboToken = '';
    // Probe optional same-origin Serverless Cloud Intelligence API only when advertised by manifest or window flag
    cloudApiConnected = false;
    if ((manifest && manifest.cloud_api === true) || window.HARITALAR_CLOUD_API === true) {
      try {
        const cCtrl = new AbortController();
        const cTimer = setTimeout(() => cCtrl.abort(), 1600);
        const cRes = await fetch('/api/cloud/health', { signal: cCtrl.signal });
        clearTimeout(cTimer);
        if (cRes.ok) {
          const cJson = await cRes.json().catch(() => ({}));
          if (cJson && cJson.status === 'active') cloudApiConnected = true;
        }
      } catch (err) { console.debug(err); }
    }

    const badge = $('engineBadge');
    if (badge) badge.className = 'engine-badge cloud';
    $('engineText').textContent = cloudApiConnected ? 'Bulut Sunucu Aktif' : 'Bulut Modu Hazır';
    $('enrichBtn').textContent = 'E-posta Kayıtlarını Doğrula';
    const indBadge = $('industrialBadge');
    if (indBadge) indBadge.style.display = 'none';
    const shardTotalCount = (manifest && manifest.shards) ? Object.keys(manifest.shards).length : 86;
    if ($('engineMatrixTitle')) {
      $('engineMatrixTitle').textContent = 'Endüstriyel Motor Matrisi — Bulut Modu (Yerel Servis Bağlı Değil)';
    }
    if ($('engineMatrixSubtitle')) {
      $('engineMatrixSubtitle').textContent =
        `Şu anda tarayıcı Bulut Modunda (${shardTotalCount} Ön-İndeksli Küresel/Ulusal CDN Parçası + Çoklu Ayna OSM + İkili DNS-over-HTTPS) çalışıyor. Aşağıdaki 9 derlenmiş C/C++/Rust motoru için yerel masaüstü servisi gereklidir:`;
    }
    document.querySelectorAll('[data-engine-badge]').forEach(elBadge => {
      elBadge.textContent = '☁ Yerel Servis Kapalı (Bulut Yedeği)';
      elBadge.className = 'badge dist';
    });
    if ($('enrichLiveStatus')) {
      $('enrichLiveStatus').textContent = 'Durum: Bulut İkili DNS-over-HTTPS (Google + Cloudflare) MX/SPF/DMARC doğrulama motoru hazır.';
    }
    return false;
  }

  async function authedLocalFetch(apiUrl, fetchOpts = {}, allowRetry = true) {
    if (!turboToken) {
      await probeTurboBridge(true);
    }
    const baseHeaders = { ...(fetchOpts.headers || {}) };
    if (turboToken) baseHeaders['X-Local-Token'] = turboToken;
    let res = await fetch(apiUrl, { ...fetchOpts, headers: baseHeaders });
    if ((res.status === 401 || res.status === 403) && allowRetry) {
      const refreshed = await probeTurboBridge(true);
      if (refreshed && turboToken) {
        const retryHeaders = { ...(fetchOpts.headers || {}), 'X-Local-Token': turboToken };
        res = await fetch(apiUrl, { ...fetchOpts, headers: retryHeaders });
      }
    }
    return res;
  }

  async function turboApi(path, body, timeoutMs = 8000, externalSignal = null, _isRetry = false) {
    if (!turboToken && !_isRetry) {
      await probeTurboBridge(true);
    }
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    const onExternalAbort = () => ctrl.abort();
    if (externalSignal) {
      if (externalSignal.aborted) ctrl.abort();
      else externalSignal.addEventListener('abort', onExternalAbort, { once: true });
    }
    try {
      const res = await fetch(`${LOCAL_API}/api/${path}`, {
        method: body === undefined ? 'GET' : 'POST',
        headers: {
          'X-Local-Token': turboToken,
          ...(body === undefined ? {} : { 'Content-Type': 'application/json' })
        },
        signal: ctrl.signal,
        ...(body === undefined ? {} : { body: JSON.stringify(body) })
      });
      if ((res.status === 401 || res.status === 403) && !_isRetry) {
        const ok = await probeTurboBridge(true);
        if (ok && turboToken) {
          return await turboApi(path, body, timeoutMs, externalSignal, true);
        }
      }
      const payload = await res.json();
      if (!res.ok) throw new Error(payload.error || 'Yerel motor hatası');
      return payload;
    } finally {
      clearTimeout(timer);
      if (externalSignal) externalSignal.removeEventListener('abort', onExternalAbort);
    }
  }

  // Zero-allocation lazy tuple wrapper for instant (<5ms) scanning across 500k+ megacity shards
  function unpackShard(data) {
    const cats = data.cats || [];
    const catsSearch = cats.map(c => ` ${fold(c)} `);
    const dists = data.dists || [''];
    const distsFolded = dists.map(d => fold(d));
    const city = data.city || '';
    const rows = data.rows || [];
    return {
      isTupleShard: true,
      city,
      region: data.region || city,
      cats,
      catsSearch,
      dists,
      distsFolded,
      rows
    };
  }

  function materializeTuple(dataset, r) {
    const name = r[0] || '';
    const category = dataset.cats[r[1]] || 'İşletme';
    const city = dataset.city;
    const district = dataset.dists[r[2]] || '';
    const website = r[3] || '';
    const rawEmails = Array.isArray(r[4]) ? r[4] : [];
    const emails = rawEmails.filter(isUsableCommercialEmail);
    const phones = Array.isArray(r[5]) ? r[5] : [];
    const address = r[6] || '';
    const lat = r[7];
    const lon = r[8];
    const conf = r[9] || 75;

    const wa = detectWhatsapp(phones);
    const isEfatura = detectEfatura(name, rawEmails);
    const isEnterpriseMail = detectEnterpriseMail(emails);
    const nace = resolveNaceClient(category, name);

    return {
      name,
      category,
      city,
      district,
      website,
      emails,
      phones,
      address,
      lat,
      lon,
      conf,
      hasWhatsapp: Boolean(wa),
      whatsappUrl: wa ? wa.url : '',
      whatsappNum: wa ? wa.num : '',
      whatsapp: wa ? wa.url : '',
      isEfatura,
      efatura: isEfatura,
      isEnterpriseMail,
      tech: isEnterpriseMail ? 'Kurumsal Mail' : '',
      nace_code: nace.code,
      nace_title: nace.title,
      nace
    };
  }

  let manifestLoadPromise = null;

  async function ensureManifestLoaded(externalSignal = null) {
    if (manifest && manifest.shards && Object.keys(manifest.shards).length > 0) {
      return manifest;
    }
    if (manifestLoadPromise) return manifestLoadPromise;
    manifestLoadPromise = (async () => {
      for (let attempt = 1; attempt <= 2; attempt++) {
        if (externalSignal && externalSignal.aborted) {
          throw new DOMException('Arama iptal edildi', 'AbortError');
        }
        const ctrl = new AbortController();
        const timer = setTimeout(() => ctrl.abort(), 10000);
        const onExtAbort = () => ctrl.abort();
        if (externalSignal) externalSignal.addEventListener('abort', onExtAbort, { once: true });
        try {
          const url = attempt === 1
            ? '/data/manifest.json?v=7.4.0'
            : `/data/manifest.json?v=7.4.0&r=${attempt}&t=${Date.now()}`;
          const res = await fetch(url, { cache: attempt === 1 ? 'no-cache' : 'no-store', signal: ctrl.signal });
          if (res.ok) {
            const parsed = await res.json();
            if (parsed && parsed.shards) {
              manifest = parsed;
              return manifest;
            }
          }
        } catch (err) {
          if (externalSignal && externalSignal.aborted) throw err;
        } finally {
          clearTimeout(timer);
          if (externalSignal) externalSignal.removeEventListener('abort', onExtAbort);
        }
      }
      return manifest;
    })();
    try {
      return await manifestLoadPromise;
    } finally {
      manifestLoadPromise = null;
    }
  }

  async function loadCdnShard(slug, externalSignal = null) {
    if (shardCache.has(slug)) return shardCache.get(slug);
    await ensureManifestLoaded(externalSignal);
    const meta = manifest.shards && manifest.shards[slug];
    if (!meta) return null;

    const timeoutMs = Math.max(18000, Math.min(60000, 12000 + Math.round((meta.gzip_bytes || 0) / 512)));
    const maxAttempts = 3;
    let lastErr = null;

    for (let attempt = 1; attempt <= maxAttempts; attempt++) {
      if (externalSignal && externalSignal.aborted) {
        throw new DOMException('Arama iptal edildi', 'AbortError');
      }
      if (attempt === 1) {
        setStatus(`${meta.city} firma rehberi yükleniyor…`, 'Yükleniyor', false, 45);
      } else {
        setStatus(`${meta.city} veri paketi yeniden bağlanıyor (${attempt}/${maxAttempts})…`, 'Yeniden Deneniyor', false, 45);
        await new Promise((resolve, reject) => {
          const t = setTimeout(resolve, 350 * attempt);
          if (externalSignal) {
            externalSignal.addEventListener('abort', () => {
              clearTimeout(t);
              reject(new DOMException('Arama iptal edildi', 'AbortError'));
            }, { once: true });
          }
        });
      }

      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), timeoutMs);
      const onExtAbort = () => ctrl.abort();
      if (externalSignal) externalSignal.addEventListener('abort', onExtAbort, { once: true });

      try {
        const reqUrl = attempt === 1
          ? meta.file
          : `${meta.file}${meta.file.includes('?') ? '&' : '?'}r=${attempt}&t=${Date.now()}`;
        const res = await fetch(reqUrl, {
          signal: ctrl.signal,
          ...(attempt > 1 ? { cache: 'no-store' } : {})
        });
        if (!res.ok) throw new Error(`Veri paketi okunamadı (HTTP ${res.status})`);
        const buf = await res.arrayBuffer();
        const u8 = new Uint8Array(buf);
        let raw;
        if (u8.length >= 2 && u8[0] === 0x1f && u8[1] === 0x8b && typeof DecompressionStream === 'function') {
          const ds = new DecompressionStream('gzip');
          const decompressed = new Response(new Blob([u8]).stream().pipeThrough(ds));
          raw = await decompressed.json();
        } else {
          raw = JSON.parse(new TextDecoder('utf-8').decode(u8));
        }
        const unpacked = unpackShard(raw);
        shardCache.set(slug, unpacked);
        return unpacked;
      } catch (err) {
        if (externalSignal && externalSignal.aborted) throw err;
        lastErr = err;
      } finally {
        clearTimeout(timer);
        if (externalSignal) externalSignal.removeEventListener('abort', onExtAbort);
      }
    }

    throw new Error(`${meta.city} veri paketi ağ kesintisi nedeniyle yüklenemedi (${lastErr && lastErr.message ? lastErr.message : 'Zaman aşımı'}). Yeniden deneyin.`);
  }

  // Live OpenStreetMap Nominatim + Zero-Latency City Lookup for any city in the world
  async function resolveCityBbox(city, country) {
    if (country === 'Türkiye' && CITY_BOXES[city]) {
      const [w, s, e, n] = CITY_BOXES[city].split(',').map(Number);
      return [w, s, e, n];
    }
    const cFold = fold(city);
    if (GLOBAL_CITY_COORDS[cFold]) {
      const [lat, lon, span] = GLOBAL_CITY_COORDS[cFold];
      return [lon - span * 1.35, lat - span, lon + span * 1.35, lat + span];
    }
    const cMeta = GLOBAL_COUNTRIES[country];
    const qCountry = (cMeta && cMeta.en) || country;
    const url = 'https://nominatim.openstreetmap.org/search?format=jsonv2&limit=1&q=' +
      encodeURIComponent(`${city}, ${qCountry}`);
    const res = await fetch(url, { headers: { 'Accept-Language': 'en,tr' } });
    if (!res.ok) throw new Error('Bölge koordinatı çözümlenemedi');
    const arr = await res.json();
    if (!arr.length || !arr[0].boundingbox) {
      throw new Error(`"${city}, ${country}" için harita sınırı bulunamadı`);
    }
    const [south, north, west, east] = arr[0].boundingbox.map(Number);
    const cLat = Number(arr[0].lat || (south + north) / 2);
    const cLon = Number(arr[0].lon || (west + east) / 2);
    // Clamp metropolitan core to max ±0.18° so Overpass never times out on wide regions
    return [
      Math.max(west, cLon - 0.22),
      Math.max(south, cLat - 0.16),
      Math.min(east, cLon + 0.22),
      Math.min(north, cLat + 0.16)
    ];
  }

  const COUNTRY_DIAL_PREFIX = {
    'TR': '90', 'DE': '49', 'GB': '44', 'NL': '31', 'FR': '33', 'IT': '39', 'ES': '34',
    'BE': '32', 'AT': '43', 'CH': '41', 'PL': '48', 'RO': '40', 'BG': '359', 'GR': '30',
    'CZ': '420', 'HU': '36', 'SE': '46', 'DK': '45', 'NO': '47', 'PT': '351', 'IE': '353',
    'RS': '381', 'BA': '387', 'AL': '355', 'HR': '385', 'AE': '971', 'SA': '966', 'QA': '974',
    'KW': '965', 'OM': '968', 'BH': '973', 'IQ': '964', 'JO': '962', 'AZ': '994', 'CY': '90',
    'KZ': '7', 'UZ': '998', 'GE': '995', 'RU': '7', 'US': '1', 'CA': '1', 'CN': '86',
    'JP': '81', 'KR': '82', 'IN': '91', 'EG': '20', 'MA': '212', 'DZ': '213'
  };

  function normalizePhoneClient(raw, country = 'Türkiye') {
    if (!raw) return '';
    const str = String(raw).trim();
    const digits = str.replace(/\D+/g, '');
    if (!digits || digits.length < 7) return '';
    if (str.startsWith('+') && digits.length >= 9 && digits.length <= 15) return '+' + digits;
    if (str.startsWith('00') && digits.length >= 11 && digits.length <= 17) return '+' + digits.slice(2);
    const iso = (GLOBAL_COUNTRIES[country] && GLOBAL_COUNTRIES[country].iso) || 'TR';
    const dial = COUNTRY_DIAL_PREFIX[iso] || '90';
    if (iso === 'TR') {
      if (digits.length === 10 && /^[23458]/.test(digits)) return '+90' + digits;
      if (digits.length === 11 && digits.startsWith('0')) return '+90' + digits.slice(1);
      if (digits.length === 12 && digits.startsWith('90')) return '+' + digits;
    } else {
      if (digits.startsWith(dial) && digits.length >= dial.length + 7 && digits.length <= 15) return '+' + digits;
      if (digits.startsWith('0') && digits.length >= 8 && digits.length <= 13) return '+' + dial + digits.slice(1);
      if (digits.length >= 8 && digits.length <= 11) return '+' + dial + digits;
    }
    if (digits.length >= 10 && digits.length <= 15) return '+' + digits;
    return '';
  }

  const NON_B2B_AMENITIES = new Set([
    'bench', 'waste_basket', 'parking', 'parking_space', 'parking_entrance', 'bicycle_parking',
    'motorcycle_parking', 'toilets', 'fountain', 'post_box', 'atm', 'vending_machine', 'shelter',
    'drinking_water', 'recycling', 'hunting_stand', 'clock', 'telephone', 'grit_bin', ' bollard'
  ]);

  function isBusinessOsmTags(tags) {
    if (!tags || !(tags.name || tags.brand)) return false;
    if (tags.shop || tags.craft || tags.office || tags.industrial || tags.company || tags.healthcare || tags.wholesale) return true;
    if (tags.man_made === 'works' || tags.building === 'industrial' || tags.building === 'warehouse' || tags.building === 'commercial') return true;
    if (tags.tourism && tags.tourism !== 'information' && tags.tourism !== 'viewpoint' && tags.tourism !== 'artwork') return true;
    if (tags.amenity && !NON_B2B_AMENITIES.has(tags.amenity)) return true;
    return false;
  }

  function elementMatchesTagClauses(tags, tagClauses) {
    if (!tags || !tagClauses || !tagClauses.length) return false;
    for (const c of tagClauses) {
      const mEq = c.match(/^\["([^"]+)"="([^"]+)"\]$/);
      if (mEq) {
        if (tags[mEq[1]] === mEq[2]) return true;
        continue;
      }
      const mRx = c.match(/^\["([^"]+)"~"([^"]+)"(?:,i)?\]$/);
      if (mRx) {
        const val = tags[mRx[1]];
        if (val) {
          try {
            if (new RegExp(mRx[2], 'i').test(String(val))) return true;
          } catch (err) { console.debug(err); }
        }
        continue;
      }
      const mKey = c.match(/^\["([^"]+)"\]$/);
      if (mKey && tags[mKey[1]]) return true;
    }
    return false;
  }

  async function fetchSingleOsmV06Tile(w, s, e, n, attempt = 0) {
    const url = `https://api.openstreetmap.org/api/0.6/map.json?bbox=${w.toFixed(4)},${s.toFixed(4)},${e.toFixed(4)},${n.toFixed(4)}`;
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 8000);
    try {
      const r = await fetch(url, { signal: ctrl.signal });
      if (r.status === 400 && attempt < 2) {
        clearTimeout(timer);
        const cx = (w + e) / 2;
        const cy = (s + n) / 2;
        const hw = (e - w) * 0.32;
        const hh = (n - s) * 0.32;
        return fetchSingleOsmV06Tile(cx - hw, cy - hh, cx + hw, cy + hh, attempt + 1);
      }
      if (!r.ok) return { ok: false, pois: [] };
      const j = await r.json();
      const els = Array.isArray(j.elements) ? j.elements : [];
      const nodeCoords = new Map();
      for (let i = 0; i < els.length; i++) {
        const el0 = els[i];
        if (el0.type === 'node' && typeof el0.lat === 'number' && typeof el0.lon === 'number') {
          nodeCoords.set(el0.id, [el0.lat, el0.lon]);
        }
      }
      const pois = [];
      for (let i = 0; i < els.length; i++) {
        const el0 = els[i];
        if (!isBusinessOsmTags(el0.tags)) continue;
        let lat = el0.lat;
        let lon = el0.lon;
        if ((typeof lat !== 'number' || typeof lon !== 'number') && Array.isArray(el0.nodes)) {
          for (let ni = 0; ni < el0.nodes.length; ni++) {
            const pt = nodeCoords.get(el0.nodes[ni]);
            if (pt) {
              lat = pt[0];
              lon = pt[1];
              break;
            }
          }
        }
        if (typeof lat === 'number' && typeof lon === 'number') {
          pois.push({ lat, lon, tags: el0.tags });
        }
      }
      return { ok: true, pois };
    } catch {
      return { ok: false, pois: [] };
    } finally {
      clearTimeout(timer);
    }
  }

  async function fetchOsmApiV06CityTiles(cLat, cLon, exactTags, termList, tileCount = 3) {
    const offsets = [
      [0.0, 0.0],
      [0.011, 0.0],
      [-0.011, 0.0],
      [0.0, 0.009],
      [0.0, -0.009]
    ].slice(0, tileCount);
    const hw = 0.0050;
    const hh = 0.0040;
    const tileResults = await Promise.all(
      offsets.map(([dx, dy]) =>
        fetchSingleOsmV06Tile(cLon + dx - hw, cLat + dy - hh, cLon + dx + hw, cLat + dy + hh)
      )
    );
    const anyTileOk = tileResults.some(t => t && t.ok);
    const hasExact = Boolean(exactTags && exactTags.length);
    const hasTerms = Boolean(termList && termList.length);
    const matched = [];
    for (const tr of tileResults) {
      for (const item of (tr.pois || [])) {
        const t = item.tags || {};
        const tagHit = hasExact && elementMatchesTagClauses(t, exactTags);
        if (!hasExact && !hasTerms) {
          matched.push(item);
          continue;
        }
        if (tagHit) {
          item._tagMatched = true;
          matched.push(item);
          continue;
        }
        if (hasTerms) {
          const catStr = String(t.shop || t.craft || t.industrial || t.office || t.amenity || t.tourism || t.healthcare || '').replace(/_/g, ' ');
          const hay = ` ${fold(t.name || t.brand || '')} ${fold(catStr)} ${fold(t.product || '')} ${fold(t.description || '')} `;
          if (matchesTerms(hay, termList)) {
            item._tagMatched = true;
            matched.push(item);
          }
        }
      }
    }
    return { elements: matched, anyTileOk };
  }

  async function fetchPhotonOsmFallback(city, country, sector, bbox, tagClauses) {
    const [w, s, e, n] = bbox;
    const bbParam = `${w.toFixed(4)},${s.toFixed(4)},${e.toFixed(4)},${n.toFixed(4)}`;
    const kvTags = [];
    for (const c of tagClauses) {
      const mEq = c.match(/^\["([^"]+)"="([^"]+)"\]$/);
      if (mEq) {
        kvTags.push(`${mEq[1]}:${mEq[2]}`);
        continue;
      }
      const mRx = c.match(/^\["([^"]+)"~"([^"]+)"\]$/);
      if (mRx && mRx[1] !== 'name') {
        for (const v of mRx[2].split('|').slice(0, 2)) {
          const vc = v.trim();
          if (/^[a-z_]+$/.test(vc)) kvTags.push(`${mRx[1]}:${vc}`);
        }
      }
    }
    const uniqueKv = Array.from(new Set(kvTags));
    const expanded = expandSectorTerms(sector || '');
    const kwCandidates = [];
    for (const t of expanded) {
      if (!t.includes(' ') && /^[a-z]+$/.test(t) && t.length >= 4 && !kwCandidates.includes(t)) {
        kwCandidates.push(t);
        if (kwCandidates.length >= 2) break;
      }
    }
    if (!kwCandidates.length && sector) kwCandidates.push(fold(sector).split(' ')[0] || 'company');

    // Rate-limit safe: at most 2 Photon queries total so Komoot firewall never resets TCP
    const queries = uniqueKv.slice(0, 1).map(kv => {
      const u = new URL('https://photon.komoot.io/api/');
      u.searchParams.set('q', city);
      u.searchParams.set('bbox', bbParam);
      u.searchParams.set('osm_tag', kv);
      u.searchParams.set('limit', '50');
      return u.toString();
    });
    if (kwCandidates.length) {
      const kwUrl = new URL('https://photon.komoot.io/api/');
      kwUrl.searchParams.set('q', kwCandidates[0]);
      kwUrl.searchParams.set('bbox', bbParam);
      kwUrl.searchParams.set('limit', '50');
      queries.push(kwUrl.toString());
    }

    let anyPhotonHttpOk = false;
    const settled = await Promise.allSettled(queries.map(async u => {
      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), 4500);
      try {
        const r = await fetch(u, { signal: ctrl.signal });
        if (!r.ok) return [];
        anyPhotonHttpOk = true;
        const j = await r.json();
        return Array.isArray(j.features) ? j.features : [];
      } finally {
        clearTimeout(timer);
      }
    }));

    const featMap = new Map();
    for (const item of settled) {
      if (item.status !== 'fulfilled') continue;
      for (const f of item.value) {
        const p = f && f.properties;
        const coords = f && f.geometry && f.geometry.coordinates;
        if (!p || !p.name || !Array.isArray(coords) || coords.length < 2) continue;
        const lon = Number(coords[0]);
        const lat = Number(coords[1]);
        if (!(lon >= w && lon <= e && lat >= s && lat <= n)) continue;
        const osmType = p.osm_type;
        const osmId = p.osm_id;
        if (!osmId || (osmType !== 'N' && osmType !== 'W')) continue;
        if (p.osm_key === 'highway' || p.osm_key === 'place' || p.osm_key === 'boundary' || p.osm_key === 'railway' || p.osm_key === 'public_transport') continue;
        const key = `${osmType}:${osmId}`;
        if (!featMap.has(key)) featMap.set(key, { p, lon, lat });
      }
    }
    if (!featMap.size) return { elements: [], anyOk: anyPhotonHttpOk };

    const nodeIds = [];
    const wayIds = [];
    for (const k of featMap.keys()) {
      const [t, id] = k.split(':');
      if (t === 'N') nodeIds.push(id);
      else if (t === 'W') wayIds.push(id);
    }

    const richTags = new Map();
    const fetchOsmBatch = async (kind, ids) => {
      for (let i = 0; i < ids.length; i += 80) {
        const chunk = ids.slice(i, i + 80).join(',');
        const paramName = kind === 'nodes' ? 'nodes' : 'ways';
        const ctrl = new AbortController();
        const timer = setTimeout(() => ctrl.abort(), 5500);
        try {
          const r = await fetch(`https://api.openstreetmap.org/api/0.6/${kind}.json?${paramName}=${chunk}`, { signal: ctrl.signal });
          if (r.ok) {
            const j = await r.json();
            for (const el of (j.elements || [])) {
              const prefix = kind === 'nodes' ? 'N' : 'W';
              if (el.tags) richTags.set(`${prefix}:${el.id}`, el.tags);
            }
          }
        } catch {
          // Best-effort contact enrichment
        } finally {
          clearTimeout(timer);
        }
      }
    };
    await Promise.all([
      nodeIds.length ? fetchOsmBatch('nodes', nodeIds) : Promise.resolve(),
      wayIds.length ? fetchOsmBatch('ways', wayIds) : Promise.resolve()
    ]);

    const out = [];
    for (const [k, info] of featMap.entries()) {
      const p = info.p;
      const osmTags = richTags.get(k) || {};
      const mergedTags = {
        name: p.name,
        ...(p.osm_key && p.osm_value ? { [p.osm_key]: p.osm_value } : {}),
        ...(p.street ? { 'addr:street': p.street } : {}),
        ...(p.housenumber ? { 'addr:housenumber': String(p.housenumber) } : {}),
        ...(p.district || p.locality ? { 'addr:district': p.district || p.locality } : {}),
        ...osmTags
      };
      out.push({
        lat: info.lat,
        lon: info.lon,
        tags: mergedTags,
        _tagMatched: Boolean(uniqueKv.length)
      });
    }
    return { elements: out, anyOk: true };
  }

  function resolveSectorExactTags(sector) {
    const fsec = fold((sector || '').split('|')[0]);
    const stemSec = stemTr(fsec);
    let exactTags = OSM_SECTOR_TAGS[fsec] || OSM_SECTOR_TAGS[stemSec];
    if (!exactTags) {
      const canonSectors = resolveClientCanonicalSectors(fsec);
      const mergedCanonTags = [];
      for (const cs of canonSectors) {
        if (OSM_SECTOR_TAGS[cs]) {
          for (const t of OSM_SECTOR_TAGS[cs]) {
            if (!mergedCanonTags.includes(t)) mergedCanonTags.push(t);
          }
        }
      }
      if (mergedCanonTags.length) exactTags = mergedCanonTags;
    }
    return exactTags || null;
  }

  function buildRecordsFromOsmElements(elements, defaultCity, country, sector, defaultTagMatched, hubCoords = null) {
    const seen = new Set();
    const records = [];
    const distSet = new Set();

    for (const elItem of elements) {
      const tags = elItem.tags || {};
      const name = String(tags.name || tags.brand || '').trim();
      if (!name) continue;
      const lat = elItem.lat ?? (elItem.center && elItem.center.lat);
      const lon = elItem.lon ?? (elItem.center && elItem.center.lon);
      if (typeof lat !== 'number' || typeof lon !== 'number') continue;

      const dedupKey = `${fold(name)}:${Math.round(lat * 1000)}:${Math.round(lon * 1000)}`;
      if (seen.has(dedupKey)) continue;
      seen.add(dedupKey);

      let recCity = elItem._hubCity || defaultCity;
      if (!elItem._hubCity && hubCoords && hubCoords.length) {
        let bestDist = Infinity;
        for (const hc of hubCoords) {
          const d2 = (lat - hc.lat) * (lat - hc.lat) + (lon - hc.lon) * (lon - hc.lon);
          if (d2 < bestDist) {
            bestDist = d2;
            recCity = hc.city;
          }
        }
      }

      let website = String(tags.website || tags['contact:website'] || tags.url || '').trim();
      if (website && !/^https?:\/\//i.test(website)) website = 'https://' + website;

      const emails = [];
      for (const emRaw of [tags.email, tags['contact:email']]) {
        if (emRaw) {
          for (const part of String(emRaw).split(/[;,|\s]+/)) {
            if (/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(part)) emails.push(part.toLowerCase());
          }
        }
      }

      const phones = [];
      for (const phRaw of [tags.phone, tags['contact:phone'], tags.mobile, tags['contact:mobile'], tags['contact:whatsapp']]) {
        if (phRaw) {
          for (const part of String(phRaw).split(/[;,|/]+/)) {
            const np = normalizePhoneClient(part, country);
            if (np && !phones.includes(np)) phones.push(np);
          }
        }
      }

      const rawDistrict = String(tags['addr:district'] || tags['addr:city_district'] || tags['addr:suburb'] || tags['addr:borough'] || tags['addr:town'] || '').trim();
      const district = hubCoords ? (recCity || rawDistrict) : rawDistrict;
      if (district) distSet.add(district);
      const street = [tags['addr:street'], tags['addr:housenumber']].filter(Boolean).join(' ');
      const address = [street, tags['addr:neighbourhood'], rawDistrict, recCity, country !== 'Türkiye' ? country : ''].filter(Boolean).join(', ');
      const category = String(tags.shop || tags.craft || tags.industrial || tags.office || tags.amenity || tags.tourism || tags.healthcare || sector || 'İşletme').replace(/_/g, ' ');

      const search = ` ${fold(name)} ${fold(category)} ${fold(tags.product || '')} ${fold(tags.description || '')} `;
      const quickBlob = fold(`${name} ${recCity} ${district} ${website} ${emails.join(' ')} ${phones.join(' ')} ${address}`);
      const cleanEmails = Array.from(new Set(emails.filter(isUsableCommercialEmail)));
      const wa = detectWhatsapp(phones);
      const isEfatura = detectEfatura(name, emails);
      const isEnterpriseMail = detectEnterpriseMail(cleanEmails);
      const nace = resolveNaceClient(category, name);

      records.push({
        name,
        category,
        city: recCity,
        district,
        website,
        emails: cleanEmails,
        phones,
        address,
        lat,
        lon,
        conf: 85,
        search,
        sectorTagMatched: Boolean(elItem._tagMatched || defaultTagMatched),
        quickBlob,
        hasWhatsapp: Boolean(wa),
        whatsappUrl: wa ? wa.url : '',
        whatsappNum: wa ? wa.num : '',
        whatsapp: wa ? wa.url : '',
        isEfatura,
        efatura: isEfatura,
        isEnterpriseMail,
        tech: isEnterpriseMail ? 'Kurumsal Mail' : '',
        nace_code: nace.code,
        nace_title: nace.title,
        nace
      });
    }

    records.sort((a, b) => (Boolean(b.website) - Boolean(a.website)) || ((b.emails.length + b.phones.length) - (a.emails.length + a.phones.length)));
    return { records, distSet };
  }

  async function fetchLiveOverpassCity(city, country, sector) {
    const exactTags = resolveSectorExactTags(sector);
    const hasExactSectorTags = Boolean(exactTags && exactTags.length);
    const termList = expandSectorTerms(sector || '');

    // Multi-City Country-Wide Cloud Discovery ('__all__') — zero burst, unified Overpass + Fastly OSM API v0.6
    if ((city === '__all__' || city === '__all_country__') && country !== 'Türkiye' && GLOBAL_COUNTRIES[country]) {
      const multiKey = `osm:all:${slugify(country)}:${fold(sector || 'all')}`;
      if (shardCache.has(multiKey)) return shardCache.get(multiKey);

      const hubs = GLOBAL_COUNTRIES[country].cities.slice(0, 4);
      setStatus(`Tüm Şehirler (${country}) için ${hubs.join(', ')} ticaret merkezleri taranıyor…`, 'Küresel Keşif', false, 45);
      const hubCoords = [];
      for (const h of hubs) {
        const cf = fold(h);
        if (GLOBAL_CITY_COORDS[cf]) {
          hubCoords.push({ city: h, lat: GLOBAL_CITY_COORDS[cf][0], lon: GLOBAL_CITY_COORDS[cf][1] });
        } else {
          try {
            const [w0, s0, e0, n0] = await resolveCityBbox(h, country);
            hubCoords.push({ city: h, lat: (s0 + n0) / 2, lon: (w0 + e0) / 2 });
          } catch (err) { console.debug(err); }
        }
      }

      let tagClauses = hasExactSectorTags ? exactTags.slice(0, 3) : ['["shop"]', '["craft"]', '["office"]'];
      let elements = null;
      let fromOverpass = false;

      if (hubCoords.length) {
        const unionParts = [];
        for (const hc of hubCoords) {
          const bb = `(${(hc.lat - 0.08).toFixed(4)},${(hc.lon - 0.10).toFixed(4)},${(hc.lat + 0.08).toFixed(4)},${(hc.lon + 0.10).toFixed(4)})`;
          for (const tc of tagClauses) unionParts.push(`nw${tc}${bb};`);
        }
        const unionBody = `[out:json][timeout:9];(${unionParts.join('')});out center tags 300;`;
        const mirrors = OVERPASS_MIRRORS;
        const controllers = mirrors.map(() => new AbortController());
        try {
          const ovEls = await Promise.any(mirrors.map(async (endpoint, idx) => {
            const timer = setTimeout(() => controllers[idx].abort(), 3600);
            try {
              const res = await fetch(endpoint, {
                method: 'POST',
                headers: { 'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8' },
                body: 'data=' + encodeURIComponent(unionBody),
                signal: controllers[idx].signal
              });
              if (!res.ok) throw new Error('HTTP ' + res.status);
              const json = await res.json();
              if (!Array.isArray(json.elements) || !json.elements.length) throw new Error('Empty');
              return json.elements;
            } finally {
              clearTimeout(timer);
            }
          }));
          controllers.forEach(c => c.abort());
          elements = ovEls;
          fromOverpass = true;
        } catch {
          controllers.forEach(c => c.abort());
        }
      }

      let cloudSource = 'Overpass API';
      if (!elements || !elements.length) {
        setStatus(`Tüm Şehirler (${country}) için resmi OpenStreetMap Fastly CDN v0.6 motoru devreye alındı…`, 'Fastly OSM v0.6', false, 68);
        const perHubBatches = await Promise.all(
          hubCoords.map((hc, idx) =>
            fetchOsmApiV06CityTiles(hc.lat, hc.lon, exactTags, termList, idx === 0 ? 2 : 1).then(resObj => ({
              anyTileOk: Boolean(resObj && resObj.anyTileOk),
              items: ((resObj && resObj.elements) || []).map(x => Object.assign({}, x, { _hubCity: hc.city }))
            }))
          )
        );
        const anyHubOk = perHubBatches.some(b => b.anyTileOk);
        if (!fromOverpass && !anyHubOk) {
          throw new Error(`Küresel harita sunucularına ulaşılamadı (${country} için Overpass ve OpenStreetMap API v0.6 yanıt vermedi).`);
        }
        cloudSource = 'Fastly OSM API v0.6';
        elements = perHubBatches.flatMap(b => b.items);
      }

      const built = buildRecordsFromOsmElements(
        elements || [],
        hubs[0] || country,
        country,
        sector,
        fromOverpass && hasExactSectorTags,
        hubCoords
      );
      populateDistricts(`Tüm Şehirler (${country})`, Array.from(built.distSet));
      const packedAll = {
        city: `Tüm Şehirler (${country})`,
        region: `Tüm Şehirler, ${country}`,
        records: built.records,
        sourceEngine: cloudSource
      };
      if (built.records.length > 0) shardCache.set(multiKey, packedAll);
      return packedAll;
    }

    const cacheKey = `osm:${slugify(city)}:${slugify(country)}:${fold(sector || 'all')}`;
    if (shardCache.has(cacheKey)) return shardCache.get(cacheKey);

    setStatus(`${city}, ${country} coğrafi sınırları çözümleniyor…`, 'Canlı Keşif', false, 20);
    const [w, s, e, n] = await resolveCityBbox(city, country);
    const cLat = (s + n) / 2;
    const cLon = (w + e) / 2;
    const tightW = Math.max(w, cLon - 0.12);
    const tightE = Math.min(e, cLon + 0.12);
    const tightS = Math.max(s, cLat - 0.09);
    const tightN = Math.min(n, cLat + 0.09);
    const bb = `(${tightS.toFixed(4)},${tightW.toFixed(4)},${tightN.toFixed(4)},${tightE.toFixed(4)})`;
    const area = Math.abs((tightE - tightW) * (tightN - tightS));
    let tagClauses = hasExactSectorTags ? [...exactTags] : [];

    if (!tagClauses.length && sector) {
      const rawWords = fold(sector).split(/[^a-z0-9]+/).filter(
        tok => tok.length >= 3 && !CLIENT_STOPWORDS.has(tok) && !CLIENT_GENERIC_MODIFIERS.has(tok)
      );
      const rxParts = Array.from(new Set(rawWords.length ? rawWords : [sector.replace(/[^A-Za-z0-9ÇĞİÖŞÜçğıöşü ]/g, '').trim()]))
        .filter(s0 => s0 && s0.length >= 3)
        .slice(0, 4);
      if (rxParts.length && area <= 1.8) {
        tagClauses.push(`["name"~"${rxParts.join('|')}",i]`);
      }
      tagClauses.push('["shop"]', '["craft"]', '["office"]', '["industrial"]');
    }
    if (!tagClauses.length) {
      tagClauses = ['["shop"]', '["craft"]', '["office"]', '["industrial"]'];
    }

    const body = `[out:json][timeout:9];(${tagClauses.slice(0, 4).map(t => `nw${t}${bb};`).join('')});out center tags 350;`;
    setStatus(`${city} (${country}) için küresel harita kümeleri taranıyor…`, 'Küresel Keşif', false, 55);

    let elements = null;
    let fromOverpass = false;
    let cloudSource = 'Overpass API';
    const mirrors = OVERPASS_MIRRORS;
    const controllers = mirrors.map(() => new AbortController());
    try {
      elements = await Promise.any(mirrors.map(async (endpoint, idx) => {
        const timer = setTimeout(() => controllers[idx].abort(), 3600);
        try {
          const res = await fetch(endpoint, {
            method: 'POST',
            headers: { 'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8' },
            body: 'data=' + encodeURIComponent(body),
            signal: controllers[idx].signal
          });
          if (!res.ok) throw new Error('HTTP ' + res.status);
          const json = await res.json();
          if (!Array.isArray(json.elements) || !json.elements.length) throw new Error('Empty');
          return json.elements;
        } finally {
          clearTimeout(timer);
        }
      }));
      controllers.forEach(c => c.abort());
      fromOverpass = true;
    } catch {
      controllers.forEach(c => c.abort());
      setStatus(`${city} için resmi OpenStreetMap Fastly CDN v0.6 motoru devreye alındı…`, 'Fastly OSM v0.6', false, 70);
      const v06Res = await fetchOsmApiV06CityTiles(cLat, cLon, exactTags, termList, 3);
      elements = v06Res.elements;
      cloudSource = 'Fastly OSM API v0.6';
      let photonOk = false;
      if (!elements || !elements.length) {
        const phRes = await fetchPhotonOsmFallback(city, country, sector, [tightW, tightS, tightE, tightN], tagClauses);
        elements = phRes.elements;
        photonOk = Boolean(phRes.anyOk);
        if (elements && elements.length) cloudSource = 'Photon + OSM v0.6';
      }
      if (!v06Res.anyTileOk && !photonOk) {
        throw new Error(`Canlı harita sunucularına ulaşılamadı (${city} için Overpass ve OpenStreetMap API v0.6 yanıt vermedi).`);
      }
    }
    if (!elements) {
      elements = [];
    }

    const built = buildRecordsFromOsmElements(elements, city, country, sector, fromOverpass && hasExactSectorTags, null);
    populateDistricts(city, Array.from(built.distSet));
    const packed = { city, region: `${city}, ${country}`, records: built.records, sourceEngine: cloudSource };
    if (built.records.length > 0) shardCache.set(cacheKey, packed);
    return packed;
  }

  // Render District Quick Strip from [district, count] pairs
  function renderDistrictCounts(entries, totalCount, selectedDistrict) {
    const strip = $('districtStrip');
    strip.replaceChildren();
    if (!entries || !entries.length) return;

    const top = entries.slice(0, 14);
    const allBtn = el('button', `Tüm İlçeler (${fmt(totalCount)})`, 'chip' + (!selectedDistrict ? ' active' : ''));
    allBtn.type = 'button';
    allBtn.addEventListener('click', () => {
      $('districtSelect').value = '';
      currentOffset = 0;
      executeSearch(false);
    });
    strip.append(allBtn);

    for (const [dist, cnt] of top) {
      const b = el('button', `${dist} (${fmt(cnt)})`, 'chip' + (selectedDistrict === dist ? ' active' : ''));
      b.type = 'button';
      b.addEventListener('click', () => {
        const sel = $('districtSelect');
        if (!Array.from(sel.options).some(o => o.value === dist)) {
          const o = el('option', dist);
          o.value = dist;
          sel.append(o);
        }
        sel.value = selectedDistrict === dist ? '' : dist;
        currentOffset = 0;
        executeSearch(false);
      });
      strip.append(b);
    }
  }

  function renderDistrictStrip(records, selectedDistrict) {
    if (!records || !records.length) {
      $('districtStrip').replaceChildren();
      return;
    }
    const counts = new Map();
    for (const r of records) {
      if (r.district) counts.set(r.district, (counts.get(r.district) || 0) + 1);
    }
    const top = Array.from(counts.entries()).sort((a, b) => b[1] - a[1]);
    renderDistrictCounts(top, records.length, selectedDistrict);
  }

  // 100% API-Free Deterministic Quality & Trust Feedback Evaluator
  function evaluateFirmQuality(r) {
    const rawConf = r && r.conf != null ? Number(r.conf) : (r && r.confidence != null ? Number(r.confidence) : 75);
    const pctConf = Number.isFinite(rawConf) ? (rawConf <= 1 && rawConf > 0 ? rawConf * 100 : rawConf) : 75;
    const clampedConf = Math.max(0, Math.min(100, pctConf));

    const hasSite = Boolean(r && r.website);
    const hasEmail = Boolean(r && r.emails && r.emails.length);
    const hasPhone = Boolean(r && r.phones && r.phones.length);
    const hasWa = Boolean(r && (r.hasWhatsapp || r.whatsapp || r.whatsappUrl));
    const hasEfatura = Boolean(r && (r.isEfatura || r.efatura));
    const hasCorpMail = Boolean(r && (r.isEnterpriseMail || r.tech));
    const hasAddr = Boolean(r && r.address && r.district);

    let score = Math.round(clampedConf * 0.25);
    if (hasSite) score += 20;
    if (hasPhone) score += 18;
    if (hasWa) score += 8;
    if (hasEmail) score += 15;
    if (hasCorpMail) score += 6;
    if (hasEfatura) score += 5;
    if (hasAddr) score += 3;
    score = Math.max(0, Math.min(100, score));

    const positives = [];
    const missing = [];
    if (hasSite) positives.push('Web');
    else missing.push('Web');
    if (hasCorpMail) positives.push('Kurumsal Mail');
    else if (hasEmail) positives.push('E-posta');
    else missing.push('E-posta');
    if (hasWa) positives.push('WhatsApp');
    else if (hasPhone) positives.push('Telefon');
    else missing.push('Telefon');
    if (hasEfatura) positives.push('e-Fatura');

    if (score >= 75) {
      return {
        score,
        tier: 'good',
        verdictText: 'İyi',
        badgeText: `İyi · Güvenilir (%${score})`,
        evidenceText: positives.slice(0, 3).join(' · ') || `Doğrulama %${Math.round(clampedConf)}`,
        reason: `Güçlü kurumsal veri (%${score}/100): ${positives.join(', ')} mevcut.`,
        exportLabel: `İyi · Güvenilir (%${score})`
      };
    }
    if (score >= 45) {
      return {
        score,
        tier: 'warn',
        verdictText: 'Orta',
        badgeText: `Orta · İncelenmeli (%${score})`,
        evidenceText: missing.length ? `Eksik: ${missing.slice(0, 2).join(', ')}` : positives.slice(0, 3).join(' · '),
        reason: `Orta veri kalitesi (%${score}/100).${missing.length ? ' Eksik alanlar: ' + missing.join(', ') + '.' : ''}`,
        exportLabel: `Orta · İncelenmeli (%${score})`
      };
    }
    return {
      score,
      tier: 'bad',
      verdictText: 'Kötü',
      badgeText: `Kötü · Zayıf Veri (%${score})`,
      evidenceText: missing.length ? `Eksik: ${missing.slice(0, 2).join(', ')}` : 'İletişim kanalları zayıf',
      reason: `Düşük ulaşılabilirlik skoru (%${score}/100).${missing.length ? ' Eksik: ' + missing.join(', ') + '.' : ''}`,
      exportLabel: `Kötü · Zayıf Veri (%${score})`
    };
  }

  function matchesFeedbackFilter(r, filterVal) {
    if (!filterVal || filterVal === 'all') return true;
    return evaluateFirmQuality(r).tier === filterVal;
  }

  function compareRowsByFeedback(a, b) {
    return evaluateFirmQuality(b).score - evaluateFirmQuality(a).score;
  }

  // Render Table & Summary Strip
  function renderTableRows(rows, totalCount, stats) {
    $('emptyPrompt').hidden = true;
    $('resultsSection').hidden = false;
    $('enrichBtn').disabled = false;
    $('exportXlsxBtn').disabled = false;
    $('exportCsvBtn').disabled = false;
    if ($('toggleSearchMapBtn')) $('toggleSearchMapBtn').disabled = false;
    if ($('splinkDedupBtn')) $('splinkDedupBtn').disabled = false;
    if ($('rapidFuzzBtn')) $('rapidFuzzBtn').disabled = false;

    const f = currentFilters();
    const rawRows = Array.isArray(rows) ? rows : [];

    let displayRows = rawRows;
    let effectiveTotal = totalCount;
    if (activeMode === 'turbo-db') {
      if (f.feedbackFilter && f.feedbackFilter !== 'all') {
        displayRows = rawRows.filter(r => matchesFeedbackFilter(r, f.feedbackFilter));
        effectiveTotal = displayRows.length;
      }
      if (feedbackSortActive) {
        displayRows = [...displayRows].sort(compareRowsByFeedback);
      }
    }

    const kpiPool = activeMode === 'turbo-db' ? rawRows : activeRecords;
    let goodCount = 0;
    for (const item of kpiPool) {
      if (evaluateFirmQuality(item).tier === 'good') goodCount++;
    }
    if ($('kpiGoodFeedback')) $('kpiGoodFeedback').textContent = fmt(goodCount);
    if ($('kpiGoodFeedbackBtn')) {
      $('kpiGoodFeedbackBtn').classList.toggle('is-active', f.feedbackFilter === 'good');
    }

    $('kpiTotal').textContent = fmt(stats.total);
    if ($('kpiWhatsapp')) $('kpiWhatsapp').textContent = fmt(stats.with_whatsapp || 0);
    if ($('kpiEfatura')) $('kpiEfatura').textContent = fmt(stats.with_efatura || 0);
    $('kpiWebsites').textContent = fmt(stats.websites);
    $('kpiEmails').textContent = fmt(stats.with_email);
    $('kpiPhones').textContent = fmt(stats.with_phone);
    if ($('kpiBoth')) $('kpiBoth').textContent = fmt(stats.with_both || 0);

    document.querySelectorAll('.summary-metrics [data-contact-filter]').forEach(btn => {
      btn.classList.toggle('is-active', btn.getAttribute('data-contact-filter') === f.contactMode);
    });
    const cityLabel = f.cityDisplay || f.city;
    const locLabel = f.country === 'Türkiye' ? cityLabel : `${cityLabel} (${f.country})`;
    $('activeFilterSummary').textContent =
      `${locLabel}${f.district ? ' / ' + f.district : ''} · ${f.sector || 'Tüm Sektörler'}`;

    if ($('searchMapWrap') && !$('searchMapWrap').hidden) {
      renderSearchVectorMap(displayRows, f);
    }

    const start = effectiveTotal ? currentOffset + 1 : 0;
    const end = Math.min(currentOffset + PAGE_SIZE, effectiveTotal);
    $('pageInfoText').textContent = `${fmt(start)}–${fmt(end)} / ${fmt(effectiveTotal)}`;
    $('prevPageBtn').disabled = currentOffset <= 0;
    $('nextPageBtn').disabled = currentOffset + PAGE_SIZE >= effectiveTotal;

    const tbody = $('resultsBody');
    tbody.replaceChildren();

    if (!displayRows.length) {
      const tr = el('tr');
      const td = el('td', 'Bu filtreye uygun firma kaydı bulunamadı. İletişim veya kalite filtresini sıfırlayabilir ya da farklı ilçe/sektör seçebilirsiniz.', 'empty-state');
      td.colSpan = 8;
      tr.append(td);
      tbody.append(tr);
      return;
    }

    for (const r of displayRows) {
      const tr = el('tr');
      const fb = evaluateFirmQuality(r);
      r.quality_score = fb.score;
      r.feedback_label = fb.exportLabel;

      // 1. Firma & Adres
      const tdName = el('td');
      const nameRow = el('div', null, 'firm-name-row');
      nameRow.append(el('span', r.name, 'firm-name'));
      if (r.merged_count && r.merged_count > 1) {
        nameRow.append(el('span', `🔗 ${r.merged_count} Şube Birleşti`, 'badge splink'));
      } else if (r.cluster_id) {
        nameRow.append(el('span', `🔗 Tekil #${r.cluster_id}`, 'badge splink'));
      }
      if (typeof r.fuzzy_score === 'number') {
        nameRow.append(el('span', `⚡ %${Math.round(r.fuzzy_score)} Uyum`, 'badge nace'));
      }
      if (r.isEfatura || r.efatura) {
        nameRow.append(el('span', '🏢 e-Fatura', 'badge efatura'));
      }
      tdName.append(nameRow);
      if (r.address) tdName.append(el('span', r.address, 'firm-addr'));

      // 2. Kalite & Feedback (100% API-Free İyi / Orta / Kötü Algısı)
      const tdFeedback = el('td');
      const fbWrap = el('div', null, 'feedback-cell');
      const pill = el('span', fb.badgeText, `feedback-pill is-${fb.tier}`);
      pill.title = fb.reason;
      const meter = el('div', null, 'feedback-meter');
      const meterFill = el('div', null, `feedback-meter-fill is-${fb.tier}`);
      meterFill.style.width = `${fb.score}%`;
      meter.append(meterFill);
      const sub = el('div', fb.evidenceText, 'feedback-sub');
      fbWrap.append(pill, meter, sub);
      tdFeedback.append(fbWrap);

      // 3. Sektör, NACE & AI Rol
      const tdCat = el('td');
      tdCat.append(el('div', formatCategoryLabel(r.category, f.sector), 'cat-label'));
      const naceCode = r.nace_code || (r.nace && r.nace.code);
      const naceTitle = r.nace_title || (r.nace && r.nace.title);
      if (naceCode) {
        const naceBadge = el('span', `NACE: ${naceCode}`, 'badge nace');
        if (naceTitle) naceBadge.title = naceTitle;
        tdCat.append(naceBadge);
      }
      const bRole = r.business_role || (r.v8_qualification && r.v8_qualification.business_role);
      if (bRole && bRole !== 'Belirsiz') {
        tdCat.append(' ', el('span', bRole, 'badge dist'));
      }

      // 3. İl / İlçe
      const tdLoc = el('td');
      tdLoc.append(el('div', r.city || cityLabel, 'loc-city'));
      if (r.district) tdLoc.append(el('span', r.district, 'badge dist'));

      // 4. E-posta & Altyapı (Satın Alma Öncelikli + Ulaşılabilir Kurumsal Mailler)
      const tdEmail = el('td');
      const emails = prioritizeProcurementEmails(r.emails || [], r.website);
      const smtpMap = r.email_deliverability_map || {};
      if (emails.length) {
        const list = el('div', null, 'contact-list');
        for (const em of emails.slice(0, 4)) {
          const item = el('span', em, 'contact-item');
          if (isProcurementEmail(em)) {
            item.append(' ', el('span', '🎯 Satın Alma', 'badge proc-mail'));
          }
          const emLower = String(em || '').trim().toLowerCase();
          const smtpInfo = smtpMap[emLower];
          const dom = (emLower.split('@')[1] || '');
          if (smtpInfo) {
            const sc = Math.round(Number(smtpInfo.confidence_score || 0) * 100);
            if (smtpInfo.smtp_status === 'deliverable') {
              item.append(' ', el('span', `✓ SMTP %${sc}`, 'badge mx-ok'));
            } else if (smtpInfo.smtp_status === 'catch_all') {
              item.append(' ', el('span', `⚠ Catch-All %${sc}`, 'badge dist'));
            } else if (smtpInfo.smtp_status === 'undeliverable') {
              item.append(' ', el('span', '✗ Geçersiz MX', 'badge dist'));
            } else {
              item.append(' ', el('span', `MX %${sc}`, 'badge m365'));
            }
          } else if (mxCache.get(dom) === 'mx') {
            item.append(' ', el('span', '✓ MX', 'badge mx-ok'));
          }
          list.append(item);
        }
        if (r.tech || r.isEnterpriseMail) {
          list.append(el('span', r.tech || 'Kurumsal Mail', 'badge m365'));
        }
        if (emails.length > 4) list.append(el('span', `+${emails.length - 4} e-posta daha`, 'contact-empty'));
        tdEmail.append(list);
      } else if (r.tech) {
        const list = el('div', null, 'contact-list');
        list.append(el('span', r.tech, 'badge m365'));
        tdEmail.append(list);
      } else {
        tdEmail.append(el('span', '—', 'contact-empty'));
      }

      // 5. Telefon & WhatsApp
      const tdPhone = el('td');
      const phones = r.phones || [];
      const waUrl = r.whatsappUrl || r.whatsapp;
      if (phones.length || waUrl) {
        const list = el('div', null, 'contact-list');
        for (const ph of phones.slice(0, 3)) {
          list.append(el('span', ph, 'contact-item'));
        }
        if (waUrl) {
          const waLink = el('a', '💬 WhatsApp', 'wa-btn');
          waLink.href = waUrl;
          waLink.target = '_blank';
          waLink.rel = 'noopener noreferrer';
          waLink.title = 'WhatsApp ile tek tıkla canlı mesaj başlatın';
          list.append(waLink);
        }
        if (phones.length > 3) list.append(el('span', `+${phones.length - 3} hat daha`, 'contact-empty'));
        tdPhone.append(list);
      } else {
        tdPhone.append(el('span', '—', 'contact-empty'));
      }

      // 6. Web, Sosyal & Harita
      const tdLinks = el('td');
      const linkStack = el('div', null, 'contact-list');
      if (r.website) {
        try {
          const u = new URL(r.website);
          if (u.protocol === 'http:' || u.protocol === 'https:') {
            const a = el('a', u.hostname.replace(/^www\./, '') + ' ↗', 'ext-link');
            a.href = u.href;
            a.target = '_blank';
            a.rel = 'noopener noreferrer';
            linkStack.append(a);
          }
        } catch {
          // ignore malformed url
        }
      }
      if (Array.isArray(r.socials) && r.socials.length) {
        for (const rawSoc of r.socials.slice(0, 3)) {
          try {
            const su = new URL(String(rawSoc || ''));
            if (su.protocol !== 'http:' && su.protocol !== 'https:') continue;
            const sh = su.hostname.toLowerCase();
            let sLabel = 'Sosyal ↗';
            if (sh.includes('linkedin')) sLabel = 'LinkedIn ↗';
            else if (sh.includes('instagram')) sLabel = 'Instagram ↗';
            else if (sh.includes('facebook')) sLabel = 'Facebook ↗';
            else if (sh.includes('twitter') || sh === 'x.com' || sh.endsWith('.x.com')) sLabel = 'X ↗';
            else if (sh.includes('youtube')) sLabel = 'YouTube ↗';
            const sa = el('a', sLabel, 'badge dist');
            sa.href = su.href;
            sa.target = '_blank';
            sa.rel = 'noopener noreferrer';
            linkStack.append(sa);
          } catch (err) { console.debug(err); }
        }
      }
      const mapsA = el('a', 'Haritada Gör ↗', 'ext-link');
      const qStr = `${r.name} ${r.district || ''} ${r.city || f.city}`;
      mapsA.href = 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(qStr);
      mapsA.target = '_blank';
      mapsA.rel = 'noopener noreferrer';
      linkStack.append(mapsA);
      tdLinks.append(linkStack);

      // 7. ERP Hızlı Cari İşlemi (Madde 3)
      const tdErp = el('td');
      const erpBtn = el('button', '+ Cari Kart Oluştur', 'btn-quick-party');
      erpBtn.type = 'button';
      erpBtn.title = 'HTMLANDHTML ERP Cari Kartı Oluştur (Müşteri/Tedarikçi)';
      erpBtn.addEventListener('click', () => openQuickPartyModal(r, f));
      tdErp.append(erpBtn);

      tr.append(tdName, tdFeedback, tdCat, tdLoc, tdEmail, tdPhone, tdLinks, tdErp);
      tbody.append(tr);
    }
  }

  // Cloud Nationwide 81-Province Multi-Shard Loader (parallel HTTP/2 gzipped tuple shards)
  async function loadNationwideTrCloudShards(sector) {
    await ensureManifestLoaded();
    const shardMap = (manifest && manifest.shards) || {};
    const prioritySlugs = [
      'istanbul', 'ankara', 'izmir', 'bursa', 'antalya',
      'kocaeli', 'konya', 'adana', 'gaziantep', 'mersin',
      'kayseri', 'eskisehir', 'denizli'
    ].filter(s => shardMap[s]);
    const slugs = prioritySlugs.length ? prioritySlugs : Object.keys(shardMap).slice(0, 10);
    const loaded = await Promise.all(slugs.map(s => loadCdnShard(s).catch(() => null)));

    const termList = expandSectorTerms(sector);
    const hasTerms = termList.length > 0;
    const maxTotal = hasTerms ? 60000 : 18000;
    const perCityCap = hasTerms ? 15000 : 3000;
    const merged = [];

    for (const shard of loaded) {
      if (!shard || !shard.isTupleShard) continue;
      const catHit = hasTerms ? shard.catsSearch.map(cs => matchesTerms(cs, termList)) : null;
      let cityAdded = 0;
      const rows = shard.rows;
      for (let i = 0; i < rows.length; i++) {
        const r = rows[i];
        if (hasTerms) {
          const nameFolded = fold(r[0] || '');
          if (!catHit[r[1]] && !matchesTerms(` ${r[10] || ''} `, termList) && !matchesTerms(` ${nameFolded} `, termList)) {
            continue;
          }
        }
        const obj = materializeTuple(shard, r);
        obj.sectorTagMatched = true;
        obj.search = ` ${fold(obj.name)} ${fold(obj.category)} `;
        obj.quickBlob = fold(`${obj.name} ${obj.city} ${obj.district} ${obj.website} ${obj.emails.join(' ')} ${obj.phones.join(' ')} ${obj.address}`);
        merged.push(obj);
        cityAdded++;
        if (cityAdded >= perCityCap || merged.length >= maxTotal) break;
      }
      if (merged.length >= maxTotal) break;
    }

    return {
      isMultiTrShard: true,
      city: 'Tüm Şehirler (81 İl)',
      region: 'Tüm Şehirler, Türkiye',
      records: merged
    };
  }

  // International Pre-Indexed CDN Shard Loader (instant <50ms lookup for sharded foreign hubs + countries)
  async function loadCountryIntlCloudShards(country, city, sector) {
    await ensureManifestLoaded();
    const shardMap = (manifest && manifest.shards) || {};
    const iso = ((GLOBAL_COUNTRIES[country] && GLOBAL_COUNTRIES[country].iso) || '').toLowerCase();
    const isWild = city === '__all__' || city === '__all_country__';
    const targetSlugs = [];

    if (isWild) {
      for (const [sKey, meta] of Object.entries(shardMap)) {
        if (!sKey.startsWith('intl-')) continue;
        if (meta.country === country || (iso && sKey.startsWith(`intl-${iso}-`))) {
          targetSlugs.push(sKey);
        }
      }
    } else if (iso) {
      const candidate = `intl-${iso}-${slugify(city)}`;
      if (shardMap[candidate]) targetSlugs.push(candidate);
    }

    if (!targetSlugs.length) return null;
    const loaded = await Promise.all(targetSlugs.map(s => loadCdnShard(s).catch(() => null)));
    const termList = expandSectorTerms(sector);
    const hasTerms = termList.length > 0;
    const merged = [];

    for (const shard of loaded) {
      if (!shard || !shard.isTupleShard) continue;
      const catHit = hasTerms ? shard.catsSearch.map(cs => matchesTerms(cs, termList)) : null;
      const rows = shard.rows;
      for (let i = 0; i < rows.length; i++) {
        const r = rows[i];
        if (hasTerms) {
          const nameFolded = fold(r[0] || '');
          if (!catHit[r[1]] && !matchesTerms(` ${r[10] || ''} `, termList) && !matchesTerms(` ${nameFolded} `, termList)) {
            continue;
          }
        }
        const obj = materializeTuple(shard, r);
        if (isWild) obj.district = obj.district || shard.city;
        obj.sectorTagMatched = true;
        obj.search = ` ${fold(obj.name)} ${fold(obj.category)} `;
        obj.quickBlob = fold(`${obj.name} ${obj.city} ${obj.district} ${obj.website} ${obj.emails.join(' ')} ${obj.phones.join(' ')} ${obj.address}`);
        merged.push(obj);
      }
    }

    return {
      isMultiTrShard: true,
      city: isWild ? `Tüm Şehirler (${country})` : city,
      region: isWild ? `Tüm Şehirler, ${country}` : `${city}, ${country}`,
      records: merged
    };
  }

  // Filter in-memory shard records (O(1) category bitmask + lazy materialization)
  function filterShardRecords(dataset) {
    const f = currentFilters();
    const termList = expandSectorTerms(f.sector);
    const dFold = fold(f.district);
    const finalRows = [];
    let websites = 0, with_email = 0, with_phone = 0, with_both = 0;
    let with_whatsapp = 0, with_efatura = 0;

    if (dataset.isTupleShard) {
      const hasTerms = termList.length > 0;
      const catHit = hasTerms
        ? dataset.catsSearch.map(cs => matchesTerms(cs, termList))
        : null;
      const distCounts = new Map();
      let sectorTotal = 0;
      const rows = dataset.rows;

      for (let i = 0; i < rows.length; i++) {
        const r = rows[i];
        const nameFolded = fold(r[0] || '');
        if (hasTerms && !catHit[r[1]] && !matchesTerms(` ${r[10] || ''} `, termList) && !matchesTerms(` ${nameFolded} `, termList)) {
          continue;
        }
        if (f.naceCode) {
          const rowNace = resolveNaceClient(dataset.cats[r[1]] || '', r[0] || '');
          if (!matchesNaceFilter(rowNace, f.naceCode)) continue;
        }
        sectorTotal++;
        const distName = dataset.dists[r[2]] || '';
        if (distName) distCounts.set(distName, (distCounts.get(distName) || 0) + 1);

        if (dFold && dataset.distsFolded[r[2]] !== dFold && !fold(r[6] || '').includes(dFold)) {
          continue;
        }
        const ems = r[4] || [];
        const phs = r[5] || [];
        const he = ems.length > 0;
        const hp = phs.length > 0;

        if (f.quick) {
          const blob = fold(`${r[0]} ${distName} ${r[3]} ${ems.join(' ')} ${phs.join(' ')} ${r[6]}`);
          if (!blob.includes(f.quick)) continue;
        }

        const obj = materializeTuple(dataset, r);
        if (!matchesContact(he, hp, f.contactMode, obj)) continue;
        if (f.feedbackFilter && f.feedbackFilter !== 'all' && !matchesFeedbackFilter(obj, f.feedbackFilter)) continue;

        finalRows.push(obj);
        if (obj.website) websites++;
        if (he) with_email++;
        if (hp) with_phone++;
        if (he && hp) with_both++;
        if (obj.hasWhatsapp) with_whatsapp++;
        if (obj.isEfatura) with_efatura++;
      }

      populateDistricts(f.city, dataset.dists);
      const top = Array.from(distCounts.entries()).sort((a, b) => b[1] - a[1]);
      renderDistrictCounts(top, sectorTotal, f.district);
    } else {
      // Live Overpass or Nationwide Multi-Shard object records
      const sectorMatched = [];
      for (const r of (dataset.records || [])) {
        if (!dataset.isMultiTrShard && !r.sectorTagMatched && !matchesTerms(r.search || ` ${fold(r.name)} ${fold(r.category)} `, termList)) continue;
        if (f.naceCode) {
          const rNace = r.nace || { code: r.nace_code || '', title: r.nace_title || '' };
          if (!matchesNaceFilter(rNace, f.naceCode)) continue;
        }
        sectorMatched.push(r);
      }
      if (dataset.isMultiTrShard || f.city === '__all__' || f.city === '__all_country__') {
        const cityCounts = new Map();
        for (const r of sectorMatched) {
          const key = r.city || r.district;
          if (key) cityCounts.set(key, (cityCounts.get(key) || 0) + 1);
        }
        const sortedCities = Array.from(cityCounts.entries()).sort((a, b) => b[1] - a[1]);
        populateDistricts(f.cityDisplay || f.city, sortedCities.map(x => x[0]));
        renderDistrictCounts(sortedCities, sectorMatched.length, f.district);
      } else {
        renderDistrictStrip(sectorMatched, f.district);
      }
      for (const r of sectorMatched) {
        if (dFold && fold(r.district) !== dFold && fold(r.city) !== dFold && !fold(r.address).includes(dFold)) continue;
        const qBlob = r.quickBlob || fold(`${r.name} ${r.city} ${r.district} ${r.website} ${(r.emails || []).join(' ')} ${(r.phones || []).join(' ')} ${r.address}`);
        if (f.quick && !qBlob.includes(f.quick)) continue;
        const he = r.emails.length > 0;
        const hp = r.phones.length > 0;
        if (!matchesContact(he, hp, f.contactMode, r)) continue;
        if (f.feedbackFilter && f.feedbackFilter !== 'all' && !matchesFeedbackFilter(r, f.feedbackFilter)) continue;
        finalRows.push(r);
        if (r.website) websites++;
        if (he) with_email++;
        if (hp) with_phone++;
        if (he && hp) with_both++;
        if (r.hasWhatsapp) with_whatsapp++;
        if (r.isEfatura) with_efatura++;
      }
    }

    if (feedbackSortActive) {
      finalRows.sort(compareRowsByFeedback);
    }

    activeMode = 'cloud';
    activeRecords = finalRows;
    const slice = finalRows.slice(currentOffset, currentOffset + PAGE_SIZE);
    renderTableRows(slice, finalRows.length, {
      total: finalRows.length,
      websites,
      with_email,
      with_phone,
      with_both,
      with_whatsapp,
      with_efatura
    });

    const srcPill = dataset.sourceEngine || (dataset.isTupleShard || dataset.isMultiTrShard ? 'Bulut CDN' : 'Hazır');
    setStatus(
      `${f.cityDisplay || f.city} kataloğunda "${f.sector || 'Tüm Sektörler'}" için ${fmt(finalRows.length)} temiz firma listelendi (${fmt(with_whatsapp)} WhatsApp, ${fmt(with_phone)} telefonlu, ${fmt(with_email)} e-postalı).`,
      srcPill,
      false,
      null
    );
  }

  // Execute Search (Dual Engine — abortable sequence-guarded, resilient cloud fallback)
  async function executeSearch(allowRemoteFetch = false) {
    if (!hasStartedSearch && !allowRemoteFetch) {
      resetResultsView();
      return;
    }
    if (!allowRemoteFetch && searchInFlight) return;
    if (allowRemoteFetch && activeSearchAbort) {
      try { activeSearchAbort.abort(); } catch (err) { console.debug(err); }
    }

    const mySeq = ++activeSearchSeq;
    const searchCtrl = new AbortController();
    activeSearchAbort = searchCtrl;
    searchInFlight = true;
    const searchBtn = $('searchBtn');
    if (searchBtn) {
      searchBtn.disabled = true;
      searchBtn.textContent = 'Aranıyor…';
    }

    if (
      $('countrySelect').value === 'Türkiye' &&
      (!($('citySelect') && $('citySelect').value) ||
        (!['__all__', '__all_country__'].includes($('citySelect').value) && !TR_PROVINCES.includes($('citySelect').value)))
    ) {
      $('citySelect').value = '__all__';
    }
    const f = currentFilters();
    if (f.isEmptyCustom) {
      searchInFlight = false;
      if (searchBtn) {
        searchBtn.disabled = false;
        searchBtn.textContent = 'Firmaları Listele';
      }
      setStatus(
        'Özel şehir alanı boş bırakıldı. Lütfen şehir adını yazın (örn: Mannheim, Lyon) veya menüden "Tüm Şehirler" seçeneğini seçin.',
        'Şehir Gerekli',
        true,
        null
      );
      if ($('cityCustomInput')) $('cityCustomInput').focus();
      return;
    }
    const cityLabel = f.cityDisplay || f.city;
    if ($('exportSectorInput')) $('exportSectorInput').value = f.sector;
    if ($('exportCountrySelect') && $('exportCountrySelect').value !== f.country) {
      $('exportCountrySelect').value = f.country;
      populateCitiesForCountry(f.country, $('exportCitySelect'), $('exportCityCustomInput'), false, true);
    }
    if ($('exportCitySelect')) {
      const targetVal = (f.city === '__all__' || f.city === '__all_country__') ? '__all__' : f.city;
      if (Array.from($('exportCitySelect').options).some(o => o.value === targetVal)) {
        $('exportCitySelect').value = targetVal;
      }
    }
    const slug = slugify(f.city);

    const effectiveSector = f.sector || (f.naceCode ? naceToSectorHint(f.naceCode) : '');
    const searchLabel = f.naceCode
      ? `NACE ${normalizeNaceQuery(f.naceCode)}${f.sector ? ` · ${f.sector}` : ''}`
      : (f.sector || 'Tüm Sektörler');
    try {
      if (allowRemoteFetch) {
        hasStartedSearch = true;
        $('districtStrip').replaceChildren();
      }
      setStatus(
        `${cityLabel} kataloğunda "${searchLabel}" taranıyor…`,
        'Taranıyor',
        false,
        35
      );

      // 1. If local Turbo SQLite engine is connected
      if (turboConnected && !f.quick) {
        // International Global Engine (Overture S3 + Overpass + libphonenumber + SQLite)
        if (f.country !== 'Türkiye') {
          try {
            setStatus(
              `${cityLabel}, ${f.country} için küresel B2B veri kaynakları (Overture S3 + OSM) taranıyor…`,
              'Küresel Keşif',
              false,
              45
            );
            const gRes = await turboApi('industrial/global_search', {
              city: f.city,
              country: f.country,
              sector: effectiveSector,
              nace: f.naceCode || '',
              district: f.district,
              contact_mode: f.contactMode,
              offset: currentOffset,
              limit: PAGE_SIZE
            }, 45000, searchCtrl.signal);
            if (mySeq !== activeSearchSeq) return;
            if (gRes && Array.isArray(gRes.rows) && (gRes.total > 0 || !allowRemoteFetch)) {
              activeMode = 'turbo-db';
              turboPageData = gRes;
              renderTableRows(gRes.rows, gRes.total || 0, gRes);
              if (Array.isArray(gRes.districts) && gRes.districts.length) {
                populateDistricts(cityLabel, gRes.districts.map(d => d[0]));
                renderDistrictCounts(gRes.districts, gRes.total || 0, f.district);
              } else {
                $('districtStrip').replaceChildren();
              }
              setStatus(
                `${cityLabel} (${f.country}) kataloğunda "${searchLabel}" için ${fmt(gRes.total || 0)} uluslararası firma listelendi.`,
                'Küresel Pro Aktif',
                false,
                null
              );
              return;
            }
            if (allowRemoteFetch && effectiveSector) {
              const mappedOk = await runTab1LiveMapsSearch(f, effectiveSector, cityLabel, searchCtrl.signal, mySeq);
              if (mappedOk || mySeq !== activeSearchSeq) return;
            }
          } catch (globalErr) {
            if (searchCtrl.signal.aborted && mySeq !== activeSearchSeq) return;
            console.warn('Global turbo search fallback to live browser Overpass:', globalErr);
          }
        } else {
          const params = new URLSearchParams({
            sector: effectiveSector,
            nace: f.naceCode || '',
            region: f.region,
            district: f.district,
            contact_mode: f.contactMode,
            offset: String(currentOffset),
            limit: String(PAGE_SIZE)
          });
          let pData = null;
          let localOk = false;
          try {
            pData = await turboApi(`portfolio?${params}`, undefined, 45000, searchCtrl.signal);
            localOk = true;
          } catch (localErr) {
            if (searchCtrl.signal.aborted && mySeq !== activeSearchSeq) return;
            console.warn('Portfolio API fallback to Cloud CDN Shard:', localErr);
          }
          if (mySeq !== activeSearchSeq) return;

          if (localOk) {
            if (pData && pData.total > 0) {
              activeMode = 'turbo-db';
              turboPageData = pData;
              renderTableRows(pData.rows, pData.total, pData);
              setStatus(
                `${cityLabel} kataloğunda "${searchLabel}" için ${fmt(pData.total)} doğrulanmış firma listelendi.`,
                'Turbo Aktif',
                false,
                null
              );
              if (Array.isArray(pData.districts) && pData.districts.length) {
                populateDistricts(cityLabel, pData.districts.map(d => d[0]));
                renderDistrictCounts(pData.districts, pData.total, f.district);
              } else {
                $('districtStrip').replaceChildren();
              }
              return;
            }

            if (f.city === '__all__' || f.city === '__all_country__') {
              const multiTr = await loadNationwideTrCloudShards(effectiveSector);
              if (mySeq !== activeSearchSeq) return;
              filterShardRecords(multiTr);
              return;
            }

            if (allowRemoteFetch && effectiveSector) {
              const mappedOk = await runTab1LiveMapsSearch(f, effectiveSector, cityLabel, searchCtrl.signal, mySeq);
              if (mappedOk || mySeq !== activeSearchSeq) return;
            }

            if (!manifest.shards || !Object.keys(manifest.shards).length) {
              await ensureManifestLoaded(searchCtrl.signal);
              if (mySeq !== activeSearchSeq) return;
            }
            if (manifest.shards && manifest.shards[slug]) {
              const shard = await loadCdnShard(slug, searchCtrl.signal);
              if (mySeq !== activeSearchSeq) return;
              if (shard) {
                filterShardRecords(shard);
                return;
              }
            }

            renderTableRows([], 0, { total: 0, websites: 0, with_email: 0, with_phone: 0, with_both: 0 });
            setStatus('Arama kriterine uygun kayıt bulunamadı. Sektör adını veya filtreleri değiştirebilirsiniz.', 'Bilgi', false, null);
            return;
          }
        }
      }

      // 2. Cloud CDN Shard Mode (Nationwide 81 Provinces, Single TR Province, OR Pre-Sharded Global Country/Hub)
      if (f.country === 'Türkiye') {
        if (f.city === '__all__' || f.city === '__all_country__') {
          const multiTr = await loadNationwideTrCloudShards(effectiveSector);
          if (mySeq !== activeSearchSeq) return;
          filterShardRecords(multiTr);
          return;
        }
        if (!manifest.shards || !Object.keys(manifest.shards).length) {
          await ensureManifestLoaded(searchCtrl.signal);
          if (mySeq !== activeSearchSeq) return;
        }
        if (manifest.shards && manifest.shards[slug]) {
          const shard = await loadCdnShard(slug, searchCtrl.signal);
          if (mySeq !== activeSearchSeq) return;
          if (shard) {
            filterShardRecords(shard);
            return;
          }
        }
      } else {
        const intlShard = await loadCountryIntlCloudShards(f.country, f.city, effectiveSector);
        if (mySeq !== activeSearchSeq) return;
        if (intlShard && (intlShard.records.length >= 10 || (!effectiveSector && intlShard.records.length > 0))) {
          filterShardRecords(intlShard);
          return;
        }
        if (allowRemoteFetch || hasStartedSearch) {
          const liveDataset = await fetchLiveOverpassCity(f.city, f.country, effectiveSector);
          if (mySeq !== activeSearchSeq) return;
          if (intlShard && intlShard.records.length > 0) {
            const seenKeys = new Set(intlShard.records.map(r => `${fold(r.name)}:${fold(r.city)}`));
            const combined = [...intlShard.records];
            for (const lr of (liveDataset.records || [])) {
              const lk = `${fold(lr.name)}:${fold(lr.city)}`;
              if (!seenKeys.has(lk)) {
                seenKeys.add(lk);
                combined.push(lr);
              }
            }
            filterShardRecords({
              isMultiTrShard: true,
              city: liveDataset.city,
              region: liveDataset.region,
              records: combined
            });
          } else {
            filterShardRecords(liveDataset);
          }
          return;
        }
      }

      // 3. Live OpenStreetMap Overpass + Fastly OSM API v0.6 Discovery for ANY un-sharded city
      if (allowRemoteFetch || hasStartedSearch) {
        const liveDataset = await fetchLiveOverpassCity(f.city, f.country, effectiveSector);
        if (mySeq !== activeSearchSeq) return;
        filterShardRecords(liveDataset);
      } else {
        resetResultsView();
      }
    } catch (err) {
      if (mySeq !== activeSearchSeq) return;
      resetResultsView();
      setStatus(err.message || 'Arama sırasında bir hata oluştu.', 'Hata', true, null);
    } finally {
      if (mySeq === activeSearchSeq) {
        searchInFlight = false;
        activeSearchAbort = null;
        if (searchBtn) {
          searchBtn.disabled = false;
          searchBtn.textContent = 'Firmaları Listele';
        }
      }
    }
  }

  function computeRowsStats(rows) {
    let websites = 0, with_email = 0, with_phone = 0, with_both = 0, with_whatsapp = 0, with_efatura = 0;
    for (const r of rows) {
      const he = Array.isArray(r.emails) && r.emails.length > 0;
      const hp = Array.isArray(r.phones) && r.phones.length > 0;
      if (r.website) websites++;
      if (he) with_email++;
      if (hp) with_phone++;
      if (he && hp) with_both++;
      if (r.hasWhatsapp || r.whatsapp || r.whatsappUrl) with_whatsapp++;
      if (r.isEfatura || r.efatura) with_efatura++;
    }
    return { total: rows.length, websites, with_email, with_phone, with_both, with_whatsapp, with_efatura };
  }

  async function ensureResultsLoaded() {
    const curRows = activeMode === 'turbo-db'
      ? ((turboPageData && turboPageData.rows) || [])
      : activeRecords;
    if (!hasStartedSearch || !curRows.length) {
      await executeSearch(true);
    }
  }

  // Enrich Action (Auto-loads results if needed; live crawls visible websites in Turbo Mode; checks MX on emails + websites in Cloud Mode)
  async function handleEnrich() {
    await ensureResultsLoaded();
    const f = currentFilters();
    document.querySelectorAll('.summary-metrics [data-contact-filter]').forEach(btn => {
      btn.classList.toggle('is-active', btn.getAttribute('data-contact-filter') === f.contactMode);
    });
    const cityLabel = f.cityDisplay || f.city;

    if (turboConnected) {
      try {
        $('enrichBtn').disabled = true;
        setStatus(`${cityLabel} web siteleri canlı iletişim taramasına alındı…`, 'Hazırlanıyor', false, 20);
        const qRes = await turboApi('places/queue', {
          sector: f.sector || 'İşletme',
          region: f.region,
          district: f.district,
          limit: 5000,
          authorized: true
        }).catch(() => ({ added: 0 }));
        await turboApi('pause', { paused: false }).catch(() => {});

        // Immediately enrich visible rows that have a website so user sees live emails/MX right away
        const currentRows = activeMode === 'turbo-db'
          ? ((turboPageData && turboPageData.rows) || [])
          : activeRecords;
        const targets = currentRows.filter(r => r.website && (!r.emails || !r.emails.length)).slice(0, 10);
        let foundEmails = 0;
        if (targets.length) {
          let doneLive = 0;
          await Promise.allSettled(targets.map(async row => {
            try {
              const cr = await turboApi('industrial/crawl', { url: row.website }, 14000);
              if (cr && Array.isArray(cr.emails) && cr.emails.length) {
                row.emails = Array.from(new Set([...(row.emails || []), ...cr.emails]));
                foundEmails += cr.emails.length;
              }
              if (cr && Array.isArray(cr.phones) && cr.phones.length) {
                const e164s = cr.phones.map(p => (typeof p === 'string' ? p : p.e164)).filter(Boolean);
                row.phones = Array.from(new Set([...(row.phones || []), ...e164s]));
                if (!row.whatsapp && !row.whatsappUrl) {
                  const waHit = cr.phones.find(p => p && typeof p === 'object' && p.whatsapp_url);
                  if (waHit) row.whatsapp = waHit.whatsapp_url;
                }
              }
              if (cr && cr.domain_intel && cr.domain_intel.provider && cr.domain_intel.provider !== 'MX Yok') {
                row.tech = cr.domain_intel.provider;
              }
              if (cr && cr.v8_nace && cr.v8_nace.nace_code) {
                row.nace_code = cr.v8_nace.nace_code;
                row.nace_title = cr.v8_nace.nace_title || '';
              }
              if (cr && cr.v8_qualification && cr.v8_qualification.business_role) {
                row.v8_qualification = cr.v8_qualification;
                row.business_role = cr.v8_qualification.business_role;
              }
              if (cr && Array.isArray(cr.email_deliverability) && cr.email_deliverability.length) {
                if (!row.email_deliverability_map) row.email_deliverability_map = Object.create(null);
                for (const d of cr.email_deliverability) {
                  const dk = String(d.email || '').trim().toLowerCase();
                  if (dk) row.email_deliverability_map[dk] = d;
                }
              }
            } catch (err) { console.debug(err); }
            doneLive++;
            setStatus(
              `Canlı Web İletişim Taraması: ${doneLive}/${targets.length} site incelendi (${foundEmails} yeni kurumsal e-posta çıkarıldı)…`,
              'Canlı Tarama',
              false,
              Math.round((doneLive * 100) / targets.length)
            );
          }));
          if (activeMode === 'turbo-db' && turboPageData) {
            const st = computeRowsStats(turboPageData.rows);
            turboPageData.with_email = Math.max(turboPageData.with_email || 0, st.with_email);
            renderTableRows(turboPageData.rows, turboPageData.total || turboPageData.rows.length, turboPageData);
          } else {
            renderTableRows(activeRecords.slice(currentOffset, currentOffset + PAGE_SIZE), activeRecords.length, computeRowsStats(activeRecords));
          }
        }

        if (qRes && qRes.added > 0) {
          setStatus(
            `${fmt(qRes.added)} arka plan web sitesi kuyruğa alındı${foundEmails ? ` · Ekranda +${foundEmails} e-posta anında çıkarıldı` : ''}…`,
            'Taranıyor',
            false,
            45
          );
          startTurboLiveMonitor();
        } else {
          setStatus(
            targets.length
              ? `${targets.length} kurumsal web sitesi canlı tarandı: ${foundEmails} yeni e-posta ve posta altyapısı tabloya işlendi.`
              : `${cityLabel} listesindeki web sitelerinin iletişim taraması tamamlandı.`,
            'Tamamlandı',
            false,
            null
          );
        }
      } catch (err) {
        setStatus(err.message || 'Tarama hatası', 'Hata', true, null);
      } finally {
        $('enrichBtn').disabled = false;
      }
      return;
    }

    // Cloud Mode: Live DNS-over-HTTPS MX & Provider verification on BOTH email domains AND website domains
    const domainMap = new Map();
    for (const r of activeRecords) {
      for (const em of r.emails || []) {
        const d = (em.split('@')[1] || '').toLowerCase().trim();
        if (d) {
          if (!domainMap.has(d)) domainMap.set(d, []);
          domainMap.get(d).push(r);
        }
      }
      if (r.website) {
        try {
          const d = new URL(r.website).hostname.replace(/^www\./i, '').toLowerCase();
          if (d) {
            if (!domainMap.has(d)) domainMap.set(d, []);
            domainMap.get(d).push(r);
          }
        } catch (err) { console.debug(err); }
      }
    }
    const domList = Array.from(domainMap.keys()).slice(0, 120);
    if (!domList.length) {
      setStatus(
        'Mevcut listede doğrulanacak web sitesi veya kurumsal alan adı bulunamadı.',
        'Bilgi',
        false,
        null
      );
      return;
    }

    $('enrichBtn').disabled = true;
    let done = 0;
    let validMx = 0;
    try {
      const concurrency = 16;
      let cursor = 0;
      async function worker() {
        while (cursor < domList.length) {
          const dom = domList[cursor++];
          try {
            const r = await fetch(`https://dns.google/resolve?name=${encodeURIComponent(dom)}&type=MX`);
            const j = await r.json();
            const mxAns = (j.Status === 0 && Array.isArray(j.Answer)) ? j.Answer.filter(a => a.type === 15) : [];
            const hasMx = mxAns.length > 0;
            mxCache.set(dom, hasMx ? 'mx' : 'none');
            if (hasMx) {
              validMx++;
              const mxStr = mxAns.map(a => String(a.data || '').toLowerCase()).join(' ');
              let prov = 'Kurumsal MX Aktif';
              if (mxStr.includes('outlook') || mxStr.includes('protection.outlook')) prov = 'Microsoft 365';
              else if (mxStr.includes('google') || mxStr.includes('googlemail')) prov = 'Google Workspace';
              else if (mxStr.includes('ovh') || mxStr.includes('yandex') || mxStr.includes('proton')) prov = 'Kurumsal Mail (MX)';
              for (const rowObj of (domainMap.get(dom) || [])) {
                if (!rowObj.tech) rowObj.tech = prov;
              }
            }
          } catch {
            mxCache.set(dom, 'unknown');
          }
          done++;
          if (done % 10 === 0 || done === domList.length) {
            setStatus(
              `Kurumsal Web & DNS MX Taraması: ${fmt(done)} / ${fmt(domList.length)} domain (${fmt(validMx)} aktif posta sunucusu)…`,
              'DNS-over-HTTPS',
              false,
              Math.round((100 * done) / domList.length)
            );
          }
        }
      }
      await Promise.all(Array.from({ length: Math.min(concurrency, domList.length) }, () => worker()));
      renderTableRows(activeRecords.slice(currentOffset, currentOffset + PAGE_SIZE), activeRecords.length, computeRowsStats(activeRecords));
      setStatus(
        `${fmt(domList.length)} şirket alan adı tarandı: ${fmt(validMx)} aktif kurumsal posta sunucusu (MX / M365 / Google Workspace) doğrulandı.`,
        'Tarama Tamamlandı',
        false,
        null
      );
    } finally {
      $('enrichBtn').disabled = false;
    }
  }

  async function handleTogglePause() {
    const pauseBtn = $('enrichPauseBtn');
    const liveEl = $('enrichLiveStatus');
    if (!turboConnected) {
      if (liveEl) {
        liveEl.textContent = 'Durum: Bulut modunda anlık DNS-over-HTTPS taraması tek seferde tamamlanır; yerel 128-korutin kuyruk duraklatma masaüstü motorunda aktiftir.';
      }
      setStatus('Bulut modunda tarama anlık çalışır; arka plan kuyruk kontrolü yerel Turbo motorda aktiftir.', 'Bilgi', false, null);
      return;
    }
    if (pauseBtn) pauseBtn.disabled = true;
    try {
      const nextPaused = !turboIsPaused;
      const res = await turboApi('pause', { paused: nextPaused }, 5000);
      turboIsPaused = Boolean(res && res.paused);
      if (pauseBtn) {
        pauseBtn.textContent = turboIsPaused ? '▶ Devam Ettir' : '⏸ Duraklat';
      }
      if (liveEl) {
        liveEl.textContent = turboIsPaused
          ? 'Durum: ⏸ 128-Korutin arka plan web tarama kuyruğu duraklatıldı.'
          : 'Durum: ▶ 128-Korutin arka plan web tarama kuyruğu aktif çalışıyor.';
      }
      setStatus(
        turboIsPaused ? 'Arka plan web tarama kuyruğu duraklatıldı.' : 'Arka plan web tarama kuyruğu devam ettiriliyor.',
        turboIsPaused ? 'Duraklatıldı' : 'Aktif',
        false,
        null
      );
      if (!turboIsPaused) startTurboLiveMonitor();
    } catch (err) {
      setStatus('Kuyruk durumu güncellenemedi: ' + (err.message || err), 'Hata', true, null);
    } finally {
      if (pauseBtn) pauseBtn.disabled = false;
    }
  }

  function startTurboLiveMonitor() {
    if (turboPollTimer) clearInterval(turboPollTimer);
    turboPollTimer = setInterval(async () => {
      if (!turboConnected) {
        clearInterval(turboPollTimer);
        turboPollTimer = null;
        return;
      }
      try {
        const st = await turboApi('status');
        turboIsPaused = Boolean(st.paused);
        if ($('enrichPauseBtn')) {
          $('enrichPauseBtn').textContent = turboIsPaused ? '▶ Devam Ettir' : '⏸ Duraklat';
        }
        const c = st.counts || {};
        const queued = (c.queued || 0) + (c.running || 0);
        const finished = (c.done || 0) + (c.empty || 0) + (c.partial || 0) + (c.failed || 0);
        const total = queued + finished;
        if ($('enrichLiveStatus')) {
          $('enrichLiveStatus').textContent =
            `Durum: ${turboIsPaused ? '⏸ Duraklatıldı' : '⚡ Çalışıyor'} · Tamamlanan: ${fmt(finished)}/${fmt(total)} · E-posta: ${fmt(st.contacts || 0)} · Tel: ${fmt(st.phones || 0)}`;
        }
        await executeSearch(false);
        if (queued > 0 && total > 0 && !turboIsPaused) {
          const pct = Math.round((100 * finished) / total);
          setStatus(
            `Canlı 128-Korutin Tarama: ${fmt(finished)} / ${fmt(total)} site tamamlandı · Bulunan E-posta: ${fmt(st.contacts)} · Tel: ${fmt(st.phones)}`,
            `%${pct} Taranıyor`,
            false,
            pct
          );
        } else {
          clearInterval(turboPollTimer);
          turboPollTimer = null;
          if (!turboIsPaused) {
            setStatus(
              `Web taraması tamamlandı! Toplam ${fmt(st.contacts)} kurumsal e-posta ve ${fmt(st.phones)} telefon kaydı hazır.`,
              'Tamamlandı',
              false,
              null
            );
          }
        }
      } catch {
        clearInterval(turboPollTimer);
        turboPollTimer = null;
      }
    }, 2500);
  }

  function syncExportInputsToSearch() {
    if (activeWorkspace !== 'export') return false;
    const prevF = currentFilters();
    const expSec = $('exportSectorInput');
    const expCountry = $('exportCountrySelect');
    const expCity = $('exportCitySelect');
    const expCustom = $('exportCityCustomInput');
    if (expSec && $('sectorInput')) {
      $('sectorInput').value = expSec.value.trim();
    }
    if (expCountry && $('countrySelect')) {
      $('countrySelect').value = expCountry.value || 'Türkiye';
      populateCitiesForCountry($('countrySelect').value, $('citySelect'), $('cityCustomInput'), false, true);
    }
    if (expCity && $('citySelect')) {
      const targetCity = expCity.value === '__all_country__' ? '__all__' : (expCity.value || '__all__');
      $('citySelect').value = targetCity;
      if ($('cityCustomInput')) {
        $('cityCustomInput').hidden = (targetCity !== '__custom__');
        if (expCustom && targetCity === '__custom__') {
          $('cityCustomInput').value = expCustom.value.trim();
        }
      }
    }
    const nextF = currentFilters();
    return (prevF.country !== nextF.country || prevF.city !== nextF.city || prevF.sector !== nextF.sector);
  }

  // Excel (.xlsx) Export
  async function handleExportXlsx() {
    const filtersChanged = syncExportInputsToSearch();
    const btn = $('exportXlsxBtn');
    const wsBtn = $('exportWorkspaceXlsxBtn');
    if (btn) btn.disabled = true;
    if (wsBtn) wsBtn.disabled = true;

    try {
      const preF = currentFilters();
      // Auto-load portfolio if user clicked Export directly from View 02 or selected a foreign country not yet ingested into SQLite
      if (
        filtersChanged ||
        (!activeRecords.length && (!turboConnected || activeMode !== 'turbo-db')) ||
        (turboConnected && preF.country !== 'Türkiye' && (!turboPageData || !turboPageData.total))
      ) {
        await executeSearch(true);
      }

      const f = currentFilters();
      const locSlug = slugify(f.city === '__all__' ? `tum-${f.country}` : f.city);
      const fileSlug = `${locSlug}-${slugify(f.sector || 'firmalar')}.xlsx`;

      // If connected to Turbo SQLite and no client-only quick filter is active, use server streaming XLSX
      if (turboConnected && !f.quick) {
        setStatus('Tek sayfa "Firmalar" Excel (.xlsx) dosyası hazırlanıyor…', 'Excel Üretimi', false, 60);
        const params = new URLSearchParams({
          sector: f.sector,
          region: f.region,
          district: f.district,
          contact_mode: f.contactMode
        });
        try {
          const res = await authedLocalFetch(`${LOCAL_API}/api/export.xlsx?${params}`);
          if (res.ok) {
            const blob = await res.blob();
            triggerDownload(blob, fileSlug);
            setStatus(`Excel (.xlsx) indirildi: ${fileSlug}`, 'İndirildi', false, null);
            return;
          }
        } catch {
          // Fallback to browser OOXML engine below
          if (!activeRecords.length) {
            turboConnected = false;
            await executeSearch(true);
          }
        }
      }

      // Pure-JS Browser OOXML Generator (works anywhere on Cloud/Web!)
      if (!activeRecords.length) {
        throw new Error('Seçilen kriterlere uygun dışa aktarılacak firma bulunamadı.');
      }
      for (const r of activeRecords) {
        const qFb = evaluateFirmQuality(r);
        r.quality_score = qFb.score;
        r.feedback_label = qFb.exportLabel;
      }
      setStatus(`${fmt(activeRecords.length)} firma tek sayfa Excel (.xlsx) olarak paketleniyor…`, 'Tarayıcı XLSX', false, 65);
      const blob = await window.XlsxEngine.generateFirmalarXlsx(activeRecords);
      triggerDownload(blob, fileSlug);
      setStatus(`${fmt(activeRecords.length)} firmalık Excel (.xlsx) dosyası indirildi: ${fileSlug}`, 'İndirildi', false, null);
    } catch (err) {
      setStatus(err.message || 'Excel oluşturulamadı', 'Hata', true, null);
    } finally {
      if (btn) btn.disabled = false;
      if (wsBtn) wsBtn.disabled = false;
    }
  }

  // CSV Export (Full Dataset Server Streaming in Turbo Mode + Formula-Safe Client Export in Cloud Mode)
  async function handleExportCsv() {
    const filtersChanged = syncExportInputsToSearch();
    const preF = currentFilters();
    if (
      filtersChanged ||
      (!activeRecords.length && (!turboConnected || activeMode !== 'turbo-db')) ||
      (turboConnected && preF.country !== 'Türkiye' && (!turboPageData || !turboPageData.total))
    ) {
      await executeSearch(true);
    }
    const f = currentFilters();
    const locSlug = slugify(f.city === '__all__' ? `tum-${f.country}` : f.city);
    const fileSlug = `${locSlug}-${slugify(f.sector || 'firmalar')}.csv`;

    if (turboConnected && !f.quick) {
      const params = new URLSearchParams({
        sector: f.sector,
        region: f.region,
        district: f.district,
        contact_mode: f.contactMode
      });
      try {
        setStatus('Tüm eşleşen firmalar CSV olarak hazırlanıyor…', 'CSV Üretimi', false, 55);
        const res = await authedLocalFetch(`${LOCAL_API}/api/portfolio.csv?${params}`);
        if (res.ok) {
          const blob = await res.blob();
          triggerDownload(blob, fileSlug);
          const totalHint = (turboPageData && turboPageData.total) ? `${fmt(turboPageData.total)} firmalık ` : '';
          setStatus(`${totalHint}CSV dosyası indirildi: ${fileSlug}`, 'İndirildi', false, null);
          return;
        }
      } catch {
        // Fall through to client CSV export if local service drops
      }
    }

    const rowsToExport = activeRecords.length
      ? activeRecords
      : (turboPageData && Array.isArray(turboPageData.rows) ? turboPageData.rows : []);

    if (!rowsToExport.length) {
      setStatus('Seçilen kriterlere uygun CSV kaydı bulunamadı.', 'Uyarı', true, null);
      return;
    }

    const safeCsv = val => {
      let s = String(val == null ? '' : val);
      if (/^[=+\-@]/.test(s.trimStart())) s = "'" + s;
      return `"${s.replace(/"/g, '""')}"`;
    };

    const headers = [
      'Firma adı',
      'Sektör',
      'NACE Kodu',
      'NACE Faaliyet Tanımı',
      'Kurumsal Düzey',
      'Mail / Altyapı',
      'WhatsApp Linki',
      'İl',
      'İlçe',
      'E-postalar',
      'Telefonlar',
      'Web sitesi',
      'Adres',
      'Kalite Skoru',
      'Kalite Feedback'
    ];
    const lines = [headers.map(safeCsv).join(',')];
    for (const r of rowsToExport) {
      const fb = evaluateFirmQuality(r);
      lines.push([
        r.name,
        r.category,
        (r.nace && r.nace.code) || r.nace_code || '',
        (r.nace && r.nace.title) || r.nace_title || '',
        r.isEfatura || r.efatura ? 'e-Fatura Mükellefi' : 'Standart',
        r.tech || (r.isEnterpriseMail ? 'Kurumsal Mail' : 'Standart'),
        r.whatsappUrl || r.whatsapp || '',
        r.city,
        r.district,
        (r.emails || []).join('; '),
        (r.phones || []).join('; '),
        r.website,
        r.address,
        String(fb.score),
        fb.exportLabel
      ].map(safeCsv).join(','));
    }
    const blob = new Blob(['\uFEFF' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
    triggerDownload(blob, fileSlug);
    setStatus(`${fmt(rowsToExport.length)} kayıt CSV olarak indirildi.`, 'İndirildi', false, null);
  }

  function triggerDownload(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = el('a');
    a.href = url;
    a.download = filename;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
  }

  async function handleV8ExportDownload(isBundle) {
    if (!turboConnected) {
      setStatus(
        'Taşınabilir CRM (.html) ve 4\'lü Veri Bankası Paketi (.zip) indirmesi yerel masaüstü V8 servisinde (127.0.0.1:8765) çalışır.',
        'Yerel Motor Gerekli',
        true,
        null
      );
      return;
    }
    const f = currentFilters();
    const params = new URLSearchParams({
      sector: f.sector || '',
      region: f.region || '',
      city: f.city === '__all__' ? '' : (f.cityDisplay || f.city || ''),
      quota: '1000',
      title: `${f.city === '__all__' ? 'Türkiye Geneli' : (f.cityDisplay || f.city)} · ${f.sector || 'Tüm Sektörler'}`
    });
    const path = isBundle ? `export.bundle?${params}` : `v8/export-crm.html?${params}`;
    const fname = isBundle ? 'veri_bankasi_paket.zip' : 'Satis_Takip_CRM.html';
    setStatus(isBundle ? '4\'lü Veri Bankası Paketi (.zip) hazırlanıyor…' : 'Tek Dosya Satış Takip CRM (.html) hazırlanıyor…', 'V8 Paket', false, 60);
    try {
      const res = await authedLocalFetch(`${LOCAL_API}/api/${path}`);
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.error || `HTTP ${res.status}`);
      }
      const blob = await res.blob();
      triggerDownload(blob, fname);
      setStatus(`İndirme tamamlandı: ${fname}`, 'Tamamlandı', false, null);
    } catch (err) {
      setStatus(`İndirme hatası: ${err.message || err}`, 'Hata', true, null);
    }
  }

  async function handleSmtpBatchVerify() {
    await ensureResultsLoaded();
    const rows = activeMode === 'turbo-db'
      ? ((turboPageData && Array.isArray(turboPageData.rows)) ? turboPageData.rows : [])
      : activeRecords.slice(currentOffset, currentOffset + PAGE_SIZE);
    const emailSet = new Set();
    for (const r of rows) {
      for (const em of (r.emails || [])) {
        const clean = String(em || '').trim().toLowerCase();
        if (clean.includes('@')) emailSet.add(clean);
        if (emailSet.size >= 80) break;
      }
      if (emailSet.size >= 80) break;
    }
    const emails = Array.from(emailSet);
    if (!emails.length) {
      setStatus('Sayfadaki firmalarda doğrulanacak e-posta adresi bulunamadı.', 'Bilgi', false, null);
      return;
    }
    if (!turboConnected) {
      setStatus('Canlı AfterShip Go SMTP doğrulaması için yerel servis (127.0.0.1:8765) gereklidir; DNS-over-HTTPS MX kontrolü başlatılıyor…', 'Bulut MX', false, 30);
      await handleEnrich();
      return;
    }
    const btn = $('verifySmtpBatchBtn');
    if (btn) btn.disabled = true;
    setStatus(`${fmt(emails.length)} e-posta adresi AfterShip Go SMTP/MX yan servisiyle doğrulanıyor…`, 'AfterShip SMTP', false, 55);
    try {
      const res = await turboApi('industrial/verify_email', { emails }, 35000);
      const mapByEmail = Object.create(null);
      let delivCnt = 0;
      let badCnt = 0;
      for (const item of (res.results || [])) {
        const k = String(item.normalized_email || item.email || '').toLowerCase();
        if (!k) continue;
        mapByEmail[k] = item;
        if (item.smtp_status === 'deliverable') delivCnt++;
        else if (item.smtp_status === 'undeliverable') badCnt++;
      }
      for (const r of rows) {
        if (!r.email_deliverability_map) r.email_deliverability_map = Object.create(null);
        for (const em of (r.emails || [])) {
          const kl = String(em || '').trim().toLowerCase();
          if (mapByEmail[kl]) r.email_deliverability_map[kl] = mapByEmail[kl];
        }
      }
      if (activeMode === 'turbo-db' && turboPageData) {
        renderTableRows(turboPageData.rows, turboPageData.total || turboPageData.rows.length, turboPageData);
      } else {
        renderTableRows(activeRecords.slice(currentOffset, currentOffset + PAGE_SIZE), activeRecords.length, computeRowsStats(activeRecords));
      }
      setStatus(
        `${res.engine_used || 'aftership-go-mit'}: ${fmt(emails.length)} e-posta doğrulandı (${fmt(delivCnt)} teslim edilebilir, ${fmt(badCnt)} geçersiz MX).`,
        'SMTP Doğrulandı',
        false,
        null
      );
    } catch (err) {
      setStatus(`SMTP doğrulama hatası: ${err.message || err}`, 'Hata', true, null);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function handlePdfExtract() {
    const fileInput = $('pdfExtractFileInput');
    const urlInput = $('pdfExtractUrlInput');
    const box = $('pdfExtractResultBox');
    const btn = $('pdfExtractBtn');
    if (!box || !btn) return;
    if (!turboConnected) {
      box.hidden = false;
      box.replaceChildren(el('div', 'IBM Docling 2 PDF okuyucu yalnızca yerel masaüstü V8 servisi (127.0.0.1:8765) bağlıyken çalışır.', 'text-muted'));
      return;
    }
    const file = fileInput && fileInput.files && fileInput.files[0];
    const urlVal = urlInput ? urlInput.value.trim() : '';
    if (!file && !urlVal) {
      alert('Lütfen bir .pdf dosyası seçin veya kurumsal .pdf URL adresi girin.');
      return;
    }
    btn.disabled = true;
    btn.textContent = 'Docling PDF İşleniyor…';
    box.hidden = false;
    box.replaceChildren(el('div', 'IBM Docling 2 düzen ve OCR ayrıştırması yapılıyor…', 'text-muted'));
    try {
      let payload;
      if (file) {
        if (file.size > 10_000_000) throw new Error('PDF dosyası 10 MB sınırını aşıyor.');
        const dataUrl = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result || ''));
          reader.onerror = () => reject(new Error('PDF dosyası okunamadı'));
          reader.readAsDataURL(file);
        });
        payload = { file_b64: dataUrl, filename: file.name };
      } else {
        payload = { url: urlVal };
      }
      const res = await turboApi('industrial/pdf_extract', payload, 45000);
      box.replaceChildren();
      box.append(el('div', `✓ ${res.source || 'PDF'} (${res.engine_used || 'docling-2'}) — ${res.markdown_length || 0} karakter`, 'firm-name'));
      const emRow = el('div', `E-postalar (${(res.emails || []).length}): ${(res.emails || []).join(', ') || 'Bulunamadı'}`, 'contact-item');
      emRow.style.marginTop = '6px';
      const phRow = el('div', `Telefonlar (${(res.phones || []).length}): ${(res.phones || []).join(', ') || 'Bulunamadı'}`, 'contact-item');
      phRow.style.marginTop = '4px';
      const vknRow = el('div', `Doğrulanmış VKN (${(res.verified_vkns || []).length}): ${(res.verified_vkns || []).join(', ') || 'Bulunamadı'}`, 'contact-item');
      vknRow.style.marginTop = '4px';
      box.append(emRow, phRow, vknRow);
      if (res.markdown_preview) {
        const pre = el('p', res.markdown_preview.slice(0, 500) + (res.markdown_preview.length > 500 ? '…' : ''), 'text-muted');
        pre.style.marginTop = '8px';
        pre.style.fontSize = '12.5px';
        box.append(pre);
      }
    } catch (err) {
      box.replaceChildren(el('div', `⚠ PDF analiz hatası: ${err.message || err}`, 'text-muted'));
    } finally {
      btn.disabled = false;
      btn.textContent = '📄 PDF Analiz Et';
    }
  }

  async function handleNaceClassify() {
    const nameEl = $('naceClassifyNameInput');
    const sumEl = $('naceClassifySummaryInput');
    const box = $('naceClassifyResultBox');
    const btn = $('naceClassifyBtn');
    if (!box || !btn) return;
    const name = nameEl ? nameEl.value.trim() : '';
    const summary = sumEl ? sumEl.value.trim() : '';
    if (!name && !summary) {
      alert('Lütfen firma ünvanı veya faaliyet özeti girin.');
      return;
    }
    if (!turboConnected) {
      const localNace = resolveNaceClient(summary, name);
      box.hidden = false;
      box.replaceChildren(
        el('div', `Bulut Kural Yedeği: NACE ${localNace.code || '—'} — ${localNace.title || 'Eşleşme Yok'}`, 'firm-name'),
        el('div', 'Not: FastEmbed ONNX + Model2Vec + Apple Silicon Qwen2.5-7B MLX için yerel masaüstü V8 servisi gereklidir.', 'text-muted')
      );
      return;
    }
    btn.disabled = true;
    btn.textContent = 'MLX + FastEmbed Analiz Ediyor…';
    box.hidden = false;
    box.replaceChildren(el('div', 'Semantik NACE vektör araması ve Apple Silicon MLX çıkarımı çalıştırılıyor…', 'text-muted'));
    try {
      const res = await turboApi('industrial/classify_nace', { name, summary, use_llm: true }, 35000);
      const n = res.nace || {};
      const q = res.qualification || {};
      box.replaceChildren();
      box.append(el('div', `✓ NACE ${n.nace_code || '00.00'} — ${n.nace_title || ''} (Benzerlik: %${Math.round(Number(n.similarity || 0) * 100)} · ${n.engine || 'fastembed'})`, 'firm-name'));
      const qualLine = el(
        'div',
        `Kurumsal Rol: ${q.business_role || 'Belirsiz'} · İhracat: ${q.export_active ? 'Aktif' : 'Belirtilmemiş'} · Sertifikalar: ${(q.certifications || []).join(', ') || 'Yok'} (${q.engine_used || 'rules'})`,
        'contact-item'
      );
      qualLine.style.marginTop = '6px';
      box.append(qualLine);
      if (Array.isArray(n.top_matches) && n.top_matches.length > 1) {
        const alts = n.top_matches.slice(1).map(m => `${m.nace_code} (${Math.round(Number(m.similarity || 0) * 100)}%)`).join(' · ');
        const altLine = el('div', `Diğer NACE Adayları: ${alts}`, 'text-muted');
        altLine.style.marginTop = '4px';
        box.append(altLine);
      }
    } catch (err) {
      box.replaceChildren(el('div', `⚠ Sınıflandırma hatası: ${err.message || err}`, 'text-muted'));
    } finally {
      btn.disabled = false;
      btn.textContent = '🧠 Sınıflandır (MLX + NACE)';
    }
  }

  function collapseClusteredRecords(records) {
    const groups = new Map();
    let seq = 1;
    for (const r of records) {
      let cid = r.cluster_id;
      if (cid == null || cid === '') {
        let dom = '';
        if (r.website) {
          try { dom = new URL(r.website).hostname.replace(/^www\./i, '').toLowerCase(); } catch (err) { console.debug(err); }
        }
        const brand = fold(r.name || '')
          .replace(/\b(?:sarl|sas|sa|sasu|eurl|gmbh|ag|kg|ltd|inc|llc|spa|srl|bv|nv|as|sti|san|tic|paris|france|turkiye)\b/g, '')
          .trim();
        const ph0 = (r.phones && r.phones[0]) || '';
        cid = dom ? `dom:${dom}` : (ph0 ? `ph:${ph0}` : (brand ? `br:${brand}` : `row:${seq++}`));
      }
      if (!groups.has(cid)) {
        groups.set(cid, Object.assign({}, r, {
          cluster_id: groups.size + 1,
          merged_count: 1,
          emails: [...(r.emails || [])],
          phones: [...(r.phones || [])]
        }));
      } else {
        const master = groups.get(cid);
        master.merged_count += 1;
        for (const em of (r.emails || [])) {
          if (!master.emails.includes(em)) master.emails.push(em);
        }
        for (const ph of (r.phones || [])) {
          if (!master.phones.includes(ph)) master.phones.push(ph);
        }
        if (!master.website && r.website) master.website = r.website;
        if (!master.whatsapp && (r.whatsapp || r.whatsappUrl)) {
          master.whatsapp = r.whatsapp || r.whatsappUrl;
          master.hasWhatsapp = true;
        }
        if (!master.tech && r.tech) master.tech = r.tech;
      }
    }
    return Array.from(groups.values());
  }

  async function loadCandidatePoolForEngine(maxRows = 1000) {
    if (activeMode !== 'turbo-db') {
      return activeRecords.slice(0, maxRows);
    }
    const pageRows = (turboPageData && Array.isArray(turboPageData.rows)) ? turboPageData.rows : [];
    const totalAvailable = (turboPageData && Number(turboPageData.total)) || pageRows.length;
    if (!turboConnected || totalAvailable <= pageRows.length) {
      return pageRows;
    }
    const f = currentFilters();
    try {
      const params = new URLSearchParams({
        sector: f.sector,
        region: f.region,
        district: f.district,
        contact_mode: f.contactMode,
        q: f.quick,
        offset: '0',
        limit: String(Math.min(1000, maxRows))
      });
      const data = await turboApi(`portfolio?${params}`, undefined, 15000);
      if (data && Array.isArray(data.rows) && data.rows.length) {
        return data.rows;
      }
    } catch {
      // Fall back to currently loaded page rows if full pool fetch fails
    }
    return pageRows;
  }

  // Splink 5.0 Probabilistic Entity Clustering on DuckDB (with explicit fallback disclosure)
  async function handleSplinkDedup() {
    await ensureResultsLoaded();
    const currentRows = await loadCandidatePoolForEngine(1000);
    if (!currentRows || !currentRows.length) {
      setStatus('Tekilleştirilecek firma kaydı bulunamadı.', 'Bilgi', false, null);
      return;
    }

    const btn = $('splinkDedupBtn');
    if (btn) btn.disabled = true;
    const beforeCount = currentRows.length;
    setStatus('Splink 5.0 ile çoklu şubeler ve mükerrer firma kayıtları birleştiriliyor…', 'AI Tekilleştirme', false, 55);
    try {
      let clustered = null;
      let engineUsed = '';
      if (turboConnected && currentRows.length >= 2) {
        try {
          const res = await turboApi('industrial/dedup', { records: currentRows }, 20000);
          if (res && Array.isArray(res.records) && res.records.length) {
            clustered = res.records;
            engineUsed = res.fallback_used
              ? 'Deterministik Yedek Birleştirici (Splink Yedeği)'
              : 'Splink 5.0 (DuckDB)';
          }
        } catch (e) {
          console.warn('Splink local fallback to client entity resolution:', e);
        }
      }
      if (!clustered) {
        engineUsed = 'İstemci Varlık Birleştirici (Bulut Yedeği)';
        clustered = currentRows.map(r => Object.assign({}, r));
      }

      const mergedList = collapseClusteredRecords(clustered);
      const collapsedBranches = Math.max(0, beforeCount - mergedList.length);

      activeMode = 'cloud';
      activeRecords = mergedList;
      currentOffset = 0;
      renderTableRows(mergedList.slice(0, PAGE_SIZE), mergedList.length, computeRowsStats(mergedList));
      setStatus(
        `${engineUsed}: ${fmt(beforeCount)} kayıt incelendi → ${fmt(mergedList.length)} tekil ana işletme kaldı (${fmt(collapsedBranches)} mükerrer şube birleştirildi).`,
        'Tekilleştirildi',
        false,
        null
      );
    } catch (err) {
      setStatus('Tekilleştirme sırasında hata: ' + (err.message || err), 'Hata', true, null);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  // RapidFuzz C++ SIMD WRatio Ranking (with explicit fallback disclosure in Cloud Mode)
  async function handleRapidFuzzRank() {
    await ensureResultsLoaded();
    const f = currentFilters();
    const queryStr = ($('quickSearchInput').value || f.sector || f.cityDisplay || f.city || 'Firma').trim();
    const currentRows = await loadCandidatePoolForEngine(1000);
    if (!currentRows || !currentRows.length) {
      setStatus('Sıralanacak firma kaydı bulunamadı.', 'Bilgi', false, null);
      return;
    }

    const btn = $('rapidFuzzBtn');
    if (btn) btn.disabled = true;
    try {
      if (turboConnected && currentRows.length >= 2) {
        try {
          setStatus(`RapidFuzz C++ SIMD (WRatio) ile "${queryStr}" benzerlik sıralaması yapılıyor…`, 'RapidFuzz C++', false, 50);
          const res = await turboApi('industrial/fuzzy_match', {
            records: currentRows,
            query: queryStr,
            limit: Math.min(1000, currentRows.length),
            score_cutoff: 0
          }, 15000);
          if (res && Array.isArray(res.records) && res.records.length) {
            activeMode = 'cloud';
            activeRecords = res.records;
            currentOffset = 0;
            renderTableRows(activeRecords.slice(0, PAGE_SIZE), activeRecords.length, computeRowsStats(activeRecords));
            setStatus(`RapidFuzz C++ SIMD ile ${fmt(res.records.length)} firma "${queryStr}" ilgisine göre (% uyum puanıyla) sıralandı.`, 'RapidFuzz C++', false, null);
            return;
          }
        } catch (err) {
          console.warn('RapidFuzz fallback:', err);
        }
      }

      // Pure-JS token + alias similarity fallback for Cloud Mode (explicitly labeled as fallback)
      const expandedTerms = expandSectorTerms(queryStr);
      const qFold = fold(queryStr);
      const qTokens = qFold.split(' ').filter(Boolean);
      const scored = currentRows.map(r => {
        const nameF = fold(r.name || '');
        const hay = fold(`${r.name || ''} ${r.category || ''} ${r.district || ''}`);
        let score = hay.includes(qFold) ? 90 : (matchesTerms(` ${hay} `, expandedTerms) ? 82 : 52);
        for (const t of qTokens) {
          if (nameF.startsWith(t)) score += 8;
          else if (nameF.includes(t)) score += 5;
        }
        if (r.website) score += 2;
        if (r.emails && r.emails.length) score += 2;
        return Object.assign({}, r, { fuzzy_score: Math.min(100, score) });
      }).sort((a, b) => b.fuzzy_score - a.fuzzy_score);

      activeMode = 'cloud';
      activeRecords = scored;
      currentOffset = 0;
      renderTableRows(scored.slice(0, PAGE_SIZE), scored.length, computeRowsStats(scored));
      setStatus(`Tarayıcı Benzerlik Yedeği (RapidFuzz Kapalı): ${fmt(scored.length)} firma "${queryStr}" ilgisine göre sıralandı.`, 'Bulut Yedeği', false, null);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  // Single URL Live Corporate Intelligence (curl_cffi + Lexbor + Trafilatura + MX/SPF/DMARC)
  async function handleSingleCrawl() {
    const input = $('singleCrawlUrlInput');
    const box = $('singleCrawlResultBox');
    const btn = $('singleCrawlBtn');
    if (!input || !box || !btn) return;
    const raw = input.value.trim();
    if (!raw) {
      alert('Lütfen bir şirket web sitesi veya alan adı girin (Örn: arcelik.com.tr).');
      return;
    }

    btn.disabled = true;
    btn.textContent = 'Analiz Ediliyor…';
    box.hidden = false;
    box.replaceChildren(el('div', 'Kurumsal web sayfası ve DNS MX/SPF/DMARC kayıtları inceleniyor…', 'text-muted'));

    try {
      if (turboConnected || cloudApiConnected) {
        const res = turboConnected
          ? await turboApi('industrial/crawl', { url: raw, use_llm: true, tech_probe: true }, 40000)
          : await fetch('/api/cloud/crawl', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ url: raw })
            }).then(async r => {
              const j = await r.json().catch(() => ({}));
              if (!r.ok) throw new Error(j.error || `HTTP ${r.status}`);
              return j;
            });
        box.replaceChildren();
        const domInfo = res.domain_intel || {};

        if (res.success === false) {
          const reason = res.error || res.blocked_reason || 'Sayfa yanıt vermedi veya erişim engellendi';
          const failHead = el('div', `⚠ ${res.url || raw} — Web Sayfası Taranamadı (${reason})`, 'firm-name');
          const dnsLine = el(
            'div',
            `DNS Durumu: ${domInfo.provider || 'Bilinmiyor'} · MX: ${domInfo.has_mx ? 'Aktif' : 'Yok'} · SPF: ${(domInfo.spf || domInfo.has_spf) ? 'Var' : 'Yok'} · DMARC: ${domInfo.has_dmarc ? 'Var' : 'Yok'}`,
            'text-muted'
          );
          dnsLine.style.marginTop = '6px';
          const noteLine = el(
            'div',
            'Sayfa içeriği çekilemediği için VKN/MERSİS, e-posta ve telefon alanları doğrulanmamış olarak bırakıldı (sahte "bulunamadı" üretilmedi).',
            'text-muted'
          );
          noteLine.style.marginTop = '4px';
          noteLine.style.fontSize = '12.5px';
          box.append(failHead, dnsLine, noteLine);
          return;
        }

        const head = el('div', `✓ ${res.title || res.url || raw} (${res.engine_used || res.tier_used || 'http2'})`, 'firm-name');
        const corpIds = res.corporate_identifiers || res.corporate_ids || {};
        const execs = Array.isArray(res.decision_makers) ? res.decision_makers : [];
        const pat = res.email_pattern || {};

        const grid = el('div', null, 'intel-grid');
        const b1 = el('div', null, 'intel-box');
        b1.append(
          el('small', 'DNS & Posta Altyapısı'),
          el('div', `${domInfo.provider || 'Bilinmiyor'} · MX: ${domInfo.has_mx ? 'Aktif' : 'Yok'} · SPF: ${(domInfo.spf || domInfo.has_spf) ? 'Var' : 'Yok'} · DMARC: ${domInfo.has_dmarc ? 'Var' : 'Yok'}`)
        );

        const b2 = el('div', null, 'intel-box');
        const vkns = Array.isArray(corpIds.all_vkns) && corpIds.all_vkns.length ? corpIds.all_vkns : (corpIds.vkn ? [corpIds.vkn] : []);
        const vknText = vkns.length ? `VKN: ${vkns.join(', ')} (GİB Doğrulamalı)` : 'VKN: Sayfa Metninde Yer Almıyor';
        const mersisText = corpIds.mersis ? ` · MERSİS: ${corpIds.mersis}` : '';
        const kepText = (corpIds.kep_addresses && corpIds.kep_addresses.length) ? ` · KEP: ${corpIds.kep_addresses.join(', ')}` : '';
        const vatList = corpIds.international_reg_ids || corpIds.vat_numbers || [];
        const vatText = vatList.length ? ` · VAT/HRB: ${vatList.join(', ')}` : '';
        b2.append(el('small', 'Resmi Sicil & Vergi İstihbaratı'), el('div', vknText + mersisText + kepText + vatText));

        const b3 = el('div', null, 'intel-box');
        const execText = execs.length
          ? execs.map(x => `${x.name} (${x.role})`).join(' · ')
          : 'Açık Künye/JSON-LD Yetkilisi Bulunamadı';
        const patText = pat.pattern ? ` · Format: ${pat.pattern}` : '';
        b3.append(el('small', 'Karar Vericiler & E-posta Kalıbı'), el('div', execText + patText));

        grid.append(b1, b2, b3);

        const v8n = res.v8_nace || {};
        const v8q = res.v8_qualification || {};
        const tp = res.tech_probe || {};
        const delivArr = Array.isArray(res.email_deliverability) ? res.email_deliverability : [];
        if (v8n.nace_code || v8q.business_role || tp.http || delivArr.length) {
          const b4 = el('div', null, 'intel-box');
          const certsTxt = Array.isArray(v8q.certifications) && v8q.certifications.length ? ` · Belgeler: ${v8q.certifications.join(', ')}` : '';
          b4.append(
            el('small', `Semantik NACE & B2B Rol (${v8q.engine_used || 'V8'})`),
            el('div', `NACE ${v8n.nace_code || '—'}: ${v8n.nace_title || ''} · Rol: ${v8q.business_role || 'Belirsiz'}${v8q.export_active ? ' · İhracatçı' : ''}${certsTxt}`)
          );
          grid.append(b4);

          if (tp.http || tp.dns) {
            const b5 = el('div', null, 'intel-box');
            const techs = (tp.http && Array.isArray(tp.http.technologies) && tp.http.technologies.length)
              ? tp.http.technologies.join(', ')
              : 'Tespit edilmedi';
            const ips = (tp.dns && Array.isArray(tp.dns.a) && tp.dns.a.length) ? tp.dns.a.slice(0, 3).join(', ') : '—';
            b5.append(
              el('small', 'ProjectDiscovery Go Teknoloji Yığını (httpx/dnsx)'),
              el('div', `Teknoloji: ${techs} · A Kaydı: ${ips}`)
            );
            grid.append(b5);
          }

          if (delivArr.length) {
            const b6 = el('div', null, 'intel-box');
            const sumDeliv = delivArr.map(d => `${d.email}: ${d.smtp_status} (%${Math.round(Number(d.confidence_score || 0) * 100)})`).join(' · ');
            b6.append(el('small', `AfterShip Go SMTP Doğrulama (${delivArr[0].engine || 'aftership-go-mit'})`), el('div', sumDeliv));
            grid.append(b6);
          }
        }

        const emLine = el('div', `E-postalar: ${(res.emails && res.emails.length) ? res.emails.join(', ') : 'Sayfada Açık E-posta Yok'}`, 'contact-item');
        emLine.style.marginTop = '10px';
        const phList = (res.phones || []).map(p => (typeof p === 'string' ? p : `${p.e164} (${p.line_type}${p.whatsapp_eligible ? ' · WhatsApp' : ''})`));
        const phLine = el('div', `Telefonlar: ${phList.length ? phList.join(', ') : 'Sayfada Açık Telefon Yok'}`, 'contact-item');
        phLine.style.marginTop = '4px';
        box.append(head, grid, emLine, phLine);
        const snippet = res.markdown_snippet || res.markdown_preview;
        if (snippet) {
          const prev = el('p', snippet.slice(0, 360) + (snippet.length > 360 ? '…' : ''), 'text-muted');
          prev.style.marginTop = '8px';
          prev.style.fontSize = '12.5px';
          box.append(prev);
        }
        return;
      }

      // Cloud fallback: Dual-Provider DNS-over-HTTPS (Google DoH + Cloudflare 1.1.1.1 DoH failover)
      const dom = raw.replace(/^https?:\/\//i, '').split('/')[0].replace(/^www\./i, '').toLowerCase();
      let mxHttpOk = false;
      const fetchDns = async (name, type) => {
        const dohUrls = [
          `https://dns.google/resolve?name=${encodeURIComponent(name)}&type=${type}`,
          `https://cloudflare-dns.com/dns-query?name=${encodeURIComponent(name)}&type=${type}`
        ];
        let lastStatus = 0;
        for (const u of dohUrls) {
          try {
            const r = await fetch(u, { headers: { Accept: 'application/dns-json' } });
            lastStatus = r.status;
            if (r.ok) {
              mxHttpOk = true;
              return await r.json();
            }
          } catch (err) { console.debug(err); }
        }
        throw new Error(`DNS HTTP ${lastStatus || 'Bağlantı Hatası'}`);
      };
      const [mxRes, txtRes, dmarcRes] = await Promise.all([
        fetchDns(dom, 'MX'),
        fetchDns(dom, 'TXT').catch(() => ({})),
        fetchDns('_dmarc.' + dom, 'TXT').catch(() => ({}))
      ]);
      if (!mxHttpOk) {
        throw new Error('DNS-over-HTTPS doğrulama sunucusuna ulaşılamadı.');
      }
      box.replaceChildren();
      if (mxRes.Status === 3) {
        box.append(
          el('div', `⚠ ${dom} — Alan Adı Mevcut Değil (NXDOMAIN)`, 'firm-name'),
          el('div', 'Girilen alan adı küresel DNS kayıtlarında kayıtlı görünmüyor.', 'text-muted')
        );
        return;
      }
      if (typeof mxRes.Status === 'number' && mxRes.Status !== 0) {
        box.append(
          el('div', `⚠ ${dom} — DNS Sorgu Hatası (RCODE ${mxRes.Status})`, 'firm-name'),
          el('div', 'Alan adı DNS sunucuları geçerli bir yanıt döndürmedi.', 'text-muted')
        );
        return;
      }
      const mxHosts = (mxRes.Answer || []).filter(a => a.type === 15).map(a => String(a.data || '').toLowerCase());
      const txtVals = (txtRes.Answer || []).map(a => String(a.data || ''));
      const hasSpf = txtVals.some(t => t.toLowerCase().includes('v=spf1'));
      const hasDmarc = (dmarcRes.Answer || []).some(a => String(a.data || '').toLowerCase().includes('v=dmarc1'));
      let provider = mxHosts.length ? 'Özel Kurumsal Posta Sunucusu' : 'MX Kaydı Yok';
      const joinedMx = mxHosts.join(' ');
      if (joinedMx.includes('outlook.com') || joinedMx.includes('protection.outlook')) provider = 'Microsoft 365';
      else if (joinedMx.includes('google.com') || joinedMx.includes('googlemail.com')) provider = 'Google Workspace';
      else if (joinedMx.includes('yandex')) provider = 'Yandex 360 Kurumsal';

      box.append(
        el('div', `✓ ${dom} — Canlı DNS-over-HTTPS Altyapı Raporu (Bulut Yedeği)`, 'firm-name'),
        el('div', `Posta Altyapısı: ${provider} · MX: ${mxHosts.length ? 'Aktif (' + mxHosts.length + ' sunucu)' : 'Yok'} · SPF: ${hasSpf ? 'Aktif' : 'Yok'} · DMARC: ${hasDmarc ? 'Aktif' : 'Yok'}`, 'text-muted'),
        el('div', 'Not: Bulut modunda tarayıcı CORS sınırı nedeniyle yalnızca canlı DNS kayıtları doğrulanır; tam HTML/VKN/e-posta kazıma için yerel masaüstü motoru gerekir.', 'text-muted')
      );
    } catch (err) {
      box.replaceChildren(el('div', '⚠ İnceleme hatası: ' + (err.message || err), 'text-muted'));
    } finally {
      btn.disabled = false;
      btn.textContent = 'Canlı İstihbarat Çıkar';
    }
  }

  // Light-Mode Vector Basemap Style (Carto Positron Light — Strictly White/Light Corporate Theme)
  const LIGHT_VECTOR_STYLE = 'https://basemaps.cartocdn.com/gl/positron-gl-style/style.json';

  function buildRegularHexagonRing(lon, lat, radiusDeg = 0.014) {
    const cosLat = Math.max(0.25, Math.cos((lat * Math.PI) / 180));
    const ring = [];
    for (let i = 0; i <= 6; i++) {
      const ang = (Math.PI / 3) * (i % 6) + Math.PI / 6;
      ring.push([
        Number((lon + (radiusDeg * Math.cos(ang)) / cosLat).toFixed(6)),
        Number((lat + radiusDeg * Math.sin(ang)).toFixed(6))
      ]);
    }
    return ring;
  }

  async function toggleSearchMap() {
    const wrap = $('searchMapWrap');
    if (!wrap) return;
    if (wrap.hidden) {
      await ensureResultsLoaded();
      wrap.hidden = false;
      const btn = $('toggleSearchMapBtn');
      if (btn) btn.textContent = '🗺️ Haritayı Gizle';
      const rows = activeMode === 'turbo-db'
        ? ((turboPageData && turboPageData.rows) || [])
        : activeRecords.slice(currentOffset, currentOffset + PAGE_SIZE);
      renderSearchVectorMap(rows, currentFilters());
      requestAnimationFrame(() => {
        if (searchMapInstance) searchMapInstance.resize();
      });
      wrap.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    } else {
      wrap.hidden = true;
      const btn = $('toggleSearchMapBtn');
      if (btn) btn.textContent = '🗺️ Haritada Göster';
    }
  }

  let _mapLibrePromise = null;
  function ensureMapLibreLoaded() {
    if (typeof window.maplibregl !== 'undefined') return Promise.resolve(true);
    if (_mapLibrePromise) return _mapLibrePromise;
    _mapLibrePromise = new Promise(resolve => {
      if (!document.querySelector('link[href*="maplibre-gl.css"]')) {
        const css = document.createElement('link');
        css.rel = 'stylesheet';
        css.href = 'https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.css';
        document.head.appendChild(css);
      }
      const scr = document.createElement('script');
      scr.src = 'https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.js';
      scr.async = true;
      scr.onload = () => resolve(typeof window.maplibregl !== 'undefined');
      scr.onerror = () => resolve(false);
      document.head.appendChild(scr);
    });
    return _mapLibrePromise;
  }

  async function renderSearchVectorMap(rows, f) {
    const canvas = $('searchMapCanvas');
    if (!canvas) return;
    if (!(await ensureMapLibreLoaded())) return;
    const valid = (rows || []).filter(r => typeof r.lat === 'number' && typeof r.lon === 'number' && Math.abs(r.lat) <= 90 && Math.abs(r.lon) <= 180);
    const cityLabel = f.cityDisplay || f.city;
    const titleEl = $('searchMapTitle');
    if (titleEl) {
      titleEl.textContent = `🗺️ ${cityLabel} (${f.country}) · ${f.sector || 'Tüm Sektörler'} — ${valid.length} Konum`;
    }
    if (!valid.length) return;

    if (!searchMapInstance) {
      searchMapInstance = new window.maplibregl.Map({
        container: canvas,
        style: LIGHT_VECTOR_STYLE,
        center: [valid[0].lon, valid[0].lat],
        zoom: 10.5,
        attributionControl: true
      });
      searchMapInstance.addControl(new window.maplibregl.NavigationControl({ showCompass: false }), 'top-right');
    } else {
      searchMapInstance.resize();
    }

    for (const m of searchMapMarkers) m.remove();
    searchMapMarkers = [];

    const bounds = new window.maplibregl.LngLatBounds();
    for (const r of valid.slice(0, 150)) {
      bounds.extend([r.lon, r.lat]);
      const popRoot = el('div');
      const fbPop = evaluateFirmQuality(r);
      popRoot.append(
        el('strong', r.name || 'Firma'),
        el('div', formatCategoryLabel(r.category, f.sector), 'text-muted'),
        el('div', fbPop.badgeText, `feedback-pill is-${fbPop.tier}`)
      );
      if (r.phones && r.phones[0]) popRoot.append(el('div', `📞 ${r.phones[0]}`));
      if (r.emails && r.emails[0]) popRoot.append(el('div', `📧 ${r.emails[0]}`));
      const quickBtn = el('button', '+ ERP Cari Kartı Oluştur', 'btn-quick-party');
      quickBtn.type = 'button';
      quickBtn.style.marginTop = '6px';
      quickBtn.addEventListener('click', () => openQuickPartyModal(r, f));
      popRoot.append(quickBtn);

      const popup = new window.maplibregl.Popup({ offset: 18 }).setDOMContent(popRoot);
      const marker = new window.maplibregl.Marker({ color: (r.hasWhatsapp || r.whatsapp) ? '#68757A' : '#7C3532' })
        .setLngLat([r.lon, r.lat])
        .setPopup(popup)
        .addTo(searchMapInstance);
      searchMapMarkers.push(marker);
    }

    if (valid.length === 1) {
      searchMapInstance.flyTo({ center: [valid[0].lon, valid[0].lat], zoom: 13 });
    } else {
      searchMapInstance.fitBounds(bounds, { padding: 48, maxZoom: 13.5, duration: 550 });
    }
  }

  async function renderH3VectorMap(clusters, city) {
    const wrap = $('h3MapWrap');
    const canvas = $('h3MapCanvas');
    if (!wrap || !canvas) return;
    if (!clusters || !clusters.length) {
      wrap.hidden = true;
      return;
    }
    wrap.hidden = false;
    if (!(await ensureMapLibreLoaded())) return;
    const maxCnt = Math.max(1, ...clusters.map(c => c.firm_count || 1));

    const features = clusters.map(c => {
      const ring = (Array.isArray(c.boundary) && c.boundary.length >= 6)
        ? c.boundary
        : buildRegularHexagonRing(c.center_lon, c.center_lat, 0.014);
      const ratio = (c.firm_count || 1) / maxCnt;
      const fill = ratio > 0.66 ? '#5C2322' : (ratio > 0.33 ? '#7C3532' : '#E2C1C0');
      return {
        type: 'Feature',
        geometry: { type: 'Polygon', coordinates: [ring] },
        properties: {
          h3_index: c.h3_index || '',
          district: c.district || city,
          firm_count: c.firm_count || 0,
          dominant_category: c.dominant_category || 'Sanayi',
          with_email: c.with_email || 0,
          with_phone: c.with_phone || 0,
          samples: (c.sample_firms || []).slice(0, 3).join(' · '),
          fill
        }
      };
    });

    const geojson = { type: 'FeatureCollection', features };

    const applySource = () => {
      const existing = h3MapInstance.getSource('h3-hexes');
      if (existing) {
        existing.setData(geojson);
      } else {
        h3MapInstance.addSource('h3-hexes', { type: 'geojson', data: geojson });
        h3MapInstance.addLayer({
          id: 'h3-hex-fill',
          type: 'fill',
          source: 'h3-hexes',
          paint: {
            'fill-color': ['get', 'fill'],
            'fill-opacity': 0.52
          }
        });
        h3MapInstance.addLayer({
          id: 'h3-hex-line',
          type: 'line',
          source: 'h3-hexes',
          paint: {
            'line-color': '#0369A1',
            'line-width': 2
          }
        });
        h3MapInstance.on('click', 'h3-hex-fill', ev => {
          if (!ev.features || !ev.features.length) return;
          const p = ev.features[0].properties || {};
          const popNode = el('div');
          popNode.append(
            el('strong', `⬡ ${p.district} (${fmt(p.firm_count)} Firma)`),
            el('div', `Baskın Sektör: ${p.dominant_category}`),
            el('div', `📧 ${fmt(p.with_email)} E-posta · 📞 ${fmt(p.with_phone)} Tel`),
            el('div', p.samples ? `Öncü: ${p.samples}` : `H3: ${p.h3_index}`, 'text-muted')
          );
          new window.maplibregl.Popup()
            .setLngLat(ev.lngLat)
            .setDOMContent(popNode)
            .addTo(h3MapInstance);
        });
        h3MapInstance.on('mouseenter', 'h3-hex-fill', () => { h3MapInstance.getCanvas().style.cursor = 'pointer'; });
        h3MapInstance.on('mouseleave', 'h3-hex-fill', () => { h3MapInstance.getCanvas().style.cursor = ''; });
      }
      const bounds = new window.maplibregl.LngLatBounds();
      for (const c of clusters) bounds.extend([c.center_lon, c.center_lat]);
      h3MapInstance.fitBounds(bounds, { padding: 55, maxZoom: 12, duration: 550 });
    };

    if (!h3MapInstance) {
      h3MapInstance = new window.maplibregl.Map({
        container: canvas,
        style: LIGHT_VECTOR_STYLE,
        center: [clusters[0].center_lon, clusters[0].center_lat],
        zoom: 10
      });
      h3MapInstance.addControl(new window.maplibregl.NavigationControl({ showCompass: false }), 'top-right');
      h3MapInstance.on('load', applySource);
    } else {
      h3MapInstance.resize();
      if (h3MapInstance.isStyleLoaded()) applySource();
      else h3MapInstance.once('load', applySource);
    }
  }

  // Uber H3 Hexagonal OSB & Industrial Density Radar (Local H3 C engine + Cloud Shard Spatial Grid fallback)
  async function handleH3ClusterScan() {
    const rawCity = ($('h3CitySelect') && $('h3CitySelect').value) || 'İstanbul';
    const isAllCities = (rawCity === '__all__' || rawCity === '__all_country__');
    const cityLabel = isAllCities ? 'Türkiye Geneli (81 İl)' : rawCity;
    const sector = ($('h3SectorInput') && $('h3SectorInput').value.trim()) || '';
    const statusEl = $('h3StatusText');
    const wrap = $('h3ResultsWrap');
    const tbody = $('h3ResultsBody');
    const btn = $('h3ScanBtn');
    if (!tbody || !wrap || !btn) return;

    btn.disabled = true;
    btn.textContent = '⬡ Taranıyor…';
    if (statusEl) statusEl.textContent = `${cityLabel} sanayi ve ticaret yoğunluk kümeleri hesaplanıyor…`;

    try {
      let clusters = [];
      let engineName = 'Uber H3 v4.5 (Res-7)';

      if (turboConnected) {
        try {
          const params = new URLSearchParams({
            region: isAllCities ? '__all__, Türkiye' : `${rawCity}, Türkiye`,
            sector,
            resolution: isAllCities ? '6' : '7'
          });
          const res = await turboApi(`industrial/h3_clusters?${params}`, undefined, 16000);
          if (res && Array.isArray(res.clusters)) {
            clusters = res.clusters;
          }
        } catch (e) {
          console.warn('H3 local fallback to cloud shard:', e);
        }
      }

      if (!clusters.length) {
        engineName = 'Bulut Mekansal Küme Radarı (~5 km²)';
        let rows = [];
        if (isAllCities) {
          const multi = await loadNationwideTrCloudShards(sector);
          rows = (multi && multi.records) || [];
        } else {
          const slug = slugify(rawCity);
          if (manifest.shards && manifest.shards[slug]) {
            const shard = await loadCdnShard(slug);
            if (shard && shard.isTupleShard) {
              const terms = expandSectorTerms(sector);
              for (const r of shard.rows) {
                if (terms.length) {
                  const catStr = shard.catsSearch[r[1]] || '';
                  const nmStr = ` ${fold(r[0] || '')} `;
                  if (!matchesTerms(catStr, terms) && !matchesTerms(` ${r[10] || ''} `, terms) && !matchesTerms(nmStr, terms)) {
                    continue;
                  }
                }
                rows.push({
                  name: r[0],
                  category: shard.cats[r[1]] || 'İşletme',
                  district: shard.dists[r[2]] || '',
                  website: r[3] || '',
                  emails: r[4] || [],
                  phones: r[5] || [],
                  lat: r[7],
                  lon: r[8]
                });
              }
            }
          }
        }
        const buckets = new Map();
        for (const r of rows) {
          if (typeof r.lat !== 'number' || typeof r.lon !== 'number') continue;
          const gy = Math.round(r.lat / 0.022);
          const gx = Math.round(r.lon / 0.028);
          const key = `hex-${gy}-${gx}`;
          let b = buckets.get(key);
          if (!b) {
            b = {
              h3_index: key,
              firm_count: 0,
              latSum: 0,
              lonSum: 0,
              with_email: 0,
              with_phone: 0,
              with_website: 0,
              dists: new Map(),
              cats: new Map(),
              sample_firms: []
            };
            buckets.set(key, b);
          }
          b.firm_count++;
          b.latSum += r.lat;
          b.lonSum += r.lon;
          if (r.emails.length) b.with_email++;
          if (r.phones.length) b.with_phone++;
          if (r.website) b.with_website++;
          const locName = r.district || r.city || '';
          if (locName && isCleanDistrictName(locName)) {
            b.dists.set(locName, (b.dists.get(locName) || 0) + 1);
          }
          if (r.category) {
            b.cats.set(r.category, (b.cats.get(r.category) || 0) + 1);
          }
          if (b.sample_firms.length < 4 && r.name) b.sample_firms.push(r.name);
        }
        clusters = Array.from(buckets.values())
          .filter(b => b.firm_count >= 5)
          .sort((a, b) => b.firm_count - a.firm_count)
          .slice(0, 15)
          .map(b => {
            const topDist = Array.from(b.dists.entries()).sort((x, y) => y[1] - x[1])[0];
            const topCat = Array.from(b.cats.entries()).sort((x, y) => y[1] - x[1])[0];
            return {
              h3_index: b.h3_index,
              district: topDist ? topDist[0] : cityLabel,
              firm_count: b.firm_count,
              dominant_category: topCat ? formatCategoryLabel(topCat[0], sector) : 'Genel Sanayi',
              with_email: b.with_email,
              with_phone: b.with_phone,
              with_website: b.with_website,
              center_lat: Number((b.latSum / b.firm_count).toFixed(5)),
              center_lon: Number((b.lonSum / b.firm_count).toFixed(5)),
              sample_firms: b.sample_firms
            };
          });
      }

      tbody.replaceChildren();
      wrap.hidden = false;
      if (!clusters.length) {
        if (statusEl) statusEl.textContent = `${cityLabel} için yoğun küme bulunamadı.`;
        const tr = el('tr');
        const td = el('td', 'Bu il/sektör için küme verisi bulunamadı.', 'empty-state');
        td.colSpan = 6;
        tr.append(td);
        tbody.append(tr);
        return;
      }

      if (statusEl) {
        statusEl.textContent = `✓ ${engineName} ile ${cityLabel} genelinde en yoğun ${clusters.length} sanayi ve ticaret kümesi haritalandı.`;
      }

      renderH3VectorMap(clusters.slice(0, 20), cityLabel);

      for (const c of clusters.slice(0, 15)) {
        const tr = el('tr');
        const tdHex = el('td');
        tdHex.append(el('strong', c.district || cityLabel), el('div', `H3: ${c.h3_index}`, 'firm-addr'));

        const tdCnt = el('td');
        tdCnt.append(el('span', `${fmt(c.firm_count)} Firma`, 'badge efatura'));

        const tdCat = el('td', formatCategoryLabel(c.dominant_category, sector));

        const tdContact = el('td', `📧 ${fmt(c.with_email)} · 📞 ${fmt(c.with_phone)} · 🌐 ${fmt(c.with_website)}`);

        const tdSamples = el('td', (c.sample_firms || []).slice(0, 3).join(' · ') || '—');
        tdSamples.style.fontSize = '12.5px';

        const tdMap = el('td');
        const a = el('a', 'Küme Haritası ↗', 'ext-link');
        a.href = `https://www.google.com/maps/search/?api=1&query=${c.center_lat},${c.center_lon}`;
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
        tdMap.append(a);

        tr.append(tdHex, tdCnt, tdCat, tdContact, tdSamples, tdMap);
        tbody.append(tr);
      }
    } catch (err) {
      if (statusEl) statusEl.textContent = 'Küme tarama hatası: ' + (err.message || err);
    } finally {
      btn.disabled = false;
      btn.textContent = '⬡ H3 Sanayi Kümelerini Tara';
    }
  }

  // DuckDB Vectorized Columnar Analytics (with honest Cloud CDN Manifest fallback & zero invented numbers)
  async function loadDuckDbAnalytics(forceRefresh = false) {
    const btn = $('refreshDuckDbBtn');
    if (btn && forceRefresh) {
      btn.disabled = true;
      btn.textContent = '⚡ Yenileniyor…';
    }
    const pctStr = (part, whole, suffix) => {
      if (!whole || whole <= 0) return '—';
      const p = ((Number(part || 0) / Number(whole)) * 100).toFixed(1).replace('.', ',');
      return `%${p} ${suffix}`;
    };
    try {
      if (turboConnected) {
        const endpoint = forceRefresh ? 'industrial/analytics?refresh=1' : 'industrial/analytics';
        const data = await turboApi(endpoint, undefined, 15000);
        if (data && typeof data.total_places === 'number') {
          const tot = data.total_places;
          if ($('duckdbTotalPlaces')) $('duckdbTotalPlaces').textContent = fmt(tot);
          if ($('duckdbTotalWebsites')) $('duckdbTotalWebsites').textContent = fmt(data.with_website || 0);
          if ($('duckdbTotalPhones')) $('duckdbTotalPhones').textContent = fmt(data.with_phones || 0);
          if ($('duckdbTotalEmails')) $('duckdbTotalEmails').textContent = fmt(data.with_emails || 0);
          if ($('duckdbWebPct')) $('duckdbWebPct').textContent = pctStr(data.with_website, tot, 'Web Varlığı');
          if ($('duckdbPhonePct')) $('duckdbPhonePct').textContent = pctStr(data.with_phones, tot, 'Telefon Oranı');
          if ($('duckdbEmailPct')) $('duckdbEmailPct').textContent = pctStr(data.with_emails, tot, 'E-posta Oranı');
          if ($('duckdbTotalLabel')) {
            $('duckdbTotalLabel').textContent = data.fallback_used
              ? 'Toplam Firma (SQLite Yedeği)'
              : 'Toplam Firma (DuckDB)';
          }
          if ($('duckdbCoverageLabel')) {
            $('duckdbCoverageLabel').textContent = `● ${fmt(data.distinct_regions || 0)} Bölge/Şehir Kayıtlı`;
          }
          if ($('duckdbEngineSource')) {
            const fbNote = data.fallback_used ? ` · Yedek Motor (${data.fallback_reason || 'DuckDB devre dışı'})` : '';
            $('duckdbEngineSource').textContent = `Kaynak: ${data.engine || 'DuckDB'} · ${data.speed_ms || ''}${fbNote}`;
          }
          if ($('dbPoolTitle')) {
            $('dbPoolTitle').textContent = data.fallback_used
              ? 'SQLite Salt-Okunur Analitik Havuzu (DuckDB Yedeği)'
              : 'DuckDB Sütunsal Analitik Veri Havuzu (Canlı Yerel Motor)';
          }
          return;
        }
      }

      if (manifest && manifest.shards) {
        let total = 0;
        let websites = 0;
        let phones = 0;
        let emails = 0;
        const shardValues = Object.values(manifest.shards);
        for (const s of shardValues) {
          total += Number(s.count || s.total || 0);
          websites += Number(s.websites || 0);
          phones += Number(s.phones || 0);
          emails += Number(s.emails || 0);
        }
        if ($('duckdbTotalPlaces')) $('duckdbTotalPlaces').textContent = fmt(total);
        if ($('duckdbTotalWebsites')) $('duckdbTotalWebsites').textContent = fmt(websites);
        if ($('duckdbTotalPhones')) $('duckdbTotalPhones').textContent = fmt(phones);
        if ($('duckdbTotalEmails')) $('duckdbTotalEmails').textContent = fmt(emails);
        if ($('duckdbWebPct')) $('duckdbWebPct').textContent = pctStr(websites, total, 'Web Varlığı');
        if ($('duckdbPhonePct')) $('duckdbPhonePct').textContent = pctStr(phones, total, 'Telefon Oranı');
        if ($('duckdbEmailPct')) $('duckdbEmailPct').textContent = pctStr(emails, total, 'E-posta Oranı');
        if ($('duckdbTotalLabel')) $('duckdbTotalLabel').textContent = 'Toplam Firma (CDN Havuzu)';
        if ($('duckdbCoverageLabel')) $('duckdbCoverageLabel').textContent = `● ${fmt(shardValues.length)} Ön-İndeksli Bölge Parçası`;
        if ($('duckdbEngineSource')) {
          $('duckdbEngineSource').textContent = 'Kaynak: Bulut CDN Manifest Özeti (Yerel DuckDB Servisi Bağlı Değil)';
        }
        if ($('dbPoolTitle')) {
          $('dbPoolTitle').textContent = 'Bulut CDN Bölgesel Veri Havuzu (81 İl + Uluslararası Ön-İndeks)';
        }
      } else {
        if ($('duckdbEngineSource')) {
          $('duckdbEngineSource').textContent = '⚠ Veri havuzu manifestosuna ve yerel DuckDB motoruna ulaşılamadı.';
        }
      }
    } catch (e) {
      console.warn('DuckDB analytics error:', e);
      if ($('duckdbEngineSource')) {
        $('duckdbEngineSource').textContent = '⚠ Analitik sorgusu başarısız: ' + (e.message || e);
      }
    } finally {
      if (btn && forceRefresh) {
        btn.disabled = false;
        btn.textContent = '⚡ Analizi Yenile';
      }
    }
  }

  // Overture Maps AWS S3 Live Stream Test
  async function handleOvertureTestSync() {
    const txt = $('overtureStatusText');
    if (!turboConnected) {
      if (txt) {
        txt.textContent = 'Bilgi: Doğrudan AWS S3 GeoParquet (PyArrow C++) akışı yerel masaüstü motorunda aktiftir; bulut modunda OSM + Photon küresel keşif motoru devrededir.';
      }
      return;
    }
    if (txt) txt.textContent = 'AWS S3 GeoParquet akışı başlatılıyor (Kadıköy BBox)…';
    try {
      const res = await turboApi('industrial/overture/sync', {
        bbox: [29.02, 40.98, 29.04, 41.00],
        limit: 10
      }, 25000);
      if (res && res.count) {
        if (txt) txt.textContent = `✓ AWS S3 üzerinden ${res.count} POI kaydı PyArrow ile anında çekildi (Sıfır Maliyet)!`;
      } else {
        if (txt) txt.textContent = 'Kayıt bulunamadı.';
      }
    } catch (err) {
      if (txt) txt.textContent = 'Bağlantı hatası: ' + (err.message || err);
    }
  }

  // =========================================================================
  // AppFlow V10.2 Navigation & Workspace Controller
  // =========================================================================
  const WORKSPACES = {
    launchpad: { id: 'viewLaunchpad', breadcrumb: 'B2B Haritalar', title: 'Kısayollarım', taskbarTitle: 'Masaüstü' },
    search: { id: 'viewSearch', breadcrumb: 'B2B Haritalar / Firma & NACE', title: '01. Firma & NACE Rehberi', taskbarTitle: 'B2B Haritalar \\ Firma & NACE Rehberi' },
    commercial_buyers: { id: 'viewCommercialBuyers', breadcrumb: 'B2B Haritalar / Kahve & Banko Alıcıları', title: '03. Kahve & Banko Hedef Alıcılar + Satış Masası', taskbarTitle: 'B2B Haritalar \\ Kahve & Banko Alıcıları' },
    tender_signals: { id: 'viewTenderSignals', breadcrumb: 'B2B Haritalar / İhale, TOKİ & Doğrudan Temin', title: '04. Güncel İhale, TOKİ & Doğrudan Temin Motoru', taskbarTitle: 'B2B Haritalar \\ İhale & Doğrudan Temin' },
    maps_harvester: { id: 'viewKeywordHarvester', breadcrumb: 'B2B Haritalar / Canlı Harita Avcısı', title: '02. Canlı Harita Avcısı (Yandex · Bing · OSM)', taskbarTitle: 'B2B Haritalar \\ Canlı Harita Avcısı' },
    marketplace_harvester: { id: 'viewKeywordHarvester', breadcrumb: 'B2B Haritalar / Anahtar Kelime & Pazaryeri', title: '02. Pazaryerleri & Sahibinden Satıcı Avcısı', taskbarTitle: 'B2B Haritalar \\ Anahtar Kelime & Pazaryeri' },
    keyword_harvester: { id: 'viewKeywordHarvester', breadcrumb: 'B2B Haritalar / Anahtar Kelime & Pazaryeri', title: '02. Anahtar Kelime & Pazaryeri Avcısı', taskbarTitle: 'B2B Haritalar \\ Anahtar Kelime & Pazaryeri' },
    export: { id: 'viewExport', breadcrumb: 'B2B Haritalar / Veri İhracatı', title: '02. Toplu Excel & Veri İhracatı', taskbarTitle: 'B2B Haritalar \\ Toplu Excel' },
    enrich: { id: 'viewEnrich', breadcrumb: 'B2B Haritalar / İletişim', title: '03. E-Posta & İletişim Tarama', taskbarTitle: 'B2B Haritalar \\ E-Posta Tarama' },
    ct_logs: { id: 'viewCtLogs', breadcrumb: 'B2B Haritalar / CT Günlükleri', title: '04. Sertifika Günlükleri (CT Logs)', taskbarTitle: 'B2B Haritalar \\ CT Günlükleri' },
    database: { id: 'viewDatabase', breadcrumb: 'B2B Haritalar / Veri Havuzu', title: '05. Bölgesel Veri Havuzu & H3', taskbarTitle: 'B2B Haritalar \\ Veri Havuzu' },
    desktop: { id: 'viewDesktop', breadcrumb: 'B2B Haritalar / Masaüstü', title: '06. Masaüstü Hızlandırıcı & Çevrimdışı Paket', taskbarTitle: 'B2B Haritalar \\ Masaüstü Turbo' }
  };

  let activeWorkspace = 'launchpad';
  const workspaceHistory = [];

  async function runTab1LiveMapsSearch(f, queryTerm, cityLabel, signal, seqId) {
    const cleanQ = String(queryTerm || f.sector || '').trim();
    if (!turboConnected || cleanQ.length < 2) return false;
    setStatus(
      `${cityLabel} için Canlı Harita Motorları (Yandex Harita + Bing Maps + OSM) taranıyor…`,
      'Canlı Harita',
      false,
      58
    );
    try {
      const mRes = await turboApi('keyword/maps_search', {
        query: cleanQ,
        country: f.country || 'Türkiye',
        city: (f.city === '__all__' || f.city === '__all_country__') ? '' : (f.cityDisplay || f.city || ''),
        include_browser_engines: true,
        crawl_sites: true,
        limit: 30,
      }, 24000, signal);
      if (seqId !== activeSearchSeq) return false;
      if (mRes && Array.isArray(mRes.rows) && mRes.rows.length > 0) {
        activeMode = 'turbo-db';
        turboPageData = mRes;
        renderTableRows(mRes.rows, mRes.total || mRes.rows.length, mRes);
        const engStr = (mRes.sources_used || mRes.engines_used || []).join(' · ') || 'Yandex · Bing · OSM';
        setStatus(
          `${cityLabel} · "${cleanQ}" için canlı harita kazıma ile ${fmt(mRes.rows.length)} firma bulundu (${engStr}).`,
          'Canlı Harita Aktif',
          false,
          null
        );
        $('districtStrip').replaceChildren();
        return true;
      }
    } catch (mapErr) {
      if (signal && signal.aborted && seqId !== activeSearchSeq) return false;
      console.warn('Live maps Tab-1 fallback warning:', mapErr);
    }
    return false;
  }

  function openWorkspace(key, pushHistory = true) {
    const ws = WORKSPACES[key];
    if (!ws) return;

    if (pushHistory && activeWorkspace !== key) {
      workspaceHistory.push(activeWorkspace);
    }
    activeWorkspace = key;

    for (const k of Object.keys(WORKSPACES)) {
      const elSection = $(WORKSPACES[k].id);
      if (elSection) elSection.hidden = true;
    }
    const targetSection = $(ws.id);
    if (targetSection) targetSection.hidden = false;

    const kwWinTitle = $('kwViewTitle');
    if (kwWinTitle) {
      if (key === 'maps_harvester') {
        kwWinTitle.textContent = '02. Canlı Harita Avcısı (Yandex Harita + Bing Maps + OSM)';
      } else if (key === 'marketplace_harvester') {
        kwWinTitle.textContent = '02. Anahtar Kelime & Pazaryeri Avcısı — Pazaryerleri & Sahibinden Modu';
      } else {
        kwWinTitle.textContent = '02. Anahtar Kelime & Pazaryeri Avcısı (Karar Verici Tel/Mail + 26 Pazaryeri)';
      }
    }
    document.querySelectorAll('#kwModeSwitchBar [data-kw-mode]').forEach(btn => {
      btn.classList.toggle('is-active', btn.getAttribute('data-kw-mode') === key);
    });
    if (key === 'maps_harvester') {
      if ($('kwVecMaps')) $('kwVecMaps').checked = true;
      if ($('kwMarketplaceBar')) $('kwMarketplaceBar').hidden = true;
      if ($('kwHarvestBtn')) $('kwHarvestBtn').textContent = '⚡ Hızlı Tara + Canlı Akış';
      setTimeout(() => { if ($('kwInput')) $('kwInput').focus(); }, 60);
    } else if (key === 'marketplace_harvester') {
      if ($('kwVecMarketplaces')) $('kwVecMarketplaces').checked = true;
      if ($('kwMarketplaceBar')) $('kwMarketplaceBar').hidden = false;
      if ($('kwHarvestBtn')) $('kwHarvestBtn').textContent = '🛒 Pazaryeri İşletmelerini Tara';
      setTimeout(() => { if ($('kwInput')) $('kwInput').focus(); }, 60);
    } else if (key === 'keyword_harvester') {
      if ($('kwMarketplaceBar')) $('kwMarketplaceBar').hidden = true;
      if ($('kwHarvestBtn')) $('kwHarvestBtn').textContent = '⚡ Tüm Motorlarla Tara';
      setTimeout(() => { if ($('kwInput')) $('kwInput').focus(); }, 60);
    }

    if (key === 'launchpad') {
      document.body.classList.add('flow-home');
      $('flowBackBtn').hidden = true;
    } else {
      document.body.classList.remove('flow-home');
      $('flowBackBtn').hidden = false;
    }

    $('amBreadcrumb').textContent = ws.breadcrumb;
    $('pageTitle').textContent = ws.title;
    if ($('taskbarTabTitle')) {
      $('taskbarTabTitle').textContent = ws.taskbarTitle || ws.title;
    }
    revealWorkspaceCards($(ws.id));

    if (key === 'database') {
      renderDatabaseStats();
      loadDuckDbAnalytics();
    }

    if (key === 'commercial_buyers' && typeof window.__loadCommercialBuyers === 'function') {
      window.__loadCommercialBuyers();
    }

    if (key === 'tender_signals' && typeof window.__loadTenderSignals === 'function') {
      window.__loadTenderSignals();
    }

    if (key === 'export') {
      const f = currentFilters();
      const cityLabel = f.cityDisplay || f.city;
      if ($('exportSectorInput')) $('exportSectorInput').value = f.sector;
      if ($('exportCountrySelect')) {
        $('exportCountrySelect').value = f.country;
        populateCitiesForCountry(f.country, $('exportCitySelect'), $('exportCityCustomInput'), false, true);
      }
      if ($('exportCitySelect')) {
        const targetVal = (f.city === '__all__' || f.city === '__all_country__') ? '__all__' : f.city;
        if (Array.from($('exportCitySelect').options).some(o => o.value === targetVal)) {
          $('exportCitySelect').value = targetVal;
          if ($('exportCityCustomInput')) $('exportCityCustomInput').hidden = true;
        } else if (f.country !== 'Türkiye' && $('exportCityCustomInput')) {
          $('exportCitySelect').value = '__custom__';
          $('exportCityCustomInput').hidden = false;
          $('exportCityCustomInput').value = f.city;
        }
      }
      const count = activeRecords.length || (turboPageData && turboPageData.total) || 0;
      const statusTitle = $('exportStatusTitle');
      const statusDesc = $('exportStatusDesc');
      if (statusTitle && statusDesc) {
        if (count > 0) {
          statusTitle.textContent = `✓ ${cityLabel} (${f.country}) · ${f.sector || 'Tüm Sektörler'}: ${fmt(count)} Firma İhracata Hazır`;
          statusDesc.textContent = 'Aşağıdaki butonları kullanarak listeyi hemen tek sayfa Excel (.xlsx) veya CSV formatında indirebilirsiniz.';
        } else {
          statusTitle.textContent = `Doğrudan İhracat Hazır (${cityLabel} · ${f.sector || 'Tüm Sektörler'})`;
          statusDesc.textContent = 'Yukarıdan ülke, şehir (veya Tüm Şehirler) ve sektör seçip "Seçili Listeyi Excel (.xlsx) İndir" butonuna bastığınızda veriler otomatik taranıp indirilir.';
        }
      }
    }

    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function goHome() {
    openWorkspace('launchpad');
  }

  function flowBack() {
    if (workspaceHistory.length > 0) {
      const prev = workspaceHistory.pop();
      openWorkspace(prev, false);
    } else {
      goHome();
    }
  }

  function renderDatabaseStats() {
    const grid = $('dbStatsGrid');
    if (!grid) return;
    grid.replaceChildren();

    const shards = (manifest && manifest.shards) || {};
    // Sort provinces so high-volume CDN shard provinces appear at top, followed alphabetically by all 81 provinces
    const orderedProvinces = [...TR_PROVINCES].sort((a, b) => {
      const sa = shards[slugify(a)];
      const sb = shards[slugify(b)];
      const ca = sa ? (sa.count || sa.total || 0) : 0;
      const cb = sb ? (sb.count || sb.total || 0) : 0;
      if (cb !== ca) return cb - ca;
      return a.localeCompare(b, 'tr');
    });

    for (const prov of orderedProvinces) {
      const shardInfo = shards[slugify(prov)];
      const count = shardInfo ? (shardInfo.total || shardInfo.count || 0) : 0;
      const card = el('div', null, 'db-stat-card');
      const title = el('span', prov, 'db-stat-city');
      const sub = el('span', count ? `${fmt(count)} firma` : 'Canlı Keşif Hazır', 'db-stat-count');
      card.append(title, sub);

      card.addEventListener('click', () => {
        $('countrySelect').value = 'Türkiye';
        $('citySelect').hidden = false;
        $('cityCustomInput').hidden = true;
        $('citySelect').value = prov;
        populateDistricts(prov);
        $('districtSelect').value = '';
        currentOffset = 0;
        openWorkspace('search');
        executeSearch(true);
      });

      grid.append(card);
    }
  }

  // =========================================================================
  // RFC 6962 CT Logs Query Handler
  // =========================================================================
  let ctQueryInFlight = false;
  async function handleCtQuery() {
    if (ctQueryInFlight) return;
    const q = ($('ctQueryInput').value || '').trim();
    if (!q) {
      alert('Lütfen aranacak bir anahtar kelime veya alan adı kökü girin.');
      return;
    }
    const limit = parseInt($('ctLimitSelect').value || '50', 10);
    const wrap = $('ctResultsWrap');
    const tbody = $('ctResultsBody');
    const btn = $('ctQueryBtn');

    ctQueryInFlight = true;
    btn.disabled = true;
    btn.textContent = 'Sorgulanıyor…';
    tbody.replaceChildren();
    const loadingRow = el('tr');
    const loadingTd = el('td', 'Sertifika şeffaflık günlükleri taranıyor…', 'contact-empty');
    loadingTd.colSpan = 4;
    loadingRow.append(loadingTd);
    tbody.append(loadingRow);
    wrap.hidden = false;

    let records = [];
    let anyProviderOk = false;
    let sourceLabel = '';
    let lastErrMsg = '';
    try {
      let handled = false;
      if (turboConnected || cloudApiConnected) {
        try {
          const ctUrl = turboConnected
            ? `${LOCAL_API}/api/ct_logs?query=${encodeURIComponent(q)}&limit=${limit}`
            : `/api/cloud/ct_logs?query=${encodeURIComponent(q)}&limit=${limit}`;
          const res = turboConnected
            ? await authedLocalFetch(ctUrl)
            : await fetch(ctUrl);
          const data = await res.json().catch(() => ({}));
          if (res.ok) {
            anyProviderOk = true;
            records = data.records || data.domains || [];
            sourceLabel = data.source_engine || 'ct-api';
            handled = true;
          } else {
            lastErrMsg = data.error || `CT HTTP ${res.status}`;
          }
        } catch (e) {
          lastErrMsg = e.message || 'CT bağlantı hatası';
        }
      }

      if (!handled) {
        const cleanRoot = fold(q).replace(/[^a-z0-9.-]/g, '');
        const safeQ = q.includes('.') ? cleanRoot : `%${cleanRoot}%.com.tr`;
        const seen = new Set();
        const ctrl = new AbortController();
        const t = setTimeout(() => ctrl.abort(), 5000);
        try {
          const res = await fetch(`https://crt.sh/?q=${encodeURIComponent(safeQ)}&output=json`, { signal: ctrl.signal });
          if (res.ok) {
            anyProviderOk = true;
            sourceLabel = 'crt.sh';
            const raw = await res.json();
            for (const item of (Array.isArray(raw) ? raw : [])) {
              const cands = String(item.name_value || item.common_name || '').split('\n');
              for (let domain of cands) {
                domain = domain.toLowerCase().trim().replace(/^\*\./, '');
                if (!domain || !domain.includes('.') || domain.includes(' ') || seen.has(domain)) continue;
                seen.add(domain);
                records.push({
                  domain,
                  issuer: item.issuer_name || 'Let\'s Encrypt',
                  logged_at: item.entry_timestamp || item.not_before || ''
                });
                if (records.length >= limit) break;
              }
              if (records.length >= limit) break;
            }
          } else {
            lastErrMsg = `crt.sh HTTP ${res.status}`;
          }
        } catch (e) {
          lastErrMsg = e && e.name === 'AbortError' ? 'crt.sh zaman aşımı' : 'crt.sh erişim hatası';
        } finally {
          clearTimeout(t);
        }

        if (!records.length && cleanRoot) {
          const csTargets = q.includes('.') ? [cleanRoot] : [`${cleanRoot}.com.tr`, `${cleanRoot}.com`];
          for (const domTarget of csTargets) {
            try {
              const r = await fetch(`https://api.certspotter.com/v1/issuances?domain=${encodeURIComponent(domTarget)}&include_subdomains=true&expand=dns_names,issuer`);
              if (!r.ok) {
                lastErrMsg = `CertSpotter HTTP ${r.status}`;
                continue;
              }
              anyProviderOk = true;
              sourceLabel = 'CertSpotter';
              const arr = await r.json();
              if (!Array.isArray(arr)) continue;
              for (const item of arr) {
                const issuerName = (item.issuer && item.issuer.name) || 'CA';
                const nb = item.not_before || '';
                for (let dom of (item.dns_names || [])) {
                  dom = String(dom || '').toLowerCase().trim().replace(/^\*\./, '');
                  if (!dom || !dom.includes('.') || dom.startsWith('www.') || seen.has(dom)) continue;
                  seen.add(dom);
                  records.push({ domain: dom, issuer: issuerName, logged_at: nb });
                  if (records.length >= limit) break;
                }
                if (records.length >= limit) break;
              }
            } catch (e) {
              lastErrMsg = e.message || 'CertSpotter bağlantı hatası';
            }
            if (records.length >= limit) break;
          }
        }
      }
    } catch (err) {
      lastErrMsg = err.message || String(err);
      console.warn('CT logs error:', err);
    } finally {
      ctQueryInFlight = false;
      btn.disabled = false;
      btn.textContent = 'Yeni Sertifikaları Sorgula';
    }

    tbody.replaceChildren();
    if (!records.length) {
      const emptyRow = el('tr');
      const msg = anyProviderOk
        ? `Bu sorgu için sertifika günlüğü kaydı bulunamadı (Kaynak: ${sourceLabel || 'CT Günlüğü'}).`
        : `⚠ Sertifika şeffaflık sunucularına ulaşılamadı (${lastErrMsg || 'crt.sh / CertSpotter yanıt vermedi'}). Bağlantı hatası "0 kayıt" olarak sayılmadı.`;
      const emptyTd = el('td', msg, 'empty-state');
      emptyTd.colSpan = 4;
      emptyRow.append(emptyTd);
      tbody.append(emptyRow);
      return;
    }

    for (const rec of records) {
      const tr = el('tr');
      const tdDom = el('td');
      tdDom.append(el('strong', rec.domain));

      const tdIssuer = el('td', rec.issuer ? rec.issuer.split(',')[0].replace(/^C=.*CN=/, '') : 'CA');
      const tdDate = el('td', rec.logged_at ? rec.logged_at.split('T')[0] : '—');

      const tdLink = el('td');
      const a = el('a', 'Siteyi Aç ↗', 'ext-link');
      a.href = `https://${rec.domain}`;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      tdLink.append(a);

      tr.append(tdDom, tdIssuer, tdDate, tdLink);
      tbody.append(tr);
    }
  }

  // =========================================================================
  // Quick Party Modal (HTMLANDHTML ERP Standard - Madde 3)
  // =========================================================================
  function openQuickPartyModal(firm, f) {
    const dialog = $('quickPartyDialog');
    if (!dialog) return;

    firm = firm || {};
    f = f || {};

    $('partySuccessNotice').style.display = 'none';

    const cityCode = fold(firm.city || f.city || 'TR').slice(0, 3).toUpperCase();
    const randCode = String(Math.floor(1000 + Math.random() * 9000));
    const autoCode = `CARI-${cityCode}-${randCode}`;

    $('partyNameInput').value = firm.name || '';
    $('partyTypeSelect').value = 'Müşteri';
    $('partyCodeInput').value = autoCode;
    $('partyCityInput').value = firm.city || f.city || '';
    $('partyDistrictInput').value = firm.district || f.district || '';
    $('partyAddressInput').value = firm.address || '';
    const sortedPartyEmails = prioritizeProcurementEmails(firm.emails || [], firm.website);
    $('partyPhoneInput').value = (firm.phones && firm.phones[0]) || '';
    $('partyEmailInput').value = sortedPartyEmails[0] || '';

    const naceCode = firm.nace_code || (firm.nace && firm.nace.code) || '';
    const naceTitle = firm.nace_title || (firm.nace && firm.nace.title) || '';
    $('partyNaceInput').value = naceCode ? `${naceCode} - ${naceTitle}` : 'Belirtilmedi';

    $('partyEfaturaInput').value = (firm.isEfatura || firm.efatura) ? 'Evet (e-Fatura Mükellefi)' : 'Belirtilmedi';
    if ($('partyVknInput')) $('partyVknInput').value = firm.vkn || '';
    if ($('partyWebhookUrlInput')) {
      try {
        $('partyWebhookUrlInput').value = localStorage.getItem('erp_webhook_url') || '';
      } catch (err) { console.debug(err); }
    }

    dialog.showModal();
  }

  // Official Turkish Revenue Administration (GİB) 10-Digit VKN Modulo-10 Checksum
  function validateGibVknClient(raw) {
    const d = String(raw || '').replace(/\D+/g, '');
    if (d.length !== 10 || new Set(d).size === 1) return false;
    let total = 0;
    for (let i = 0; i < 9; i++) {
      const digit = Number(d[i]);
      const v = (digit + (9 - i)) % 10;
      if (v === 0) continue;
      let p = (v * Math.pow(2, 9 - i)) % 9;
      if (p === 0) p = 9;
      total += p;
    }
    const check = (10 - (total % 10)) % 10;
    return check === Number(d[9]);
  }

  function getPartyFormData() {
    const vknRaw = $('partyVknInput') ? $('partyVknInput').value.trim() : '';
    return {
      id: 'party_' + Date.now(),
      code: $('partyCodeInput').value.trim(),
      name: $('partyNameInput').value.trim(),
      type: $('partyTypeSelect').value,
      city: $('partyCityInput').value.trim(),
      district: $('partyDistrictInput').value.trim(),
      address: $('partyAddressInput').value.trim(),
      phone: $('partyPhoneInput').value.trim(),
      email: $('partyEmailInput').value.trim(),
      nace: $('partyNaceInput').value.trim(),
      efatura: $('partyEfaturaInput').value.trim(),
      vkn: vknRaw,
      vkn_verified: vknRaw.length === 10 ? validateGibVknClient(vknRaw) : null,
      source: 'haritalar_lead_intelligence_v7',
      created_at: new Date().toISOString()
    };
  }

  function handleExportPartyVcard() {
    const p = getPartyFormData();
    const safeVcf = s => String(s || '').replace(/[\r\n;]+/g, ' ').trim();
    const lines = [
      'BEGIN:VCARD',
      'VERSION:3.0',
      `FN:${safeVcf(p.name)}`,
      `ORG:${safeVcf(p.name)}`,
      p.phone ? `TEL;TYPE=WORK,VOICE:${safeVcf(p.phone)}` : '',
      p.email ? `EMAIL;TYPE=PREF,INTERNET:${safeVcf(p.email)}` : '',
      `ADR;TYPE=WORK:;;${safeVcf(p.address)};${safeVcf(p.district)};${safeVcf(p.city)};;`,
      `NOTE:${safeVcf('Cari: ' + p.code + ' | NACE: ' + p.nace + (p.vkn ? ' | VKN: ' + p.vkn : ''))}`,
      'END:VCARD'
    ].filter(Boolean);
    const blob = new Blob([lines.join('\r\n')], { type: 'text/vcard;charset=utf-8' });
    triggerDownload(blob, `${slugify(p.name || p.code || 'firma')}.vcf`);
  }

  async function handleSendPartyWebhook() {
    const party = getPartyFormData();
    const urlInput = $('partyWebhookUrlInput');
    const webhookUrl = urlInput ? urlInput.value.trim() : '';
    if (!webhookUrl || !/^https?:\/\//i.test(webhookUrl)) {
      alert('Lütfen geçerli bir ERP / CRM Webhook URL adresi girin (https://…).');
      return;
    }
    if (party.vkn && party.vkn.replace(/\D+/g, '').length === 10 && !party.vkn_verified) {
      alert('Girilen 10 haneli VKN, GİB Modulo-10 doğrulamasından geçemedi. Lütfen kontrol edin.');
      return;
    }
    try {
      localStorage.setItem('erp_webhook_url', webhookUrl);
    } catch (err) { console.debug(err); }

    const btn = $('partyWebhookBtn');
    const notice = $('partySuccessNotice');
    if (btn) {
      btn.disabled = true;
      btn.textContent = 'Gönderiliyor…';
    }
    try {
      if (turboConnected) {
        const res = await turboApi('erp/webhook', { webhook_url: webhookUrl, payload: party }, 12000);
        if (!res.ok) throw new Error(res.error || `HTTP ${res.status_code || 'Hata'}`);
      } else if (cloudApiConnected) {
        const cr = await fetch('/api/cloud/erp_webhook', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ webhook_url: webhookUrl, payload: party })
        });
        const cj = await cr.json().catch(() => ({}));
        if (!cr.ok || !cj.ok) throw new Error(cj.error || `HTTP ${cj.status_code || cr.status}`);
      } else {
        const r = await fetch(webhookUrl, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(party)
        });
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
      }
      if (notice) {
        notice.textContent = `✓ Cari kart (${party.code}) canlı ERP Webhook adresine başarıyla iletildi!`;
        notice.style.display = 'block';
      }
    } catch (err) {
      alert('ERP Webhook gönderim hatası: ' + (err.message || err));
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = '🔗 ERP Webhook Gönder';
      }
    }
  }

  function handleSaveParty() {
    const party = getPartyFormData();
    if (!party.name) {
      alert('Lütfen firma ünvanı girin.');
      return;
    }

    try {
      const stored = JSON.parse(localStorage.getItem('erp_parties') || '[]');
      stored.unshift(party);
      localStorage.setItem('erp_parties', JSON.stringify(stored));
      const notice = $('partySuccessNotice');
      notice.textContent = `✓ Cari kart (${party.code} - ${party.name}) yerel ERP veritabanına kaydedildi!`;
      notice.style.display = 'block';
    } catch (err) {
      alert('Kaydetme hatası: ' + err.message);
    }
  }

  function handleExportPartyJson() {
    const party = getPartyFormData();
    const blob = new Blob([JSON.stringify(party, null, 2)], { type: 'application/json' });
    const u = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = u;
    a.download = `${party.code || 'cari'}_erp_party.json`;
    a.click();
    URL.revokeObjectURL(u);
  }

  async function handleCopyParty() {
    const party = getPartyFormData();
    const text = [
      `Cari Kodu: ${party.code}`,
      `Firma: ${party.name}`,
      `Tür: ${party.type}`,
      `İl/İlçe: ${party.city} / ${party.district}`,
      `Adres: ${party.address}`,
      `Telefon: ${party.phone}`,
      `E-posta: ${party.email}`,
      `NACE: ${party.nace}`,
      `e-Fatura: ${party.efatura}`
    ].join('\n');

    try {
      await navigator.clipboard.writeText(text);
      alert('Cari kart panoya kopyalandı!');
    } catch {
      prompt('Kopyalamak için Ctrl+C / Cmd+C yapın:', text);
    }
  }

  // Wire Event Listeners
  function bindEvents() {
    // AppFlow V10.2 Navigation
    document.querySelectorAll('[data-open-workspace]').forEach(btn => {
      btn.addEventListener('click', () => {
        openWorkspace(btn.getAttribute('data-open-workspace'));
      });
    });

    $('flowHomeBtn').addEventListener('click', goHome);
    $('flowBackBtn').addEventListener('click', flowBack);
    $('headerSearchJumpBtn').addEventListener('click', () => openWorkspace('search'));
    $('headerExportJumpBtn').addEventListener('click', () => {
      if (activeWorkspace === 'tender_signals' && $('tsExportXlsxBtn')) {
        $('tsExportXlsxBtn').click();
        return;
      }
      if (activeWorkspace === 'commercial_buyers' && $('cbExportXlsxBtn')) {
        $('cbExportXlsxBtn').click();
        return;
      }
      if (['keyword_harvester', 'marketplace_harvester', 'maps_harvester'].includes(activeWorkspace) && $('kwExportXlsxBtn')) {
        $('kwExportXlsxBtn').click();
        return;
      }
      if (activeWorkspace !== 'search') {
        openWorkspace('search');
      }
      if ($('exportXlsxBtn')) $('exportXlsxBtn').click();
    });

    // Export Workspace buttons
    const expWsXlsx = $('exportWorkspaceXlsxBtn');
    if (expWsXlsx) expWsXlsx.addEventListener('click', handleExportXlsx);
    const expWsCsv = $('exportWorkspaceCsvBtn');
    if (expWsCsv) expWsCsv.addEventListener('click', handleExportCsv);
    const jumpSearch = $('jumpSearchFromExportBtn');
    if (jumpSearch) jumpSearch.addEventListener('click', () => openWorkspace('search'));

    // CT Logs buttons
    const ctBtn = $('ctQueryBtn');
    if (ctBtn) ctBtn.addEventListener('click', handleCtQuery);
    const ctInput = $('ctQueryInput');
    if (ctInput) {
      ctInput.addEventListener('keydown', e => {
        if (e.key === 'Enter') handleCtQuery();
      });
    }

    // Quick Party Dialog
    const quickClose = $('quickCloseBtn');
    if (quickClose) quickClose.addEventListener('click', () => $('quickPartyDialog').close());
    const partySave = $('partySaveBtn');
    if (partySave) partySave.addEventListener('click', handleSaveParty);
    const partyExportJson = $('partyExportJsonBtn');
    if (partyExportJson) partyExportJson.addEventListener('click', handleExportPartyJson);
    const partyCopy = $('partyCopyBtn');
    if (partyCopy) partyCopy.addEventListener('click', handleCopyParty);
    const partyWebhook = $('partyWebhookBtn');
    if (partyWebhook) partyWebhook.addEventListener('click', handleSendPartyWebhook);
    const partyVcard = $('partyVcardBtn');
    if (partyVcard) partyVcard.addEventListener('click', handleExportPartyVcard);

    const toggleMapBtn = $('toggleSearchMapBtn');
    if (toggleMapBtn) toggleMapBtn.addEventListener('click', toggleSearchMap);

    const liveMapsBtn = $('searchLiveMapsBtn');
    if (liveMapsBtn) {
      liveMapsBtn.addEventListener('click', async () => {
        if (!turboConnected) await probeTurboBridge(true);
        const f = currentFilters();
        const cityLabel = f.cityDisplay || f.city;
        const qTerm = f.sector || (f.naceCode ? naceToSectorHint(f.naceCode) : '');
        if (!qTerm || qTerm.length < 2) {
          setStatus('Canlı haritadan çekmek için Sektör/Firma kutusuna en az 2 karakter yazın.', 'Bilgi', false, null);
          if ($('sectorInput')) $('sectorInput').focus();
          return;
        }
        hasStartedSearch = true;
        liveMapsBtn.disabled = true;
        liveMapsBtn.textContent = '⏳ Harita Taranıyor…';
        const seqId = ++activeSearchSeq;
        const ctrl = new AbortController();
        try {
          const ok = await runTab1LiveMapsSearch(f, qTerm, cityLabel, ctrl.signal, seqId);
          if (!ok) {
            setStatus('Canlı haritalarda bu terim için ek kayıt bulunamadı; Anahtar Kelime Avcısını deneyebilirsiniz.', 'Bilgi', false, null);
          }
        } finally {
          liveMapsBtn.disabled = false;
          liveMapsBtn.textContent = '📍 Canlı Haritadan Çek';
        }
      });
    }

    // Enterprise Suite Navigation & Controls
    const taskbarHome = $('taskbarHomeBtn');
    if (taskbarHome) taskbarHome.addEventListener('click', goHome);

    const netsisSearch = $('netsisGlobalSearchInput');
    if (netsisSearch) {
      netsisSearch.addEventListener('keydown', e => {
        if (e.key === 'Enter') {
          const q = netsisSearch.value.trim();
          const naceM = q.match(/^(?:nace\s*)?(\d{2}(?:\.\d{1,2})*)$/i);
          const isDirectProcure = /\b(do[ğg]rudan\s*temin|direkt\s*al[ıi]m|22\/d|26dt|27dt|teklif\s*mektubu|piyasa\s*fiyat)\b/i.test(q);
          const isTenderOrSubcontract = /\b(ihale|toki|ta[şs]eron|alt\s*y[üu]klenici|m[üu]teahhit|tefri[şs]at|[şs]artname|ikn)\b/i.test(q);
          const isCommercialFitout = /\b(kahve\s*h[üu]cresi|kahve\s*k[öo][şs]esi|kar[şs][ıi]lama\s*banko|resepsiyon\s*banko|kongre\s*banko|kongre\s*stand)\b/i.test(q);
          const isDeptOrExec = /\b(sat[ıi]n\s*alma|sat[ıi]nalma|idari\s*i[şs]ler|tesis\s*y[öo]netim|mimari\s*proje|procurement|purchasing|ihracat|export|ithalat|insan\s*kaynaklar[ıi]|muhasebe|efatura|e-fatura|finans\s*m[üu]d|lojistik\s*m[üu]d|[üu]retim\s*m[üu]d|fabrika\s*m[üu]d|genel\s*m[üu]d|ceo|cfo|cto|teklif|ruhsatland[ıi]rma|klinik\s*ara[şs]t[ıi]rma)\b/i.test(q);
          if (isDirectProcure) {
            if ($('tsCategorySelect')) $('tsCategorySelect').value = 'dogrudan_temin_direkt';
            if ($('tsSearchInput')) $('tsSearchInput').value = '';
            openWorkspace('tender_signals');
            if ($('tsSearchBtn')) $('tsSearchBtn').click();
          } else if (isTenderOrSubcontract) {
            if ($('tsSearchInput')) $('tsSearchInput').value = q;
            openWorkspace('tender_signals');
            if ($('tsSearchBtn')) $('tsSearchBtn').click();
          } else if (isCommercialFitout) {
            if ($('cbSearchInput')) $('cbSearchInput').value = '';
            if ($('cbProductSelect')) {
              $('cbProductSelect').value = /banko/i.test(q) ? 'karsilama_bankosu' : (/kongre/i.test(q) ? 'kongre_fuar_stand' : 'kahve_hucresi');
            }
            openWorkspace('commercial_buyers');
          } else if (naceM) {
            if ($('sectorInput')) $('sectorInput').value = '';
            if ($('naceInput')) $('naceInput').value = naceM[1];
            openWorkspace('search');
            handleSearch();
          } else if (q && isDeptOrExec && $('kwInput') && $('kwHarvestBtn')) {
            $('kwInput').value = q;
            openWorkspace('keyword_harvester');
            $('kwHarvestBtn').click();
          } else {
            if ($('naceInput')) $('naceInput').value = '';
            if (q && $('sectorInput')) $('sectorInput').value = q;
            openWorkspace('search');
            handleSearch();
          }
        }
      });
    }

    const quickLauncher = $('tileQuickPartyLauncher');
    if (quickLauncher) {
      quickLauncher.addEventListener('click', () => {
        openQuickPartyModal(null, currentFilters());
      });
    }

    const ribbonQP = $('ribbonQuickParty');
    if (ribbonQP) {
      ribbonQP.addEventListener('click', () => {
        openQuickPartyModal(null, currentFilters());
      });
    }

    const tileMap = $('tileMapLauncher');
    if (tileMap) {
      tileMap.addEventListener('click', () => {
        openWorkspace('search');
        if (typeof toggleSearchMap === 'function') {
          toggleSearchMap();
        }
      });
    }

    const tileNace = $('tileNaceLauncher');
    if (tileNace) {
      tileNace.addEventListener('click', () => {
        openWorkspace('search');
        if ($('sectorInput')) $('sectorInput').value = '';
        if ($('naceInput')) {
          $('naceInput').focus();
          $('naceInput').select();
        }
      });
    }

    document.querySelectorAll('#kwModeSwitchBar [data-kw-mode]').forEach(btn => {
      btn.addEventListener('click', () => {
        const modeKey = btn.getAttribute('data-kw-mode');
        if (modeKey) openWorkspace(modeKey, false);
      });
    });

    const openSalesDeskBtn = $('cbOpenSalesDeskBtn');
    if (openSalesDeskBtn) {
      openSalesDeskBtn.addEventListener('click', () => {
        const salesTile = $('sales-launch');
        if (salesTile) salesTile.click();
      });
    }

    const naceInputEl = $('naceInput');
    if (naceInputEl) {
      naceInputEl.addEventListener('keydown', e => {
        if (e.key === 'Enter') {
          currentOffset = 0;
          executeSearch(true);
        }
      });
    }

    const addShortcut = $('btnAddShortcut');
    if (addShortcut) {
      addShortcut.addEventListener('click', () => {
        openWorkspace('search');
      });
    }

    function updateTaskbarClock() {
      const el = $('taskbarClock');
      if (!el) return;
      const now = new Date();
      el.textContent = now.toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' });
    }
    updateTaskbarClock();
    setInterval(updateTaskbarClock, 15000);

    // Export Country/City Sync
    if ($('exportCountrySelect')) {
      $('exportCountrySelect').addEventListener('change', () => {
        populateCitiesForCountry($('exportCountrySelect').value, $('exportCitySelect'), $('exportCityCustomInput'), true);
      });
    }
    if ($('exportCitySelect')) {
      $('exportCitySelect').addEventListener('change', () => {
        if ($('exportCityCustomInput')) {
          $('exportCityCustomInput').hidden = ($('exportCitySelect').value !== '__custom__');
        }
      });
    }

    // Enrich Workspace
    const enrichStart = $('enrichStartBtn');
    if (enrichStart) enrichStart.addEventListener('click', handleEnrich);
    const enrichPause = $('enrichPauseBtn');
    if (enrichPause) enrichPause.addEventListener('click', handleTogglePause);
    $('countrySelect').addEventListener('change', () => {
      const countryVal = $('countrySelect').value || 'Türkiye';
      populateCitiesForCountry(countryVal, $('citySelect'), $('cityCustomInput'), true, true);
      const activeCity = resolveSelectedCity(countryVal, $('citySelect'), $('cityCustomInput'));
      populateDistricts(countryVal === 'Türkiye' && activeCity !== '__all__' ? activeCity : '');
      currentOffset = 0;
      hasStartedSearch = false;
      resetResultsView();
    });

    $('citySelect').addEventListener('change', () => {
      const countryVal = $('countrySelect').value || 'Türkiye';
      const isCustom = $('citySelect').value === '__custom__';
      if ($('cityCustomInput')) {
        $('cityCustomInput').hidden = !isCustom;
        if (isCustom) $('cityCustomInput').focus();
      }
      const activeCity = resolveSelectedCity(countryVal, $('citySelect'), $('cityCustomInput'));
      populateDistricts(countryVal === 'Türkiye' && activeCity !== '__all__' ? activeCity : '');
      $('districtSelect').value = '';
      currentOffset = 0;
      hasStartedSearch = false;
      resetResultsView();
    });

    $('cityCustomInput').addEventListener('input', () => {
      currentOffset = 0;
      hasStartedSearch = false;
      resetResultsView();
    });

    $('cityCustomInput').addEventListener('keydown', e => {
      if (e.key === 'Enter') {
        e.preventDefault();
        currentOffset = 0;
        executeSearch(true);
      }
    });

    $('districtSelect').addEventListener('change', () => {
      currentOffset = 0;
      if (hasStartedSearch) executeSearch(false);
    });

    $('contactModeSelect').addEventListener('change', () => {
      currentOffset = 0;
      if (hasStartedSearch) executeSearch(false);
    });

    document.querySelectorAll('.summary-metrics [data-contact-filter]').forEach(btn => {
      btn.addEventListener('click', () => {
        const targetMode = btn.getAttribute('data-contact-filter') || 'all';
        const sel = $('contactModeSelect');
        if (!sel) return;
        sel.value = (sel.value === targetMode && targetMode !== 'all') ? 'all' : targetMode;
        currentOffset = 0;
        if (hasStartedSearch) executeSearch(false);
      });
    });

    let sectorDebounce = null;
    $('sectorInput').addEventListener('input', () => {
      if (!hasStartedSearch) return;
      const f = currentFilters();
      const isCachedLocalShard = f.country === 'Türkiye' && !turboConnected && f.city !== '__all__' && shardCache.has(slugify(f.city));
      if (!isCachedLocalShard) return;
      clearTimeout(sectorDebounce);
      sectorDebounce = setTimeout(() => {
        currentOffset = 0;
        executeSearch(false);
      }, 250);
    });

    $('sectorInput').addEventListener('keydown', e => {
      if (e.key === 'Enter') {
        e.preventDefault();
        currentOffset = 0;
        executeSearch(true);
      }
    });

    let quickDebounce = null;
    $('quickSearchInput').addEventListener('input', () => {
      if (!hasStartedSearch) return;
      clearTimeout(quickDebounce);
      quickDebounce = setTimeout(() => {
        currentOffset = 0;
        executeSearch(false);
      }, 160);
    });

    $('searchBtn').addEventListener('click', () => {
      currentOffset = 0;
      executeSearch(true);
    });

    $('enrichBtn').addEventListener('click', handleEnrich);
    const kpiGoodBtn = $('kpiGoodFeedbackBtn');
    if (kpiGoodBtn) {
      kpiGoodBtn.addEventListener('click', () => {
        const sel = $('feedbackFilterSelect');
        if (!sel) return;
        sel.value = sel.value === 'good' ? 'all' : 'good';
        currentOffset = 0;
        if (hasStartedSearch) executeSearch(false);
      });
    }
    const feedbackFilterSel = $('feedbackFilterSelect');
    if (feedbackFilterSel) {
      feedbackFilterSel.addEventListener('change', () => {
        currentOffset = 0;
        if (hasStartedSearch) executeSearch(false);
      });
    }
    const sortFeedbackBtn = $('sortFeedbackBtn');
    if (sortFeedbackBtn) {
      sortFeedbackBtn.addEventListener('click', () => {
        feedbackSortActive = !feedbackSortActive;
        sortFeedbackBtn.classList.toggle('is-active', feedbackSortActive);
        sortFeedbackBtn.textContent = feedbackSortActive ? 'Kalite Sıralı ✓' : 'Kaliteye Göre Sırala';
        currentOffset = 0;
        if (hasStartedSearch) executeSearch(false);
      });
    }
    document.querySelectorAll('[data-trigger-click]').forEach(trig => {
      trig.addEventListener('click', () => {
        const targetId = trig.getAttribute('data-trigger-click');
        const targetEl = targetId ? $(targetId) : null;
        if (targetEl) targetEl.click();
      });
    });
    const partyFormEl = $('partyForm');
    if (partyFormEl) partyFormEl.addEventListener('submit', e => e.preventDefault());

    $('exportXlsxBtn').addEventListener('click', handleExportXlsx);
    $('exportCsvBtn').addEventListener('click', handleExportCsv);

    const verifySmtpBtn = $('verifySmtpBatchBtn');
    if (verifySmtpBtn) verifySmtpBtn.addEventListener('click', handleSmtpBatchVerify);
    const crmExportBtn = $('exportCrmHtmlBtn');
    if (crmExportBtn) crmExportBtn.addEventListener('click', () => handleV8ExportDownload(false));
    const bundleExportBtn = $('exportBundleBtn');
    if (bundleExportBtn) bundleExportBtn.addEventListener('click', () => handleV8ExportDownload(true));
    const pdfExtBtn = $('pdfExtractBtn');
    if (pdfExtBtn) pdfExtBtn.addEventListener('click', handlePdfExtract);
    const naceClsBtn = $('naceClassifyBtn');
    if (naceClsBtn) naceClsBtn.addEventListener('click', handleNaceClassify);

    const splinkBtn = $('splinkDedupBtn');
    if (splinkBtn) splinkBtn.addEventListener('click', handleSplinkDedup);
    const rfBtn = $('rapidFuzzBtn');
    if (rfBtn) rfBtn.addEventListener('click', handleRapidFuzzRank);
    const singleCrawlBtn = $('singleCrawlBtn');
    if (singleCrawlBtn) singleCrawlBtn.addEventListener('click', handleSingleCrawl);
    const singleCrawlInput = $('singleCrawlUrlInput');
    if (singleCrawlInput) {
      singleCrawlInput.addEventListener('keydown', e => {
        if (e.key === 'Enter') handleSingleCrawl();
      });
    }
    const h3Btn = $('h3ScanBtn');
    if (h3Btn) h3Btn.addEventListener('click', handleH3ClusterScan);
    const refDuckDb = $('refreshDuckDbBtn');
    if (refDuckDb) refDuckDb.addEventListener('click', () => loadDuckDbAnalytics(true));
    const testOverture = $('testOvertureBtn');
    if (testOverture) testOverture.addEventListener('click', handleOvertureTestSync);
    const retryBridge = $('retryLocalBridgeBtn');
    if (retryBridge) {
      retryBridge.addEventListener('click', async () => {
        retryBridge.disabled = true;
        retryBridge.textContent = '🔌 Bağlanıyor…';
        try {
          const ok = await probeTurboBridge('explicit_local');
          if (ok) {
            setStatus('Yerel 9/9 Pro Motor (127.0.0.1:8765) köprüsü başarıyla bağlandı!', 'Turbo Aktif', false, null);
          } else {
            setStatus('127.0.0.1:8765 yerel servisine ulaşılamadı. Servisi başlattığınızdan ve tarayıcı adres çubuğunda Yerel Ağ Erişimi izni verdiğinizden emin olun veya "127.0.0.1:8765 Doğrudan Aç" butonunu kullanın.', 'Bağlantı Yok', true, null);
          }
        } finally {
          retryBridge.disabled = false;
          retryBridge.textContent = '🔌 Yerel Motoru Tekrar Bağla';
        }
      });
    }

    $('prevPageBtn').addEventListener('click', () => {
      currentOffset = Math.max(0, currentOffset - PAGE_SIZE);
      executeSearch(false);
    });

    $('nextPageBtn').addEventListener('click', () => {
      currentOffset += PAGE_SIZE;
      executeSearch(false);
    });

    initKeywordHarvester();
  }

  // =========================================================================
  // Tier-0 Streaming Keyword Contact Harvester (Phase 1 Instant + Phase 2 Live)
  // =========================================================================
  function initKeywordHarvester() {
    const kwInput = $('kwInput');
    const harvestBtn = $('kwHarvestBtn');
    if (!kwInput || !harvestBtn) return;

    const kwScope = $('kwScopeSelect');
    const kwCountry = $('kwCountrySelect');
    const kwCity = $('kwCityInput');
    const kwLimit = $('kwLimitSelect');
    const stopBtn = $('kwStopStreamBtn');
    const discoverMoreBtn = $('kwDiscoverMoreBtn');
    const copyEmailsBtn = $('kwCopyEmailsBtn');
    const copyPhonesBtn = $('kwCopyPhonesBtn');
    const exportXlsxBtn = $('kwExportXlsxBtn');
    const exportCsvBtn = $('kwExportCsvBtn');
    const quickFilter = $('kwQuickFilter');
    const prevBtn = $('kwPrevPageBtn');
    const nextBtn = $('kwNextPageBtn');
    const pageInfo = $('kwPageInfo');
    const resultsBody = $('kwResultsBody');
    const progressFill = $('kwProgressFill');
    const streamStatus = $('kwStreamStatus');
    const elapsedTag = $('kwElapsedTag');
    const sourcesTag = $('kwSourcesTag');

    const KW_PAGE_SIZE = 100;
    const state = {
      keyword: '',
      records: [],
      crawlQueue: [],
      sourcesUsed: [],
      kpiFilter: 'all',
      mktRegion: 'both',
      mktPlatforms: [],
      compound: null,
      textFilter: '',
      page: 0,
      abortCtrl: null,
      activeJobId: '',
      running: false,
      lastElapsedMs: 0,
    };

    function applyEnterpriseChips(ent, fw, dlq) {
      const setChip = (key, ok, label) => {
        const elChip = document.querySelector(`[data-ent-chip="${key}"]`);
        if (!elChip) return;
        elChip.textContent = label;
        elChip.className = `kw-ent-chip ${ok ? 'is-ok' : 'is-warn'}`;
      };
      if (!ent) return;
      setChip('redis', Boolean(ent.redis_active), `Redis SSE: ${ent.redis_active ? 'Canlı' : 'Bellek'}`);
      const fwCnt = (fw && (fw.postgres_companies || fw.flywheel_total_upserts)) || 0;
      setChip('postgres', Boolean(ent.postgres_active), `Flywheel: ${ent.postgres_active ? fmt(fwCnt) + ' Kurum' : 'SQLite'}`);
      setChip('n8n', Boolean(ent.n8n_active), `n8n DAG: ${ent.n8n_active ? 'Aktif' : 'Yerel'}`);
      setChip('crawl4ai', Boolean(ent.crawl4ai_spa_active), `Crawl4AI SPA: ${ent.crawl4ai_spa_active ? 'Aktif' : 'Kapalı'}`);
      setChip('maps', ent.maps_engines_active !== false, `Harita Motoru: ${ent.maps_browser_engines_active ? 'Yandex+Bing+OSM' : 'OSM+Nominatim'}`);
      const mktCnt = Number(ent.marketplace_platforms_count || 26);
      setChip('marketplaces', ent.marketplace_engines_active !== false, `Pazaryerleri: ${fmt(mktCnt)} Platform`);
      setChip('gliner', Boolean(ent.gliner_model_warm || ent.gliner_package_available), `GLiNER NER: ${ent.gliner_model_warm ? 'Hazır' : (ent.gliner_package_available ? 'Yüklenir' : 'Regex')}`);
      setChip('reacher', Boolean(ent.reacher_smtp_active), `Reacher SMTP: ${ent.reacher_smtp_active ? (ent.reacher_fcrdns_host || 'Açık') : 'DNS MX'}`);
      const dlqN = (dlq && dlq.total) || 0;
      setChip('dlq', dlqN === 0, `DLQ: ${fmt(dlqN)}`);
    }

    async function refreshEnterpriseStatus() {
      if (!turboConnected) return;
      try {
        const st = await turboApi('keyword/enterprise_status', undefined, 3500);
        if (st && st.enterprise) applyEnterpriseChips(st.enterprise, st.flywheel, st.dlq);
      } catch (err) { console.debug(err); }
    }

    const esc = s => String(s == null ? '' : s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');

    const safeHttpUrl = u => {
      const s = String(u || '').trim();
      return /^https?:\/\//i.test(s) ? s : '';
    };

    function leadKey(rec) {
      const dom = String(rec.domain || '').toLowerCase().replace(/^www\./, '').trim();
      if (dom && dom !== 'linkedin.com' && dom !== 'github.com') return 'dom:' + dom;
      return 'name:' + fold(rec.company_name || '').slice(0, 64);
    }

    function mergeBatchIntoRecords(newRows) {
      if (!Array.isArray(newRows) || !newRows.length) return 0;
      const map = new Map();
      const phoneMap = new Map();
      const registerPhones = rec => {
        for (const p of (rec.phone_numbers || [])) {
          if (p) phoneMap.set(String(p), rec);
        }
      };
      for (const r of state.records) {
        map.set(leadKey(r), r);
        registerPhones(r);
      }
      let addedOrUpdated = 0;

      for (const nr of newRows) {
        const k = leadKey(nr);
        let cur = map.get(k);
        if (!cur) {
          for (const p of (nr.phone_numbers || [])) {
            if (p && phoneMap.has(String(p))) { cur = phoneMap.get(String(p)); break; }
          }
        }
        if (!cur) {
          map.set(k, nr);
          registerPhones(nr);
          state.records.unshift(nr);
          addedOrUpdated++;
        } else {
          const emailSet = new Set((cur.emails || []).filter(isUsableCommercialEmail));
          for (const e of (nr.emails || [])) {
            if (isUsableCommercialEmail(e)) emailSet.add(e);
          }
          cur.emails = prioritizeProcurementEmails(Array.from(emailSet), cur.website || nr.website);

          const edMap = new Map((cur.email_details || []).filter(x => isUsableCommercialEmail(x.email)).map(x => [x.email, x]));
          for (const ed of (nr.email_details || [])) {
            if (!isUsableCommercialEmail(ed.email)) continue;
            const old = edMap.get(ed.email);
            if (!old || ed.smtp_status === 'deliverable' || !old.mx_provider) edMap.set(ed.email, ed);
          }
          cur.email_details = Array.from(edMap.values());

          const phSet = new Set(cur.phone_numbers || []);
          for (const p of (nr.phone_numbers || [])) phSet.add(p);
          cur.phone_numbers = Array.from(phSet);

          const waSet = new Set(cur.whatsapp_urls || []);
          for (const w of (nr.whatsapp_urls || [])) waSet.add(w);
          cur.whatsapp_urls = Array.from(waSet);

          const dmMap = new Map((cur.decision_makers || []).map(d => [String(d.name || '').toLowerCase(), d]));
          for (const dm of (nr.decision_makers || [])) {
            const dk = String(dm.name || '').toLowerCase();
            if (dk && !dmMap.has(dk)) dmMap.set(dk, dm);
          }
          cur.decision_makers = Array.from(dmMap.values());

          const stSet = new Set(cur.waterfall_stages || []);
          for (const st of (nr.waterfall_stages || [])) stSet.add(st);
          cur.waterfall_stages = Array.from(stSet);

          cur.corporate_ids = Object.assign({}, cur.corporate_ids || {}, nr.corporate_ids || {});
          cur.relevance_score = Math.max(Number(cur.relevance_score || 0), Number(nr.relevance_score || 0));
          if (!cur.website && nr.website) cur.website = nr.website;
          registerPhones(cur);
          addedOrUpdated++;
        }
      }
      state.records.sort((a, b) => {
        const ea = Array.isArray(a.match_reasons) && a.match_reasons.includes('Birebir Marka Eşleşmesi') ? 0 : 1;
        const eb = Array.isArray(b.match_reasons) && b.match_reasons.includes('Birebir Marka Eşleşmesi') ? 0 : 1;
        if (ea !== eb) return ea - eb;
        return Number(b.relevance_score || 0) - Number(a.relevance_score || 0);
      });
      return addedOrUpdated;
    }

    function getFilteredRecords() {
      const q = fold(state.textFilter);
      return state.records.filter(r => {
        const hasPh = (r.phone_numbers || []).length > 0;
        const hasEm = (r.emails || []).length > 0;
        const hasDm = (r.decision_makers || []).length > 0;
        const hasWa = (r.whatsapp_urls || []).length > 0;
        const eds = r.email_details || [];
        const hasSmtp = eds.some(ed => ed.smtp_status === 'deliverable');
        const hasDept = eds.some(ed => String(ed.role || '').startsWith('🎯') || String(ed.role || '').startsWith('👤'));
        const isTr = String(r.country || '').toLowerCase().includes('türkiye') || (r.phone_numbers || []).some(p => String(p).startsWith('+90'));

        if (state.kpiFilter === 'has_phone' && !hasPh) return false;
        if (state.kpiFilter === 'has_email' && !hasEm) return false;
        if (state.kpiFilter === 'has_both' && !(hasPh && hasEm)) return false;
        if (state.kpiFilter === 'has_wa' && !hasWa) return false;
        if (state.kpiFilter === 'has_dm' && !hasDm) return false;
        if (state.kpiFilter === 'smtp_ok' && !eds.some(ed => ed.smtp_status === 'deliverable' || ed.smtp_status === 'resolved_verified')) return false;
        if (state.kpiFilter === 'has_mkt' && !(r.storefront_url || r.marketplace_platform)) return false;
        if (state.kpiFilter === 'dept_email' && !hasDept) return false;
        if (state.kpiFilter === 'tr_only' && !isTr) return false;
        if (state.kpiFilter === 'intl_only' && isTr) return false;

        if (q) {
          const blob = fold([
            r.company_name,
            r.city,
            r.country,
            r.website,
            r.marketplace_platform,
            r.storefront_url,
            (r.emails || []).join(' '),
            (r.phone_numbers || []).join(' '),
            (r.decision_makers || []).map(d => `${d.name} ${d.title}`).join(' '),
          ].join(' '));
          if (!blob.includes(q)) return false;
        }
        return true;
      });
    }

    function updateKpis() {
      const emSet = new Set();
      const phSet = new Set();
      let both = 0;
      let wa = 0;
      let dm = 0;
      let dept = 0;
      let smtp = 0;
      let mkt = 0;
      let tr = 0;

      for (const r of state.records) {
        const rsEm = r.emails || [];
        const rsPh = r.phone_numbers || [];
        for (const e of rsEm) emSet.add(e);
        for (const p of rsPh) phSet.add(p);
        if (rsEm.length && rsPh.length) both++;
        if ((r.whatsapp_urls || []).length) wa++;
        if ((r.decision_makers || []).length) dm += r.decision_makers.length;
        const eds = r.email_details || [];
        if (eds.some(ed => ed.smtp_status === 'deliverable' || ed.smtp_status === 'resolved_verified')) smtp++;
        if (r.storefront_url || r.marketplace_platform) mkt++;
        if (eds.some(ed => String(ed.role || '').startsWith('🎯') || String(ed.role || '').startsWith('👤'))) dept++;
        if (String(r.country || '').toLowerCase().includes('türkiye') || rsPh.some(p => String(p).startsWith('+90'))) tr++;
      }

      if ($('kwKpiTotal')) $('kwKpiTotal').textContent = fmt(state.records.length);
      if ($('kwKpiPhones')) $('kwKpiPhones').textContent = fmt(phSet.size);
      if ($('kwKpiEmails')) $('kwKpiEmails').textContent = fmt(emSet.size);
      if ($('kwKpiBoth')) $('kwKpiBoth').textContent = fmt(both);
      if ($('kwKpiWhatsapp')) $('kwKpiWhatsapp').textContent = fmt(wa);
      if ($('kwKpiExecs')) $('kwKpiExecs').textContent = fmt(dm);
      if ($('kwKpiDeptEmails')) $('kwKpiDeptEmails').textContent = fmt(dept);
      if ($('kwKpiSmtp')) $('kwKpiSmtp').textContent = fmt(smtp);
      if ($('kwKpiMarketplaces')) $('kwKpiMarketplaces').textContent = fmt(mkt);
      if ($('kwKpiTr')) $('kwKpiTr').textContent = fmt(tr);
      if ($('kwKpiIntl')) $('kwKpiIntl').textContent = fmt(Math.max(0, state.records.length - tr));
    }

    function renderTable() {
      const filtered = getFilteredRecords();
      const totalPages = Math.max(1, Math.ceil(filtered.length / KW_PAGE_SIZE));
      if (state.page >= totalPages) state.page = totalPages - 1;
      if (state.page < 0) state.page = 0;

      const start = state.page * KW_PAGE_SIZE;
      const slice = filtered.slice(start, start + KW_PAGE_SIZE);
      if (pageInfo) pageInfo.textContent = `Sayfa ${state.page + 1} / ${totalPages} (${fmt(filtered.length)} kayıt)`;
      if (prevBtn) prevBtn.disabled = state.page <= 0;
      if (nextBtn) nextBtn.disabled = state.page >= totalPages - 1;

      if (!slice.length) {
        resultsBody.innerHTML = '<tr><td colspan="8" style="text-align:center; padding:26px; color:var(--muted)">Eşleşen kayıt bulunamadı. Filtreyi temizleyin veya farklı anahtar kelime deneyin.</td></tr>';
        return;
      }

      const rowsHtml = slice.map((r, i) => {
        const dms = (r.decision_makers || []).slice(0, 4).map(d =>
          `<div class="kw-dm-chip">${esc(d.name)} · <small>${esc(d.title)}</small>${d.source && String(d.source).includes('GLiNER') ? ' <small>[AI]</small>' : ''}</div>`
        ).join('');
        const phMetaMap = new Map((r.phone_details || []).map(x => [x.e164, x]));
        const phones = (r.phone_numbers || []).slice(0, 5).map(p => {
          const pm = phMetaMap.get(p) || {};
          const chTag = pm.channel === 'direct_mobile' ? ' <small style="color:#065f46">[Mobil]</small>' : '';
          return `<div><a href="tel:${esc(p)}">${esc(p)}</a>${chTag}</div>`;
        }).join('');
        const was = (r.whatsapp_urls || []).slice(0, 2).map(w => {
          const sw = safeHttpUrl(w);
          return sw ? `<a class="badge mx-ok" href="${esc(sw)}" target="_blank" rel="noopener">WhatsApp</a>` : '';
        }).join(' ');
        const eds = r.email_details || [];
        const edMap = new Map(eds.map(x => [String(x.email || '').toLowerCase(), x]));
        const emails = prioritizeProcurementEmails(r.emails || [], r.website).slice(0, 6).map(em => {
          const meta = edMap.get(em) || {};
          const mxOk = meta.has_mx || meta.mx_valid || meta.smtp_status === 'mx_valid';
          const smtpTag = meta.smtp_status === 'deliverable'
            ? ' <span class="badge mx-ok">✓ SMTP</span>'
            : (meta.smtp_status === 'resolved_verified'
              ? ' <span class="badge mx-ok">⚡ Catch-All Çözüldü</span>'
              : (mxOk ? ` <span class="badge">MX${meta.auth_grade ? ' ' + esc(meta.auth_grade) : ''}</span>` : ''));
          const procBadge = isProcurementEmail(em)
            ? ' <span class="badge proc-mail">🎯 Satın Alma</span>'
            : '';
          const roleTag = (!procBadge && meta.role) ? ` <small style="color:var(--muted)">(${esc(meta.role)})</small>` : '';
          return `<div><a href="mailto:${esc(em)}">${esc(em)}</a>${procBadge}${smtpTag}${roleTag}</div>`;
        }).join('');
        const stages = (r.waterfall_stages || [r.source_channel || '']).filter(Boolean).slice(0, 3).map(st =>
          `<span class="kw-stage-chip">${esc(st)}</span>`
        ).join('');
        const wsUrl = safeHttpUrl(r.website);
        const wsHtml = wsUrl ? `<a href="${esc(wsUrl)}" target="_blank" rel="noopener">${esc(r.domain || wsUrl)}</a>` : '';
        const storeUrl = safeHttpUrl(r.storefront_url);
        const mktIcon = r.marketplace_platform === 'Sahibinden'
          ? '🏪 Sahibinden Mağaza'
          : (r.marketplace_platform === 'Sahibinden Hizmetler'
            ? '🛠️ Sahibinden Hizmetler'
            : `🛒 ${r.marketplace_platform || 'Mağaza'}`);
        const mktHtml = (r.marketplace_platform || storeUrl)
          ? `<div style="margin-top:4px">${storeUrl ? `<a class="kw-stage-chip" href="${esc(storeUrl)}" target="_blank" rel="noopener">${esc(mktIcon)}</a>` : `<span class="kw-stage-chip">${esc(mktIcon)}</span>`}</div>`
          : '';
        const cids = r.corporate_ids || {};
        const cidParts = ['vkn', 'mersis', 'eu_vat', 'lei', 'wikidata_qid'].filter(k => cids[k]).map(k => `${k.toUpperCase()}: ${esc(cids[k])}`);
        const cidHtml = cidParts.length ? `<div style="margin-top:4px; font-size:11px; color:var(--muted)">${cidParts.join(' · ')}</div>` : '';
        const locLabel = [r.district, r.city, r.country].filter(Boolean).join(', ') || '—';

        return `<tr>
          <td>${start + i + 1}</td>
          <td><strong>${esc(r.company_name)}</strong>${r.category ? `<div><small style="color:var(--muted)">${esc(r.category)}</small></div>` : ''}</td>
          <td><span class="badge">${esc(r.relevance_score || 0)}</span><div style="margin-top:4px">${stages}</div></td>
          <td>${dms || '<span style="color:var(--muted)">—</span>'}</td>
          <td>${esc(locLabel)}</td>
          <td>${phones || '<span style="color:var(--muted)">—</span>'}<div style="margin-top:4px">${was}</div></td>
          <td>${emails || '<span style="color:var(--muted)">—</span>'}</td>
          <td>${wsHtml || (mktHtml ? '' : '<span style="color:var(--muted)">—</span>')}${mktHtml}${cidHtml}</td>
        </tr>`;
      }).join('');

      resultsBody.innerHTML = rowsHtml;
    }

    function getEffectiveMktSelection() {
      const plats = Array.isArray(state.mktPlatforms) && state.mktPlatforms.length ? state.mktPlatforms.slice() : null;
      if (!plats) {
        const regs = state.mktRegion === 'tr' ? ['tr'] : (state.mktRegion === 'global' ? ['global'] : ['tr', 'global']);
        return { regions: regs, platforms: null };
      }
      const regSet = new Set();
      document.querySelectorAll('[data-mkt-platform].is-active').forEach(el => {
        const rg = el.getAttribute('data-mkt-plat-region');
        if (rg === 'tr' || rg === 'global') regSet.add(rg);
      });
      const regs = regSet.size ? Array.from(regSet) : (state.mktRegion === 'tr' ? ['tr'] : (state.mktRegion === 'global' ? ['global'] : ['tr', 'global']));
      return { regions: regs, platforms: plats };
    }

    function setUiRunning(running, pct = 0, msg = '') {
      state.running = running;
      harvestBtn.disabled = running;
      const idleLabel = activeWorkspace === 'marketplace_harvester'
        ? '🛒 Pazaryeri İşletmelerini Tara'
        : '⚡ Tüm Motorlarla Tara';
      harvestBtn.textContent = running ? '⏳ Taranıyor…' : idleLabel;
      if (stopBtn) stopBtn.hidden = !running;
      if (progressFill) progressFill.style.width = `${Math.max(0, Math.min(100, pct))}%`;
      if (msg && streamStatus) streamStatus.textContent = msg;
      const strip = $('kwStreamStrip');
      if (strip) strip.hidden = !(running || msg);
    }

    async function clientFallbackShardSearch(kw) {
      await ensureManifestLoaded();
      const shardsObj = (manifest && manifest.shards) || {};
      const slugs = Object.keys(shardsObj);
      const qFold = fold(kw);
      const tokens = qFold.split(/\s+/).filter(t => t.length >= 2);
      const found = [];
      for (const slug of slugs.slice(0, 35)) {
        if (state.abortCtrl && state.abortCtrl.signal.aborted) break;
        try {
          const ds = await loadCdnShard(slug, state.abortCtrl ? state.abortCtrl.signal : null);
          const rows = ds.rawRows || [];
          for (let i = 0; i < rows.length; i++) {
            const rec = materializeTuple(ds, rows[i]);
            const blob = fold(`${rec.name} ${rec.category} ${(rec.emails || []).join(' ')} ${rec.website}`);
            if (tokens.some(tk => blob.includes(tk)) && ((rec.emails || []).length || (rec.phones || []).length)) {
              found.push({
                company_name: rec.name,
                website: rec.website || '',
                domain: String(rec.website || '').replace(/^https?:\/\/(www\.)?/i, '').split('/')[0],
                country: ds.country || 'Türkiye',
                city: ds.city || '',
                category: rec.category || kw,
                phone_numbers: rec.phones || [],
                whatsapp_urls: detectWhatsapp(rec.phones || []),
                emails: rec.emails || [],
                email_details: (rec.emails || []).map(e => ({ email: e, role: 'Kurumsal', provider: 'CDN Parça', mx_valid: true, smtp_status: 'unknown' })),
                decision_makers: [],
                corporate_ids: {},
                waterfall_stages: ['CDN İstemci Yedeği'],
                relevance_score: 70,
                matched_keyword: kw,
              });
              if (found.length >= 400) break;
            }
          }
          if (found.length >= 400) break;
        } catch {
          // Ignore single shard error
        }
      }
      return found;
    }

    async function streamEnrichQueue(queueItems, opts, signal) {
      if (!queueItems.length || !turboConnected) return;
      const batchSize = 16;
      const totalBatches = Math.min(4, Math.ceil(queueItems.length / batchSize));
      let processed = 0;

      for (let b = 0; b < totalBatches; b++) {
        if (signal.aborted) break;
        const slice = queueItems.slice(b * batchSize, (b + 1) * batchSize);
        if (!slice.length) break;
        const pct = 35 + Math.round(((b + 0.5) / totalBatches) * 60);
        setUiRunning(true, pct, `Faz 2 Canlı Web + PDF + SMTP Akışı: Parti ${b + 1}/${totalBatches} (${slice.length} kurumsal site taranıyor)…`);

        try {
          const res = await turboApi('keyword/enrich_batch', {
            keyword: state.keyword,
            targets: slice,
            scope: opts.scope,
            country: opts.country,
            use_permutation_smtp: opts.usePermSmtp,
            verify_mx: opts.verifyMx,
          }, 16000, signal);

          processed += slice.length;
          if (res && Array.isArray(res.records) && res.records.length) {
            mergeBatchIntoRecords(res.records);
            updateKpis();
            renderTable();
          }
        } catch (err) {
          if (signal.aborted || err.name === 'AbortError') break;
        }
      }
      return processed;
    }

    async function consumeSseJobStream(jobId, signal) {
      const res = await authedLocalFetch(`${LOCAL_API}/api/keyword/stream?job_id=${encodeURIComponent(jobId)}`, {
        method: 'GET',
        signal,
      });
      if (!res.ok || !res.body) throw new Error(`SSE HTTP ${res.status}`);
      const reader = res.body.getReader();
      const decoder = new TextDecoder('utf-8');
      let buf = '';
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        let splitIdx;
        while ((splitIdx = buf.indexOf('\n\n')) !== -1) {
          const chunk = buf.slice(0, splitIdx);
          buf = buf.slice(splitIdx + 2);
          let evName = 'message';
          const dataLines = [];
          for (const line of chunk.split('\n')) {
            if (line.startsWith('event:')) evName = line.slice(6).trim();
            else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim());
          }
          if (!dataLines.length) continue;
          let parsed = {};
          try { parsed = JSON.parse(dataLines.join('\n')); } catch { continue; }
          if (evName === 'progress') {
            setUiRunning(true, Number(parsed.pct || 40), parsed.message || 'Canlı akış çalışıyor…');
          } else if (evName === 'batch') {
            if (Array.isArray(parsed.records) && parsed.records.length) {
              mergeBatchIntoRecords(parsed.records);
              updateKpis();
              renderTable();
            }
            if (parsed.dlq) applyEnterpriseChips({ ...(state.lastEnt || {}), dlq: parsed.dlq }, parsed.flywheel, parsed.dlq);
          } else if (evName === 'complete') {
            if (parsed.flywheel_stats || parsed.dlq) refreshEnterpriseStatus();
            return parsed;
          } else if (evName === 'error') {
            throw new Error(parsed.error || 'SSE akış hatası');
          } else if (evName === 'cancelled') {
            return parsed;
          }
        }
      }
      return {};
    }

    async function runHarvest() {
      const kw = (kwInput.value || '').trim();
      if (kw.length < 2) {
        streamStatus.textContent = 'En az 2 karakterlik anahtar kelime girin (ör. satın alma).';
        return;
      }

      if (state.abortCtrl) state.abortCtrl.abort();
      if (state.activeJobId && turboConnected) {
        turboApi('keyword/stop', { job_id: state.activeJobId }, 2500).catch(() => {});
      }
      const ctrl = new AbortController();
      state.abortCtrl = ctrl;
      state.activeJobId = '';
      state.keyword = kw;
      state.page = 0;

      const mktSel = getEffectiveMktSelection();
      const opts = {
        scope: kwScope ? kwScope.value : 'hybrid',
        country: kwCountry ? kwCountry.value : 'Türkiye',
        city: kwCity ? kwCity.value.trim() : '',
        limit: Number(kwLimit ? kwLimit.value : 500) || 500,
        useLocal: $('kwVecLocal') ? $('kwVecLocal').checked : true,
        useMaps: $('kwVecMaps') ? $('kwVecMaps').checked : true,
        useMarketplaces: $('kwVecMarketplaces') ? $('kwVecMarketplaces').checked : true,
        marketplaceRegions: mktSel.regions,
        marketplacePlatforms: mktSel.platforms,
        useWeb: $('kwVecWeb') ? $('kwVecWeb').checked : true,
        useGithub: $('kwVecGithub') ? $('kwVecGithub').checked : true,
        usePermSmtp: $('kwVecPermSmtp') ? $('kwVecPermSmtp').checked : true,
        verifyMx: $('kwVecMx') ? $('kwVecMx').checked : true,
        autoStream: $('kwAutoStream') ? $('kwAutoStream').checked : true,
      };

      setUiRunning(true, 18, `Faz 1: "${kw}" için 1.73M FTS5 + Canlı Haritalar + TR & Global Pazaryerleri + Web OSINT taranıyor…`);
      if (elapsedTag) {
        elapsedTag.textContent = 'Çalışıyor…';
        elapsedTag.className = 'badge dist';
      }

      if (!turboConnected) await probeTurboBridge(true);

      if (!turboConnected) {
        try {
          const fallbackRows = await clientFallbackShardSearch(kw);
          state.records = fallbackRows;
          updateKpis();
          renderTable();
          if (elapsedTag) {
            elapsedTag.textContent = `${fmt(fallbackRows.length)} CDN Kaydı`;
            elapsedTag.className = 'badge mx-ok';
          }
          setUiRunning(false, 100, `Sunucu API bağlantısı olmadan CDN yedek taraması tamamlandı (${fmt(fallbackRows.length)} kayıt).`);
        } catch (err) {
          setUiRunning(false, 0, `Hata: ${err.message || err}`);
        }
        return;
      }

      try {
        const p1 = await turboApi('keyword/harvest', {
          keyword: kw,
          scope: opts.scope,
          country: opts.country,
          city: opts.city,
          target_limit: opts.limit,
          use_local_db: opts.useLocal,
          use_maps: opts.useMaps,
          use_marketplaces: opts.useMarketplaces,
          marketplace_regions: opts.marketplaceRegions,
          marketplace_platforms: opts.marketplacePlatforms,
          use_web: opts.useWeb,
          use_github: opts.useGithub,
          use_ct: true,
          use_permutation_smtp: opts.usePermSmtp,
          verify_mx: opts.verifyMx,
          fast_phase1: true,
          start_stream: opts.autoStream,
        }, 65000, ctrl.signal);

        state.records = (Array.isArray(p1.records) ? p1.records : []).map(rec => ({
          ...rec,
          emails: (rec.emails || []).filter(isUsableCommercialEmail),
          email_details: (rec.email_details || []).filter(ed => isUsableCommercialEmail(ed.email)),
        }));
        state.crawlQueue = Array.isArray(p1.crawl_queue) ? p1.crawl_queue : [];
        state.sourcesUsed = Array.isArray(p1.sources_used) ? p1.sources_used : [];
        state.lastElapsedMs = Number(p1.elapsed_ms || 0);
        state.activeJobId = String(p1.job_id || '');
        state.lastEnt = p1.enterprise || {};
        applyEnterpriseChips(p1.enterprise, p1.flywheel, p1.dlq);

        updateKpis();
        renderTable();

        if (elapsedTag) {
          elapsedTag.textContent = `${Math.round(state.lastElapsedMs)} ms · Faz 1`;
          elapsedTag.className = 'badge mx-ok';
        }
        if (sourcesTag) sourcesTag.textContent = state.sourcesUsed.join(' · ');
        state.compound = (p1.compound_query && p1.compound_query.stage1_entity) ? p1.compound_query : null;
        if (state.compound) {
          setUiRunning(true, 34, `Kademeli Filtre Aktif → Kademe 1: "${state.compound.stage1_entity}" olan kurumlar · Kademe 2: "${state.compound.stage2_department}" birimi doğrulanmış olanlar (${fmt(state.records.length)} kayıt). Canlı site taraması sürüyor…`);
        }

        if (opts.autoStream && !ctrl.signal.aborted) {
          if (state.activeJobId) {
            try {
              await consumeSseJobStream(state.activeJobId, ctrl.signal);
            } catch (sseErr) {
              if (sseErr.name !== 'AbortError' && state.crawlQueue.length) {
                const batchSlice = state.crawlQueue.splice(0, 48);
                await streamEnrichQueue(batchSlice, opts, ctrl.signal);
              }
            }
          } else if (state.crawlQueue.length) {
            const batchSlice = state.crawlQueue.splice(0, 48);
            await streamEnrichQueue(batchSlice, opts, ctrl.signal);
          }
        }

        refreshEnterpriseStatus();
        const compTxt = state.compound
          ? ` (Kademe 1: "${state.compound.stage1_entity}" → Kademe 2: "${state.compound.stage2_department}" birim bilgisi olanlar)`
          : '';
        const finMsg = ctrl.signal.aborted
          ? `Akış kullanıcı tarafından durduruldu. Ekranda ${fmt(state.records.length)} şirket korunuyor.`
          : `Tamamlandı: "${kw}" için ${fmt(state.records.length)} şirket${compTxt} · ${$('kwKpiPhones').textContent} telefon · ${$('kwKpiEmails').textContent} e-posta hazır.`;
        if (elapsedTag) {
          elapsedTag.textContent = `${Math.round(state.lastElapsedMs)} ms + SSE Akış`;
          elapsedTag.className = 'badge mx-ok';
        }
        setUiRunning(false, 100, finMsg);
      } catch (err) {
        if (err.name === 'AbortError') {
          setUiRunning(false, 100, `İşlem durduruldu (${fmt(state.records.length)} kayıt ekranda).`);
        } else {
          if (elapsedTag) {
            elapsedTag.textContent = 'Hata';
            elapsedTag.className = 'badge danger';
          }
          setUiRunning(false, 0, `Hata: ${err.message || err}`);
        }
      }
    }

    async function runMarketplaceDirectSearch() {
      const kw = (kwInput.value || '').trim();
      if (kw.length < 2) {
        streamStatus.textContent = 'Pazaryeri araması için en az 2 karakterlik terim girin.';
        return;
      }
      if (state.abortCtrl) state.abortCtrl.abort();
      const ctrl = new AbortController();
      state.abortCtrl = ctrl;
      state.keyword = kw;
      state.page = 0;

      const mktSel = getEffectiveMktSelection();
      const regs = mktSel.regions;
      const platDesc = mktSel.platforms
        ? mktSel.platforms.map(p => p === 'sahibinden' ? 'Sahibinden Kurumsal İşletmeler' : p).join(' · ')
        : 'Sahibinden · Trendyol · HB · N11 · Amazon · Alibaba · Made-in-China · IndiaMART · eBay';
      setUiRunning(true, 28, `"${kw}" için Pazaryeri İşletmeleri (${platDesc}) taranıyor…`);
      if (elapsedTag) {
        elapsedTag.textContent = 'Pazaryerleri…';
        elapsedTag.className = 'badge dist';
      }
      if (!turboConnected) await probeTurboBridge(true);
      if (!turboConnected) {
        setUiRunning(false, 0, 'Canlı pazaryeri taraması için sunucu bağlantısı gerekli.');
        return;
      }
      try {
        const res = await turboApi('keyword/marketplaces_search', {
          query: kw,
          scope: kwScope ? kwScope.value : 'hybrid',
          country: kwCountry ? kwCountry.value : 'Türkiye',
          city: kwCity ? kwCity.value.trim() : '',
          regions: regs,
          platforms: mktSel.platforms,
          include_live_storefront: true,
          crawl_sites: true,
          limit: Number(kwLimit ? kwLimit.value : 500) || 500,
        }, 65000, ctrl.signal);

        state.records = (Array.isArray(res.records) ? res.records : []).map(rec => ({
          ...rec,
          emails: (rec.emails || []).filter(isUsableCommercialEmail),
          email_details: (rec.email_details || []).filter(ed => isUsableCommercialEmail(ed.email)),
        }));
        state.crawlQueue = Array.isArray(res.crawl_queue) ? res.crawl_queue : [];
        state.sourcesUsed = Array.isArray(res.sources_used) ? res.sources_used : [];
        state.lastElapsedMs = Number(res.elapsed_ms || 0);
        updateKpis();
        renderTable();
        if (sourcesTag) sourcesTag.textContent = state.sourcesUsed.join(' · ');
        state.compound = null;

        if (state.crawlQueue.length && $('kwAutoStream') && $('kwAutoStream').checked && !ctrl.signal.aborted) {
          await streamEnrichQueue(state.crawlQueue.slice(0, 16), {
            scope: kwScope ? kwScope.value : 'hybrid',
            country: kwCountry ? kwCountry.value : 'Türkiye',
            usePermSmtp: $('kwVecPermSmtp') ? $('kwVecPermSmtp').checked : true,
            verifyMx: $('kwVecMx') ? $('kwVecMx').checked : true,
          }, ctrl.signal);
        }
        if (elapsedTag) {
          elapsedTag.textContent = `${Math.round(state.lastElapsedMs)} ms · Pazaryeri`;
          elapsedTag.className = 'badge mx-ok';
        }
        setUiRunning(false, 100, `Pazaryeri araması tamamlandı: "${kw}" için ${fmt(state.records.length)} satıcı/marka kaydı (${state.sourcesUsed.join(' · ') || 'Pazaryerleri'}).`);
      } catch (err) {
        if (err.name === 'AbortError') {
          setUiRunning(false, 100, `Pazaryeri araması durduruldu (${fmt(state.records.length)} kayıt).`);
        } else {
          if (elapsedTag) {
            elapsedTag.textContent = 'Hata';
            elapsedTag.className = 'badge danger';
          }
          setUiRunning(false, 0, `Pazaryeri arama hatası: ${err.message || err}`);
        }
      }
    }

    async function discoverAndStreamMore() {
      const kw = (kwInput.value || state.keyword || '').trim();
      if (kw.length < 2 || !turboConnected) return;
      if (state.abortCtrl) state.abortCtrl.abort();
      const ctrl = new AbortController();
      state.abortCtrl = ctrl;
      state.keyword = kw;
      const opts = {
        scope: kwScope ? kwScope.value : 'hybrid',
        country: kwCountry ? kwCountry.value : 'Türkiye',
        city: kwCity ? kwCity.value.trim() : '',
        usePermSmtp: $('kwVecPermSmtp') ? $('kwVecPermSmtp').checked : true,
        verifyMx: $('kwVecMx') ? $('kwVecMx').checked : true,
      };
      setUiRunning(true, 20, `"${kw}" için SearXNG + DDGS + CT-SSL üzerinden yeni canlı siteler aranıyor…`);
      try {
        const disc = await turboApi('keyword/discover_more', {
          keyword: kw,
          scope: opts.scope,
          country: opts.country,
          city: opts.city,
          pages: 3,
          use_ct: true,
        }, 14000, ctrl.signal);
        if (disc && Array.isArray(disc.snippet_leads) && disc.snippet_leads.length) {
          mergeBatchIntoRecords(disc.snippet_leads);
          updateKpis();
          renderTable();
        }
        const targets = (disc && Array.isArray(disc.targets)) ? disc.targets : [];
        if (targets.length) {
          await streamEnrichQueue(targets.slice(0, 48), opts, ctrl.signal);
        }
        setUiRunning(false, 100, `Ek tarama tamamlandı: toplam ${fmt(state.records.length)} şirket.`);
      } catch (err) {
        if (err.name !== 'AbortError') {
          setUiRunning(false, 0, `Ek tarama hatası: ${err.message || err}`);
        } else {
          setUiRunning(false, 100, 'Ek tarama durduruldu.');
        }
      }
    }

    async function copyList(field, btnEl, origText) {
      const items = Array.from(new Set(
        getFilteredRecords().flatMap(r => (r[field] || []).filter(x => field !== 'emails' || isUsableCommercialEmail(x)))
      ));
      if (!items.length) return;
      try {
        await navigator.clipboard.writeText(items.join('\n'));
        btnEl.textContent = `✓ ${fmt(items.length)} Adet Kopyalandı`;
        setTimeout(() => { btnEl.textContent = origText; }, 1800);
      } catch {
        // Ignore clipboard failure
      }
    }

    async function triggerExport(kind) {
      const rows = getFilteredRecords();
      if (!rows.length) return;
      const slug = (state.keyword || 'cikti').replace(/\s+/g, '-').toLowerCase().slice(0, 40);
      if (turboConnected) {
        try {
          const res = await authedLocalFetch(`${LOCAL_API}/api/keyword/export.${kind}`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ keyword: state.keyword, records: rows }),
          });
          if (res.ok) {
            const blob = await res.blob();
            const a = document.createElement('a');
            a.href = URL.createObjectURL(blob);
            a.download = `tier0-${slug}.${kind}`;
            document.body.appendChild(a);
            a.click();
            a.remove();
            setTimeout(() => URL.revokeObjectURL(a.href), 5000);
            return;
          }
        } catch {
          // Fall back to client CSV below
        }
      }
      const hdr = ['Firma', 'Anahtar Kelime', 'Skor', 'Karar Verici', 'Ülke', 'Şehir', 'Telefonlar', 'E-postalar', 'Web Sitesi'];
      const lines = [hdr.join(';')];
      for (const r of rows) {
        const dms = (r.decision_makers || []).map(d => `${d.name} (${d.title})`).join(' / ');
        lines.push([
          r.company_name, r.matched_keyword || state.keyword, r.relevance_score || 0,
          dms, r.country, r.city, (r.phone_numbers || []).join(', '), (r.emails || []).join(', '), r.website || ''
        ].map(v => `"${String(v || '').replace(/"/g, '""')}"`).join(';'));
      }
      const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = `tier0-${slug}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
    }

    function runPrimaryAction() {
      if (activeWorkspace === 'marketplace_harvester') {
        runMarketplaceDirectSearch();
      } else {
        runHarvest();
      }
    }

    harvestBtn.addEventListener('click', runPrimaryAction);
    kwInput.addEventListener('keydown', e => { if (e.key === 'Enter') runPrimaryAction(); });
    if (stopBtn) {
      stopBtn.addEventListener('click', () => {
        if (state.activeJobId && turboConnected) {
          turboApi('keyword/stop', { job_id: state.activeJobId }, 2500).catch(() => {});
        }
        if (state.abortCtrl) state.abortCtrl.abort();
      });
    }
    setTimeout(refreshEnterpriseStatus, 900);
    window.addEventListener('tier0:bridge-ready', refreshEnterpriseStatus);
    document.querySelectorAll('[data-mkt-region]').forEach(pill => {
      pill.addEventListener('click', () => {
        document.querySelectorAll('[data-mkt-region]').forEach(x => x.classList.remove('is-active'));
        pill.classList.add('is-active');
        state.mktRegion = pill.getAttribute('data-mkt-region') || 'both';
        if ($('kwVecMarketplaces')) $('kwVecMarketplaces').checked = true;
      });
    });
    const syncPlatformStateFromDom = () => {
      const selected = [];
      document.querySelectorAll('[data-mkt-platform].is-active').forEach(el => {
        const raw = el.getAttribute('data-mkt-platform') || '';
        if (raw && raw !== 'all') {
          raw.split(',').map(s => s.trim()).filter(Boolean).forEach(k => {
            if (!selected.includes(k)) selected.push(k);
          });
        }
      });
      state.mktPlatforms = selected;
    };
    document.querySelectorAll('[data-mkt-platform]').forEach(pill => {
      pill.addEventListener('click', () => {
        const val = pill.getAttribute('data-mkt-platform') || 'all';
        const allBtn = document.querySelector('[data-mkt-platform="all"]');
        if (val === 'all') {
          document.querySelectorAll('[data-mkt-platform]').forEach(x => x.classList.remove('is-active'));
          pill.classList.add('is-active');
        } else {
          if (allBtn) allBtn.classList.remove('is-active');
          pill.classList.toggle('is-active');
          const anyActive = document.querySelectorAll('[data-mkt-platform]:not([data-mkt-platform="all"]).is-active').length > 0;
          if (!anyActive && allBtn) allBtn.classList.add('is-active');
        }
        syncPlatformStateFromDom();
        if ($('kwVecMarketplaces')) $('kwVecMarketplaces').checked = true;
      });
    });
    const mktDirectBtn = $('kwMarketplaceDirectBtn');
    if (mktDirectBtn) mktDirectBtn.addEventListener('click', runMarketplaceDirectSearch);
    const kwVecMkt = $('kwVecMarketplaces');
    if (kwVecMkt && $('kwMarketplaceBar')) {
      kwVecMkt.addEventListener('change', () => {
        $('kwMarketplaceBar').hidden = !kwVecMkt.checked;
      });
    }
    if (discoverMoreBtn) discoverMoreBtn.addEventListener('click', discoverAndStreamMore);
    if (kwCountry) {
      kwCountry.addEventListener('change', () => {
        if (kwScope && kwCountry.value !== 'Türkiye') kwScope.value = 'country';
      });
    }
    document.querySelectorAll('.kw-preset-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        kwInput.value = btn.getAttribute('data-kw') || '';
        runHarvest();
      });
    });
    document.querySelectorAll('[data-kw-filter]').forEach(pill => {
      pill.addEventListener('click', () => {
        document.querySelectorAll('[data-kw-filter]').forEach(x => x.classList.remove('is-active'));
        pill.classList.add('is-active');
        state.kpiFilter = pill.getAttribute('data-kw-filter') || 'all';
        state.page = 0;
        renderTable();
      });
    });
    if (quickFilter) {
      quickFilter.addEventListener('input', () => {
        state.textFilter = quickFilter.value || '';
        state.page = 0;
        renderTable();
      });
    }
    if (prevBtn) prevBtn.addEventListener('click', () => { state.page--; renderTable(); });
    if (nextBtn) nextBtn.addEventListener('click', () => { state.page++; renderTable(); });
    if (copyEmailsBtn) copyEmailsBtn.addEventListener('click', () => copyList('emails', copyEmailsBtn, '✉ Mailleri Kopyala'));
    if (copyPhonesBtn) copyPhonesBtn.addEventListener('click', () => copyList('phone_numbers', copyPhonesBtn, '📞 Telefonları Kopyala'));
    if (exportXlsxBtn) exportXlsxBtn.addEventListener('click', () => triggerExport('xlsx'));
    if (exportCsvBtn) exportCsvBtn.addEventListener('click', () => triggerExport('csv'));
  }

  function initCommercialBuyersController() {
    const viewEl = $('viewCommercialBuyers');
    if (!viewEl) return;

    const prodSel = $('cbProductSelect');
    const segSel = $('cbSegmentSelect');
    const srcSel = $('cbSourceSelect');
    const provSel = $('cbProvinceSelect');
    const contactSel = $('cbContactSelect');
    const searchInp = $('cbSearchInput');
    const searchBtn = $('cbSearchBtn');
    const toggleReposBtn = $('cbToggleReposBtn');
    const syncBtn = $('cbSyncGithubBtn');
    const expXlsxBtn = $('cbExportXlsxBtn');
    const expCsvBtn = $('cbExportCsvBtn');
    const reposPanel = $('cbReposPanel');
    const reposGrid = $('cbReposGrid');
    const tbody = $('cbResultsBody');
    const prevBtn = $('cbPrevBtn');
    const nextBtn = $('cbNextBtn');
    const pageInfo = $('cbPageInfo');
    const statusSum = $('cbStatusSummary');
    const provStrip = $('cbProvinceStrip');

    if (provSel && provSel.options.length <= 1) {
      for (const p of TR_PROVINCES) {
        const opt = document.createElement('option');
        opt.value = p;
        opt.textContent = p;
        provSel.appendChild(opt);
      }
    }

    const cbState = {
      offset: 0,
      limit: 100,
      total: 0,
      rows: [],
      reposLoaded: false,
      hasQueried: false,
      seq: 0,
      abortCtrl: null,
    };

    async function loadGithubReposCatalog(force = false) {
      if (cbState.reposLoaded && !force) return;
      if (!turboConnected) await probeTurboBridge(true);
      if (!turboConnected || !reposGrid) return;
      try {
        const cat = await turboApi('industrial/commercial_buyers/sources', undefined, 15000);
        const repos = Array.isArray(cat.repositories) ? cat.repositories : [];
        reposGrid.replaceChildren();
        for (const rp of repos) {
          const card = el('div', null, 'cb-repo-card');
          const top = el('div');
          top.appendChild(el('strong', rp.title || rp.repo));
          const desc = el('p', rp.use_case || '');
          top.appendChild(desc);
          card.appendChild(top);

          const foot = el('div', null, 'cb-repo-foot');
          const link = el('a', `↗ ${rp.repo}`, 'cb-gh-badge');
          link.href = rp.repo_url;
          link.target = '_blank';
          link.rel = 'noopener noreferrer';
          foot.appendChild(link);

          const cntTxt = rp.indexed_in_db > 0 ? `${fmt(rp.indexed_in_db)} DB / ${fmt(rp.tr_records)} TR` : `${fmt(rp.tr_records)} TR Kayıt`;
          const filterBtn = el('button', `${cntTxt} · Filtrele`, 'btn btn-secondary sm');
          filterBtn.type = 'button';
          filterBtn.addEventListener('click', () => {
            if (srcSel && Array.from(srcSel.options).some(o => o.value === rp.id)) {
              srcSel.value = rp.id;
            } else if (srcSel) {
              srcSel.value = 'github_only';
            }
            cbState.offset = 0;
            runCommercialQuery();
          });
          foot.appendChild(filterBtn);
          card.appendChild(foot);
          reposGrid.appendChild(card);
        }
        cbState.reposLoaded = true;
      } catch (err) {
        console.warn('GitHub repos catalog load warning:', err);
      }
    }

    const cbKpiBtns = Array.from(document.querySelectorAll('#cbKpiStrip [data-cb-kpi]'));

    function syncCommercialKpiUI() {
      const pVal = prodSel ? prodSel.value : '';
      const sVal = srcSel ? srcSel.value : 'all';
      const cVal = contactSel ? contactSel.value : 'all';
      let activeKey = 'all';
      if (sVal === 'github_only') activeKey = 'github';
      else if (pVal === 'kahve_hucresi') activeKey = 'kahve_hucresi';
      else if (pVal === 'karsilama_bankosu') activeKey = 'karsilama_bankosu';
      else if (pVal === 'kongre_fuar_stand') activeKey = 'kongre_fuar_stand';
      else if (cVal === 'both') activeKey = 'both';
      for (const b of cbKpiBtns) {
        b.classList.toggle('is-active', (b.getAttribute('data-cb-kpi') || 'all') === activeKey);
      }
    }

    function renderCommercialRows(data) {
      const rows = Array.isArray(data.rows) ? data.rows : [];
      cbState.rows = rows;
      cbState.total = Number(data.total || 0);
      const isBaseScope = !(prodSel && prodSel.value) && (!srcSel || srcSel.value === 'all') && (!contactSel || contactSel.value === 'all');
      if (isBaseScope || !cbState.baseKpis) {
        cbState.baseKpis = {
          total: Number(data.total || 0),
          github: Number(data.github_verified || 0),
          coffee: Number(data.coffee_pod_buyers || 0),
          desk: Number(data.reception_desk_buyers || 0),
          congress: Number(data.congress_spenders || 0),
          both: Number(data.with_both_contacts || 0),
        };
      }
      const bk = cbState.baseKpis;
      if ($('cbKpiTotal')) $('cbKpiTotal').textContent = fmt(bk.total);
      if ($('cbKpiGithub')) $('cbKpiGithub').textContent = fmt(bk.github);
      if ($('cbKpiCoffee')) $('cbKpiCoffee').textContent = fmt(bk.coffee);
      if ($('cbKpiDesk')) $('cbKpiDesk').textContent = fmt(bk.desk);
      if ($('cbKpiCongress')) $('cbKpiCongress').textContent = fmt(bk.congress);
      if ($('cbKpiBoth')) $('cbKpiBoth').textContent = fmt(bk.both);
      syncCommercialKpiUI();

      const totalPages = Math.max(1, Math.ceil(cbState.total / cbState.limit));
      const curPage = Math.floor(cbState.offset / cbState.limit) + 1;
      if (pageInfo) pageInfo.textContent = `${curPage} / ${fmt(totalPages)} (${fmt(cbState.total)} kurum)`;
      if (prevBtn) prevBtn.disabled = cbState.offset <= 0;
      if (nextBtn) nextBtn.disabled = cbState.offset + cbState.limit >= cbState.total;
      if (statusSum) {
        statusSum.textContent = `${fmt(cbState.total)} yüksek ödeme niyetli kurum listelendi (${Math.round(data.elapsed_ms || 0)} ms).`;
      }

      if (provStrip) {
        provStrip.replaceChildren();
        const topProvs = Array.isArray(data.top_provinces) ? data.top_provinces : [];
        if (topProvs.length > 0) {
          const allChip = el('button', `Tüm Türkiye (${fmt(cbState.total)})`, `chip ${!provSel.value ? 'active' : ''}`);
          allChip.type = 'button';
          allChip.addEventListener('click', () => { provSel.value = ''; cbState.offset = 0; runCommercialQuery(); });
          provStrip.appendChild(allChip);
          for (const [pName, pCnt] of topProvs.slice(0, 12)) {
            const cBtn = el('button', `${pName} (${fmt(pCnt)})`, `chip ${provSel.value === pName ? 'active' : ''}`);
            cBtn.type = 'button';
            cBtn.addEventListener('click', () => { provSel.value = pName; cbState.offset = 0; runCommercialQuery(); });
            provStrip.appendChild(cBtn);
          }
        }
      }

      tbody.replaceChildren();
      if (!rows.length) {
        const tr = el('tr');
        const td = el('td', 'Seçili filtreye uygun kurum bulunamadı. Filtreleri genişletebilirsiniz.');
        td.colSpan = 7;
        td.style.textAlign = 'center';
        td.style.padding = '22px';
        tr.appendChild(td);
        tbody.appendChild(tr);
        return;
      }

      for (const r of rows) {
        const tr = el('tr');

        // 1. Kurum / Fabrika / Plaza
        const tdFirm = el('td');
        tdFirm.appendChild(el('div', r.name, 'firm-name'));
        const locTxt = [r.district, r.city].filter(Boolean).join(', ');
        if (locTxt) tdFirm.appendChild(el('div', locTxt, 'firm-addr'));
        if (r.github_badge) {
          if (r.github_repo_url) {
            const ghA = el('a', r.github_badge, 'cb-gh-badge');
            ghA.href = r.github_repo_url;
            ghA.target = '_blank';
            ghA.rel = 'noopener noreferrer';
            tdFirm.appendChild(ghA);
          } else {
            tdFirm.appendChild(el('span', r.github_badge, 'cb-gh-badge'));
          }
        }
        tr.appendChild(tdFirm);

        // 2. Ödeme Gücü & Sektör
        const tdScore = el('td');
        tdScore.appendChild(el('span', `${r.payment_intent_score} Puan · ${r.budget_tier || ''}`, 'badge mx-ok'));
        tdScore.appendChild(el('div', r.segment_label || r.category || '', 'cat-label'));
        if (r.nace_code) {
          const nb = el('span', `NACE: ${r.nace_code}`, 'badge nace');
          nb.title = r.nace_title || '';
          tdScore.appendChild(nb);
        }
        tr.appendChild(tdScore);

        // 3. Uygun Ürün & Ünite Kapsamı
        const tdProd = el('td');
        const pillWrap = el('div', null, 'cb-prod-pills');
        for (const p of (r.recommended_products || [])) {
          pillWrap.appendChild(el('span', p.short, 'cb-prod-pill'));
        }
        tdProd.appendChild(pillWrap);
        tdProd.appendChild(el('div', r.estimated_scope || '', 'firm-addr'));
        tr.appendChild(tdProd);

        // 4. Muhatap Departman
        const tdDept = el('td');
        tdDept.appendChild(el('div', r.target_departments || 'İdari İşler · Satın Alma', 'cat-label'));
        tr.appendChild(tdDept);

        // 5. Telefon & WhatsApp
        const tdPh = el('td');
        const phs = r.phones || [];
        if (phs.length) {
          const cl = el('div', null, 'contact-list');
          for (const ph of phs.slice(0, 2)) cl.appendChild(el('span', ph, 'contact-item'));
          if (r.whatsapp_url) {
            const wa = el('a', '💬 WhatsApp', 'wa-btn');
            wa.href = r.whatsapp_url;
            wa.target = '_blank';
            wa.rel = 'noopener noreferrer';
            cl.appendChild(wa);
          }
          tdPh.appendChild(cl);
        } else {
          tdPh.appendChild(el('span', '—', 'contact-empty'));
        }
        tr.appendChild(tdPh);

        // 6. Kurumsal E-posta & Web (Satın Alma Öncelikli + Ulaşılabilir Kurumsal Mailler)
        const tdEm = el('td');
        const ems = prioritizeProcurementEmails(r.emails || [], r.website);
        const clEm = el('div', null, 'contact-list');
        for (const em of ems.slice(0, 3)) {
          const emSpan = el('span', em, 'contact-item');
          if (isProcurementEmail(em)) {
            emSpan.append(' ', el('span', '🎯 Satın Alma', 'badge proc-mail'));
          }
          clEm.appendChild(emSpan);
        }
        if (r.website) {
          try {
            const u = new URL(r.website);
            const a = el('a', u.hostname.replace(/^www\./, '') + ' ↗', 'ext-link');
            a.href = u.href;
            a.target = '_blank';
            a.rel = 'noopener noreferrer';
            clEm.appendChild(a);
          } catch (urlErr) {
            console.debug('Skip malformed URL', urlErr);
          }
        }
        if (!clEm.childNodes.length) clEm.appendChild(el('span', '—', 'contact-empty'));
        tdEm.appendChild(clEm);
        tr.appendChild(tdEm);

        // 7. İşlem (Karar Verici Derin Tarama + Cari Kart)
        const tdAct = el('td');
        const actWrap = el('div', null, 'contact-list');
        const harvBtn = el('button', '🎯 Karar Verici Bul', 'btn btn-primary sm');
        harvBtn.type = 'button';
        harvBtn.title = 'Bu kurumun İdari İşler, Kongre veya Satın Alma yetkililerini ve doğrulanmış e-postalarını canlı çıkar';
        harvBtn.addEventListener('click', () => {
          const cleanFirm = String(r.name || '').replace(/\s*\(BIST:\s*[A-Z0-9]+\)\s*/i, '').trim();
          if ($('kwInput')) $('kwInput').value = cleanFirm;
          if ($('kwScopeSelect')) $('kwScopeSelect').value = 'tr';
          if ($('kwCityInput')) $('kwCityInput').value = r.city || '';
          openWorkspace('keyword_harvester');
          if ($('kwHarvestBtn')) $('kwHarvestBtn').click();
        });
        actWrap.appendChild(harvBtn);

        const cariBtn = el('button', '+ Cari Kart', 'btn btn-secondary sm');
        cariBtn.type = 'button';
        cariBtn.addEventListener('click', () => {
          openQuickPartyModal({
            name: r.name,
            city: r.city,
            district: r.district,
            address: r.address,
            phones: r.phones || [],
            emails: ems,
            nace_code: r.nace_code,
            efatura: true,
          }, currentFilters());
        });
        actWrap.appendChild(cariBtn);
        tdAct.appendChild(actWrap);
        tr.appendChild(tdAct);

        tbody.appendChild(tr);
      }
    }

    async function runCommercialQuery() {
      const mySeq = ++cbState.seq;
      if (cbState.abortCtrl) {
        cbState.abortCtrl.abort();
      }
      const ctrl = new AbortController();
      cbState.abortCtrl = ctrl;
      if (searchBtn) {
        searchBtn.disabled = true;
        searchBtn.textContent = 'Taranıyor…';
      }
      if (statusSum) statusSum.textContent = 'Filtreye göre kurumlar sorgulanıyor…';
      try {
        if (!turboConnected) await probeTurboBridge(true);
        if (mySeq !== cbState.seq) return;
        if (!turboConnected) {
          if (statusSum) statusSum.textContent = 'Sunucu bağlantısı bekleniyor…';
          return;
        }
        const data = await turboApi('industrial/commercial_buyers', {
          product: prodSel ? prodSel.value : '',
          segment: segSel ? segSel.value : '',
          source_filter: srcSel ? srcSel.value : 'all',
          province: provSel ? provSel.value : '',
          contact_mode: contactSel ? contactSel.value : 'all',
          q: searchInp ? searchInp.value.trim() : '',
          offset: cbState.offset,
          limit: cbState.limit,
        }, 35000, ctrl.signal);
        if (mySeq !== cbState.seq) return;
        cbState.hasQueried = true;
        renderCommercialRows(data);
      } catch (err) {
        if (err && err.name === 'AbortError') return;
        if (mySeq !== cbState.seq) return;
        if (statusSum) statusSum.textContent = 'Sorgu hatası: ' + (err.message || err);
      } finally {
        if (mySeq === cbState.seq && searchBtn) {
          searchBtn.disabled = false;
          searchBtn.textContent = 'Alıcıları Listele';
        }
      }
    }

    async function exportCommercialFile(ext) {
      if (!turboConnected) await probeTurboBridge(true);
      if (!turboConnected) return;
      try {
        const res = await authedLocalFetch(`${LOCAL_API}/api/industrial/commercial_buyers/export.${ext}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            product: prodSel ? prodSel.value : '',
            segment: segSel ? segSel.value : '',
            source_filter: srcSel ? srcSel.value : 'all',
            province: provSel ? provSel.value : '',
            contact_mode: contactSel ? contactSel.value : 'all',
            q: searchInp ? searchInp.value.trim() : '',
            rows: cbState.rows,
          }),
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const blob = await res.blob();
        const a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = `ticari-urun-alicilari.${ext}`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(a.href), 5000);
      } catch (err) {
        if (statusSum) statusSum.textContent = 'İhracat hatası: ' + (err.message || err);
      }
    }

    for (const kBtn of cbKpiBtns) {
      kBtn.addEventListener('click', () => {
        const key = kBtn.getAttribute('data-cb-kpi') || 'all';
        const alreadyActive = kBtn.classList.contains('is-active') && key !== 'all';
        const nextKey = alreadyActive ? 'all' : key;
        if (prodSel) prodSel.value = '';
        if (srcSel) srcSel.value = 'all';
        if (contactSel) contactSel.value = 'all';
        if (nextKey === 'github' && srcSel) srcSel.value = 'github_only';
        else if (['kahve_hucresi', 'karsilama_bankosu', 'kongre_fuar_stand'].includes(nextKey) && prodSel) prodSel.value = nextKey;
        else if (nextKey === 'both' && contactSel) contactSel.value = 'both';
        cbState.offset = 0;
        syncCommercialKpiUI();
        runCommercialQuery();
      });
    }
    if (searchBtn) searchBtn.addEventListener('click', () => { cbState.baseKpis = null; cbState.offset = 0; syncCommercialKpiUI(); runCommercialQuery(); });
    for (const sel of [prodSel, segSel, srcSel, provSel, contactSel]) {
      if (sel) sel.addEventListener('change', () => {
        if (sel === segSel || sel === provSel) cbState.baseKpis = null;
        cbState.offset = 0;
        syncCommercialKpiUI();
        runCommercialQuery();
      });
    }
    if (searchInp) {
      searchInp.addEventListener('keydown', e => {
        if (e.key === 'Enter') {
          cbState.offset = 0;
          runCommercialQuery();
        }
      });
    }
    if (toggleReposBtn && reposPanel) {
      toggleReposBtn.addEventListener('click', () => {
        reposPanel.hidden = !reposPanel.hidden;
        if (!reposPanel.hidden) loadGithubReposCatalog(false);
      });
    }
    if (syncBtn) {
      syncBtn.addEventListener('click', async () => {
        syncBtn.disabled = true;
        syncBtn.textContent = '⏳ Eşitleniyor…';
        try {
          if (!turboConnected) await probeTurboBridge(true);
          const syncRes = await turboApi('industrial/commercial_buyers/sync', {}, 90000);
          await loadGithubReposCatalog(true);
          cbState.offset = 0;
          await runCommercialQuery();
          if (statusSum && syncRes) {
            statusSum.textContent = `✓ GitHub eşitlemesi tamamlandı: ${fmt(syncRes.upserted || 0)} kurum güncellendi (${fmt(syncRes.cross_enriched_with_1_73m || 0)} kurum 1.73M iletişim verisiyle birleştirildi).`;
          }
        } catch (err) {
          if (statusSum) statusSum.textContent = 'GitHub eşitleme uyarısı: ' + (err.message || err);
        } finally {
          syncBtn.disabled = false;
          syncBtn.textContent = '🔄 GitHub Verilerini Güncelle';
        }
      });
    }
    if (prevBtn) prevBtn.addEventListener('click', () => { cbState.offset = Math.max(0, cbState.offset - cbState.limit); runCommercialQuery(); });
    if (nextBtn) nextBtn.addEventListener('click', () => { cbState.offset += cbState.limit; runCommercialQuery(); });
    if (expXlsxBtn) expXlsxBtn.addEventListener('click', () => exportCommercialFile('xlsx'));
    if (expCsvBtn) expCsvBtn.addEventListener('click', () => exportCommercialFile('csv'));

    window.__loadCommercialBuyers = () => {
      loadGithubReposCatalog(false);
      if (!cbState.hasQueried) runCommercialQuery();
    };
  }

  function initTenderSignalsController() {
    const catSel = $('tsCategorySelect');
    const prodSel = $('tsProductSelect');
    const statusSel = $('tsStatusSelect');
    const provSel = $('tsProvinceSelect');
    const contactSel = $('tsContactSelect');
    const searchInp = $('tsSearchInput');
    const searchBtn = $('tsSearchBtn');
    const liveScanBtn = $('tsLiveScanBtn');
    const expXlsxBtn = $('tsExportXlsxBtn');
    const expCsvBtn = $('tsExportCsvBtn');
    const tbody = $('tsResultsBody');
    const statusSum = $('tsStatusSummary');
    const pageInfo = $('tsPageInfo');
    const prevBtn = $('tsPrevBtn');
    const nextBtn = $('tsNextBtn');
    const provStrip = $('tsProvinceStrip');
    if (!tbody) return;

    if (provSel && provSel.options.length <= 1) {
      for (const c of TR_PROVINCES) {
        provSel.appendChild(new Option(c, c));
      }
    }

    const tsState = {
      offset: 0,
      limit: 80,
      total: 0,
      rows: [],
      ownershipTier: 'all',
      signalNature: 'all',
      hasQueried: false,
      seq: 0,
      abortCtrl: null,
    };

    const modeTabBtns = Array.from(document.querySelectorAll('#tsModeTabs [data-ts-tab]'));
    const tierBtns = Array.from(document.querySelectorAll('#tsTierBar [data-ts-tier]'));
    const natureBtns = Array.from(document.querySelectorAll('#tsNatureBar [data-ts-nature]'));
    const tsKpiBtns = Array.from(document.querySelectorAll('#tsKpiStrip [data-ts-kpi]'));

    function computeActiveTsKpiKey() {
      const curCat = catSel ? catSel.value : '';
      const curCm = contactSel ? contactSel.value : 'all';
      const curTier = tsState.ownershipTier || 'all';
      if (curCat === 'dogrudan_temin_direkt' && curTier === 'all' && curCm === 'all') return 'direct_buy';
      if (curTier === 'yari_kamu_ozel' && !curCat && curCm === 'all') return 'semi_private';
      if (curCat === 'kamu_toki_group' && curTier === 'all' && curCm === 'all') return 'kamu_toki';
      if (curCat === 'taseron_muteahhit' && curTier === 'all' && curCm === 'all') return 'subcontractor';
      if (curCm === 'any_contact' && !curCat && curTier === 'all') return 'with_contact';
      if (!curCat && curTier === 'all' && curCm === 'all' && tsState.signalNature === 'all') return 'all';
      return '';
    }

    function syncModeTabsUI() {
      const curCat = catSel ? catSel.value : '';
      for (const btn of modeTabBtns) {
        const bVal = btn.getAttribute('data-ts-tab') || '';
        btn.classList.toggle('is-active', bVal === curCat);
      }
      for (const tBtn of tierBtns) {
        const tVal = tBtn.getAttribute('data-ts-tier') || 'all';
        const isSemiPrivGroup = (tsState.ownershipTier === 'yari_kamu_ozel' && (tVal === 'yari_kamu' || tVal === 'ozel_holding'));
        tBtn.classList.toggle('is-active', tVal === tsState.ownershipTier || isSemiPrivGroup);
      }
      for (const nBtn of natureBtns) {
        const nVal = nBtn.getAttribute('data-ts-nature') || 'all';
        nBtn.classList.toggle('is-active', nVal === tsState.signalNature);
      }
      const activeKpi = computeActiveTsKpiKey();
      for (const kBtn of tsKpiBtns) {
        const kVal = kBtn.getAttribute('data-ts-kpi') || '';
        kBtn.classList.toggle('is-active', kVal === activeKpi);
      }
    }

    function formatPpeTooltip(bd) {
      if (!bd || typeof bd !== 'object') return '';
      return [
        `Ödeme Kesinliği: ${bd.odeme_kesinligi || 0}/25`,
        `Ürün Uyumu: ${bd.urun_uyumu || 0}/20`,
        `Aciliyet: ${bd.aciliyet || 0}/15`,
        `Hacim/Metraj: ${bd.hacim_metraj || 0}/15`,
        `Tetikleyici: ${bd.tetikleyici || 0}/10`,
        `Karar Verici Erişimi: ${bd.karar_verici_erisimi || 0}/10`,
        `Tekrar Potansiyeli: ${bd.tekrar_potansiyeli || 0}/5`,
      ].join(' · ');
    }

    function renderTenderRows(data) {
      const rows = Array.isArray(data.rows) ? data.rows : [];
      tsState.rows = rows;
      tsState.total = Number(data.total || 0);
      const nc = (data && typeof data.nature_counts === 'object' && data.nature_counts) ? data.nature_counts : {};
      const gk = (data && typeof data.global_kpis === 'object' && data.global_kpis) ? data.global_kpis : {};
      if ($('tsKpiTotal')) $('tsKpiTotal').textContent = fmt(gk.total ?? data.total ?? 0);
      if ($('tsKpiDirectBuy')) $('tsKpiDirectBuy').textContent = fmt(gk.direct_buy_count ?? data.direct_buy_count ?? 0);
      if ($('tsKpiSemiPriv')) $('tsKpiSemiPriv').textContent = fmt(gk.semi_private_count ?? data.semi_private_count ?? 0);
      if ($('tsKpiKamuToki')) $('tsKpiKamuToki').textContent = fmt(gk.kamu_toki_count ?? data.kamu_toki_count ?? 0);
      if ($('tsKpiSubcontract')) $('tsKpiSubcontract').textContent = fmt(gk.subcontractor_count ?? data.subcontractor_count ?? 0);
      if ($('tsKpiContact')) $('tsKpiContact').textContent = fmt(gk.with_contact_count ?? data.with_contact_count ?? 0);
      syncModeTabsUI();

      if ($('tsNatAllCnt')) $('tsNatAllCnt').textContent = `(${fmt(nc.all ?? data.total ?? 0)})`;
      if ($('tsNatDatedCnt')) $('tsNatDatedCnt').textContent = `(${fmt(nc.dated_live ?? data.dated_live_count ?? 0)})`;
      if ($('tsNatHiddenCnt')) $('tsNatHiddenCnt').textContent = `(${fmt(nc.hidden_spec ?? data.hidden_spec_count ?? 0)})`;
      if ($('tsNatWinnerCnt')) $('tsNatWinnerCnt').textContent = `(${fmt(nc.awarded_winner ?? data.awarded_winner_count ?? 0)})`;
      if ($('tsNatDeskCnt')) $('tsNatDeskCnt').textContent = `(${fmt(nc.direct_desk ?? data.direct_desk_count ?? 0)})`;

      const totalPages = Math.max(1, Math.ceil(tsState.total / tsState.limit));
      const curPage = Math.floor(tsState.offset / tsState.limit) + 1;
      if (pageInfo) pageInfo.textContent = `${curPage} / ${fmt(totalPages)} (${fmt(tsState.total)} kayıt)`;
      if (prevBtn) prevBtn.disabled = tsState.offset <= 0;
      if (nextBtn) nextBtn.disabled = tsState.offset + tsState.limit >= tsState.total;
      if (statusSum) {
        const provCnt = Number(data.provinces_covered_count || 0);
        const datedCnt = Number(data.dated_live_count ?? 0);
        const hidCnt = Number(data.hidden_spec_count ?? 0);
        statusSum.textContent = `${fmt(tsState.total)} güncel fırsat (🔴 ${fmt(datedCnt)} Sıcak Tarihli İlan · 🔍 ${fmt(hidCnt)} Gizli Şartname · 0 Geçmiş) · ${fmt(provCnt)} İl Kapsamı (${Math.round(data.elapsed_ms || 0)} ms).`;
      }

      if (provStrip && provSel) {
        provStrip.replaceChildren();
        const topProvs = Array.isArray(data.top_provinces) ? data.top_provinces : [];
        if (topProvs.length > 0) {
          const allChip = el('button', `Tüm Türkiye (${fmt(tsState.total)})`, `chip ${!provSel.value ? 'active' : ''}`);
          allChip.type = 'button';
          allChip.addEventListener('click', () => { provSel.value = ''; tsState.offset = 0; runTenderQuery(); });
          provStrip.appendChild(allChip);
          for (const [pName, pCnt] of topProvs.slice(0, 12)) {
            const cBtn = el('button', `${pName} (${fmt(pCnt)})`, `chip ${provSel.value === pName ? 'active' : ''}`);
            cBtn.type = 'button';
            cBtn.addEventListener('click', () => { provSel.value = pName; tsState.offset = 0; runTenderQuery(); });
            provStrip.appendChild(cBtn);
          }
        }
      }

      tbody.replaceChildren();
      if (!rows.length) {
        const tr = el('tr');
        const td = el('td', 'Seçili filtreye uygun ihale veya taşeron talebi bulunamadı. "⚡ Güncel İhaleleri Şimdi Canlı Tara" butonuna basabilir veya filtreleri genişletebilirsiniz.');
        td.colSpan = 7;
        td.style.textAlign = 'center';
        td.style.padding = '22px';
        tr.appendChild(td);
        tbody.appendChild(tr);
        return;
      }

      for (const r of rows) {
        const tr = el('tr');

        // 1. İhale / Proje & Kurum / Müteahhit
        const tdMain = el('td');
        tdMain.appendChild(el('div', r.title || '', 'firm-name'));
        tdMain.appendChild(el('div', r.organization || '', 'cat-label'));
        const locTxt = [r.district, r.city].filter(Boolean).join(', ');
        if (locTxt) tdMain.appendChild(el('div', locTxt, 'firm-addr'));
        const badgeRow = el('div', null, 'ts-badge-row');
        if (r.is_newly_discovered) badgeRow.appendChild(el('span', '🆕 Yeni Yakalandı', 'ts-new-badge'));
        if (r.ikn) badgeRow.appendChild(el('span', `İKN: ${r.ikn}`, 'ts-ikn-badge'));
        if (r.source_badge) badgeRow.appendChild(el('span', r.source_badge, 'cb-gh-badge'));
        if (r.is_hidden_spec && Array.isArray(r.hidden_spec_items) && r.hidden_spec_items.length) {
          badgeRow.appendChild(el('span', `🔍 Gizli Şartname: ${r.hidden_spec_items.slice(0, 3).join(' · ')}`, 'ts-hidden-spec-badge'));
        }
        if (r.contractor_name && r.status_code === 'awarded_subcontract') {
          badgeRow.appendChild(el('span', `🏆 Yüklenici: ${r.contractor_name}`, 'ts-winner-badge'));
        }
        tdMain.appendChild(badgeRow);
        tr.appendChild(tdMain);

        // 2. PPE Hesaplama & Takvim
        const tdPpe = el('td');
        const ppeBadge = el('span', `PPE ${r.ppe_score}/100 · ${r.category_short || ''}`, 'badge mx-ok');
        ppeBadge.title = formatPpeTooltip(r.ppe_breakdown);
        tdPpe.appendChild(ppeBadge);
        const stCls = (r.status_code === 'upcoming_urgent' || r.status_code === 'awarded_subcontract')
          ? 'is-urgent'
          : (r.status_code === 'active_open' ? 'is-open' : 'is-subcontract');
        tdPpe.appendChild(el('div', r.status_label || 'Aktif', `ts-status-pill ${stCls}`));
        if (r.tender_date_raw) {
          tdPpe.appendChild(el('div', `📅 ${r.tender_date_raw}`, 'firm-addr'));
        }
        tr.appendChild(tdPpe);

        // 3. Hesaplanan Ünite & Paket Hacmi
        const tdCalc = el('td');
        const pillWrap = el('div', null, 'cb-prod-pills');
        for (const p of (r.recommended_products || [])) {
          pillWrap.appendChild(el('span', p.short, 'cb-prod-pill'));
        }
        tdCalc.appendChild(pillWrap);
        tdCalc.appendChild(el('div', r.calculated_units_summary || r.quantity_summary || '', 'firm-addr'));
        if (r.estimated_budget_band) {
          tdCalc.appendChild(el('div', r.estimated_budget_band, 'ts-budget-note'));
        }
        tr.appendChild(tdCalc);

        // 4. Muhatap Birim
        const tdDept = el('td');
        tdDept.appendChild(el('div', r.target_department || 'İhale & Satın Alma Birimi', 'cat-label'));
        if (r.tender_method) tdDept.appendChild(el('div', r.tender_method, 'firm-addr'));
        tr.appendChild(tdDept);

        // 5. Telefon & WhatsApp
        const tdPh = el('td');
        const phs = r.phones || [];
        if (phs.length) {
          const cl = el('div', null, 'contact-list');
          for (const ph of phs.slice(0, 2)) cl.appendChild(el('span', ph, 'contact-item'));
          if (r.whatsapp_url) {
            const wa = el('a', '💬 WhatsApp', 'wa-btn');
            wa.href = r.whatsapp_url;
            wa.target = '_blank';
            wa.rel = 'noopener noreferrer';
            cl.appendChild(wa);
          }
          tdPh.appendChild(cl);
        } else {
          tdPh.appendChild(el('span', '—', 'contact-empty'));
        }
        tr.appendChild(tdPh);

        // 6. E-posta & Resmi Şartname (Satın Alma Öncelikli + Ulaşılabilir Kurumsal Mailler)
        const tdEm = el('td');
        const ems = prioritizeProcurementEmails(r.emails || [], r.website || r.official_url);
        const clEm = el('div', null, 'contact-list');
        for (const em of ems.slice(0, 3)) {
          const emSpan = el('span', em, 'contact-item');
          if (isProcurementEmail(em)) {
            emSpan.append(' ', el('span', '🎯 Satın Alma', 'badge proc-mail'));
          }
          clEm.appendChild(emSpan);
        }
        if (r.official_url) {
          const offA = el('a', '📄 Resmi İlan / Başvuru ↗', 'ext-link');
          offA.href = r.official_url;
          offA.target = '_blank';
          offA.rel = 'noopener noreferrer';
          clEm.appendChild(offA);
        }
        if (r.website && r.website !== r.official_url) {
          try {
            const u = new URL(r.website);
            const webA = el('a', u.hostname.replace(/^www\./, '') + ' ↗', 'ext-link');
            webA.href = u.href;
            webA.target = '_blank';
            webA.rel = 'noopener noreferrer';
            clEm.appendChild(webA);
          } catch (urlErr) {
            console.debug('Skip malformed website URL', urlErr);
          }
        }
        if (!clEm.childNodes.length) clEm.appendChild(el('span', '—', 'contact-empty'));
        tdEm.appendChild(clEm);
        tr.appendChild(tdEm);

        // 7. Manuel Teklif & İşlem (1-click Copy Brief + Yetkili Bul + Cari Kart)
        const tdAct = el('td');
        const actWrap = el('div', null, 'contact-list');

        const copyPitchBtn = el('button', '📋 Teklif Kopyala', 'btn btn-primary sm');
        copyPitchBtn.type = 'button';
        copyPitchBtn.title = 'Manuel e-posta veya WhatsApp ile göndermek için ihale/proje bilgilerine özel hazır teklif metnini kopyala';
        copyPitchBtn.addEventListener('click', async () => {
          const pitch = r.manual_pitch_text || `${r.organization} — ${r.title}`;
          try {
            if (navigator.clipboard && navigator.clipboard.writeText) {
              await navigator.clipboard.writeText(pitch);
            }
            copyPitchBtn.textContent = '✓ Metin Kopyalandı';
            setTimeout(() => { copyPitchBtn.textContent = '📋 Teklif Kopyala'; }, 2200);
          } catch (clipErr) {
            console.debug('Clipboard fallback', clipErr);
          }
        });
        actWrap.appendChild(copyPitchBtn);

        const harvBtn = el('button', '🎯 Yetkili Bul', 'btn btn-secondary sm');
        harvBtn.type = 'button';
        harvBtn.title = 'Kurum veya ana müteahhidin Teknik Ofis / Satın Alma telefon ve e-postalarını derinlemesine çıkar';
        harvBtn.addEventListener('click', () => {
          const cleanOrg = String(r.contractor_name || r.organization || '').replace(/\s*\([^)]*\)\s*/g, ' ').trim();
          if ($('kwInput')) $('kwInput').value = cleanOrg;
          if ($('kwScopeSelect')) $('kwScopeSelect').value = 'tr';
          if ($('kwCityInput')) $('kwCityInput').value = (r.city && r.city !== 'Türkiye Geneli') ? r.city : '';
          openWorkspace('keyword_harvester');
          if ($('kwHarvestBtn')) $('kwHarvestBtn').click();
        });
        actWrap.appendChild(harvBtn);

        const cariBtn = el('button', '+ Cari Kart', 'btn btn-secondary sm');
        cariBtn.type = 'button';
        cariBtn.addEventListener('click', () => {
          openQuickPartyModal({
            name: r.organization || r.title,
            city: r.city,
            district: r.district,
            address: r.title,
            phones: phs,
            emails: ems,
            nace_code: '41.20',
            efatura: true,
          }, currentFilters());
        });
        actWrap.appendChild(cariBtn);
        tdAct.appendChild(actWrap);
        tr.appendChild(tdAct);

        tbody.appendChild(tr);
      }
    }

    async function runTenderQuery() {
      const mySeq = ++tsState.seq;
      if (tsState.abortCtrl) tsState.abortCtrl.abort();
      const ctrl = new AbortController();
      tsState.abortCtrl = ctrl;
      if (searchBtn) {
        searchBtn.disabled = true;
        searchBtn.textContent = 'Hesaplanıyor…';
      }
      if (statusSum) statusSum.textContent = 'İhale, TOKİ ve müteahhit talepleri sorgulanıyor…';
      try {
        if (!turboConnected) await probeTurboBridge(true);
        if (mySeq !== tsState.seq) return;
        if (!turboConnected) {
          if (statusSum) statusSum.textContent = 'Sunucu bağlantısı bekleniyor…';
          return;
        }
        const data = await turboApi('industrial/tenders_signals', {
          category_type: catSel ? catSel.value : '',
          ownership_tier: tsState.ownershipTier || 'all',
          signal_nature: tsState.signalNature || 'all',
          product: prodSel ? prodSel.value : '',
          status_filter: statusSel ? statusSel.value : 'all',
          province: provSel ? provSel.value : '',
          contact_mode: contactSel ? contactSel.value : 'all',
          q: searchInp ? searchInp.value.trim() : '',
          offset: tsState.offset,
          limit: tsState.limit,
        }, 35000, ctrl.signal);
        if (mySeq !== tsState.seq) return;
        tsState.hasQueried = true;
        renderTenderRows(data);
      } catch (err) {
        if (err && err.name === 'AbortError') return;
        if (mySeq !== tsState.seq) return;
        if (statusSum) statusSum.textContent = 'Sorgu hatası: ' + (err.message || err);
      } finally {
        if (mySeq === tsState.seq && searchBtn) {
          searchBtn.disabled = false;
          searchBtn.textContent = 'Güncel Talepleri Listele';
        }
      }
    }

    async function exportTenderFile(ext) {
      if (!turboConnected) await probeTurboBridge(true);
      if (!turboConnected) return;
      try {
        const res = await authedLocalFetch(`${LOCAL_API}/api/industrial/tenders_signals/export.${ext}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            category_type: catSel ? catSel.value : '',
            ownership_tier: tsState.ownershipTier || 'all',
            signal_nature: tsState.signalNature || 'all',
            product: prodSel ? prodSel.value : '',
            status_filter: statusSel ? statusSel.value : 'all',
            province: provSel ? provSel.value : '',
            contact_mode: contactSel ? contactSel.value : 'all',
            q: searchInp ? searchInp.value.trim() : '',
            rows: tsState.rows,
          }),
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const blob = await res.blob();
        const a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = `guncel-ihale-ve-taseron-talepleri.${ext}`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(a.href), 5000);
      } catch (err) {
        if (statusSum) statusSum.textContent = 'İhracat hatası: ' + (err.message || err);
      }
    }

    for (const btn of modeTabBtns) {
      btn.addEventListener('click', () => {
        const targetCat = btn.getAttribute('data-ts-tab') || '';
        if (catSel) catSel.value = targetCat;
        tsState.offset = 0;
        syncModeTabsUI();
        runTenderQuery();
      });
    }
    for (const tBtn of tierBtns) {
      tBtn.addEventListener('click', () => {
        tsState.ownershipTier = tBtn.getAttribute('data-ts-tier') || 'all';
        tsState.offset = 0;
        syncModeTabsUI();
        runTenderQuery();
      });
    }
    for (const nBtn of natureBtns) {
      nBtn.addEventListener('click', () => {
        tsState.signalNature = nBtn.getAttribute('data-ts-nature') || 'all';
        tsState.offset = 0;
        syncModeTabsUI();
        runTenderQuery();
      });
    }
    for (const kBtn of tsKpiBtns) {
      kBtn.addEventListener('click', () => {
        const kpiKey = kBtn.getAttribute('data-ts-kpi') || 'all';
        const curActive = computeActiveTsKpiKey();
        const targetKey = (kpiKey === curActive && kpiKey !== 'all') ? 'all' : kpiKey;

        if (catSel) catSel.value = '';
        if (contactSel) contactSel.value = 'all';
        tsState.ownershipTier = 'all';
        tsState.signalNature = 'all';

        if (targetKey === 'direct_buy' && catSel) {
          catSel.value = 'dogrudan_temin_direkt';
        } else if (targetKey === 'semi_private') {
          tsState.ownershipTier = 'yari_kamu_ozel';
        } else if (targetKey === 'kamu_toki' && catSel) {
          catSel.value = 'kamu_toki_group';
        } else if (targetKey === 'subcontractor' && catSel) {
          catSel.value = 'taseron_muteahhit';
        } else if (targetKey === 'with_contact' && contactSel) {
          contactSel.value = 'any_contact';
        }

        tsState.offset = 0;
        syncModeTabsUI();
        runTenderQuery();
      });
    }
    if (searchBtn) searchBtn.addEventListener('click', () => { tsState.offset = 0; syncModeTabsUI(); runTenderQuery(); });
    for (const sel of [catSel, prodSel, statusSel, provSel, contactSel]) {
      if (sel) sel.addEventListener('change', () => { tsState.offset = 0; syncModeTabsUI(); runTenderQuery(); });
    }
    if (searchInp) {
      searchInp.addEventListener('keydown', e => {
        if (e.key === 'Enter') {
          tsState.offset = 0;
          runTenderQuery();
        }
      });
    }
    if (liveScanBtn) {
      liveScanBtn.addEventListener('click', async () => {
        liveScanBtn.disabled = true;
        liveScanBtn.textContent = '⏳ Şartnameler Taranıyor…';
        if (statusSum) statusSum.textContent = '81 ilde tam metin şartnameler (.xlsx/.pdf/.docx BOQ), gizli kalemler, 22/d & 26DT, Holding/Otel/OSB, ilan.gov.tr, TOKİ ve kazanan müteahhitler canlı taranıyor…';
        try {
          if (!turboConnected) await probeTurboBridge(true);
          const scanRes = await turboApi('industrial/tenders_signals/scan_live', { include_network: true }, 95000);
          tsState.offset = 0;
          await runTenderQuery();
          if (statusSum && scanRes) {
            statusSum.textContent = `✓ Canlı Radar & Şartname taraması tamamlandı: ${fmt(scanRes.total_indexed || 0)} aktif fırsat (🔴 Sıcak Tarihli: ${fmt(scanRes.dated_live_indexed || 0)} · 🔍 Gizli Şartname: ${fmt(scanRes.hidden_spec_indexed || 0)} · 🏆 Kazanan/Şantiye: ${fmt(scanRes.awarded_winner_indexed || 0)} · 🆕 Yeni: ${fmt(scanRes.newly_discovered || 0)} · Elenen Eski: ${fmt(scanRes.skipped_expired || 0)}).`;
          }
        } catch (err) {
          if (statusSum) statusSum.textContent = 'Canlı tarama uyarısı: ' + (err.message || err);
        } finally {
          liveScanBtn.disabled = false;
          liveScanBtn.textContent = '⚡ Şimdi Canlı Radar & Şartname Tara';
        }
      });
    }
    if (prevBtn) prevBtn.addEventListener('click', () => { tsState.offset = Math.max(0, tsState.offset - tsState.limit); runTenderQuery(); });
    if (nextBtn) nextBtn.addEventListener('click', () => { tsState.offset += tsState.limit; runTenderQuery(); });
    if (expXlsxBtn) expXlsxBtn.addEventListener('click', () => exportTenderFile('xlsx'));
    if (expCsvBtn) expCsvBtn.addEventListener('click', () => exportTenderFile('csv'));

    window.__loadTenderSignals = () => {
      if (!tsState.hasQueried) runTenderQuery();
    };
  }

  // Bootstrap Application (Synchronous UI init first so controls are never blank or unresponsive)
  async function boot() {
    initMotion();
    populateCities();
    if ($('citySelect') && !$('citySelect').value) {
      $('citySelect').value = '__all__';
    }
    if ($('exportCitySelect') && !$('exportCitySelect').value) {
      $('exportCitySelect').value = '__all__';
    }
    const initialCity = $('citySelect') ? $('citySelect').value : '__all__';
    populateDistricts(initialCity !== '__all__' ? initialCity : '');
    bindEvents();
    initCommercialBuyersController();
    initTenderSignalsController();
    resetResultsView();

    try {
      await ensureManifestLoaded();
      if (manifest && manifest.shards && Object.keys(manifest.shards).length > 0) {
        const curCity = $('citySelect') ? $('citySelect').value : '__all__';
        populateDistricts(curCity !== '__all__' ? curCity : '');
      }
    } catch {
      // Fallback defaults remain active
    }

    await probeTurboBridge();
  }

  // Global Bridge
  window.openWorkspace = openWorkspace;
  window.openQuickPartyModal = openQuickPartyModal;

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
