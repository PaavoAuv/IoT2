# Terassivalo – älykäs IoT-valaistusjärjestelmä

**Sovelluksen tuotteistaminen | Kurssiprojekti | Esitys 10.12.2026 klo 8.00**

Terassivalo laajentaa aikaisempaa Home Assistant / Shelly -terassivalaistusratkaisua erillisellä Pico W -ohjaimella. Prototyyppi mittaa ympäristön valaistusta BH1750-anturilla, ohjaa pienjännite-LEDiä ja tallentaa mittaukset SQLite-tietokantaan. Selainkäyttöliittymästä voidaan ohjata laitetta ja tutkia historiaa. Aiempi Shelly-ohjaus jää ennalleen; uusi prototyyppi ei ohjaa suoraan 230 V terassivaloja. Haluttaessa käyttöliittymä voidaan avata Home Assistantista.

## Lisätoiminnallisuus

Uutena ominaisuutena on Picon itsenäinen adaptiivinen PWM-kirkkaudensäätö, hystereesi ja verkkokatkon sieto. Aiempi järjestelmä sytytti valot asetetun lux-rajan perusteella. Nyt valo himmenee valaistuksen lisääntyessä. Käyttäjä voi vaihtaa automaatti- ja manuaalitilojen välillä, muuttaa sytytysrajaa sekä valita maksimikirkkauden. Asetukset tallennetaan sekä palvelimelle että Picossa paikalliseen tiedostoon, kun ne muuttuvat.

- Automaattitila sytyttää LEDin, kun lux < raja. Sammutus tapahtuu, kun lux ≥ raja + max(2 lx, 10 % rajasta). Tämä vähentää edestakaista kytkeytymistä.
- Kun automaattitila on aktiivinen, PWM-prosentti = pyöristetty maksimikirkkaus × max(0,20; min(1; 1 − lux/raja)). Esimerkiksi 50 lx rajalla ja 75 % maksimilla 0 lx antaa 75 %, 25 lx noin 38 % ja 40 lx noin 15 %.
- Manuaalitilassa kytkin ohittaa automatiikan ja PWM seuraa valittua kirkkausprosenttia.
- Anturivirhe sammuttaa LEDin automaattitilassa. Manuaalitila toimii anturista riippumatta.
- Picossa viimeiset asetukset pysyvät käytössä verkkokatkon aikana. Palvelin vastaanottaa uusia mittauksia yhteyden palauduttua; katkon ajalta ei puskuroita mittauksia. Backendin asetukset ovat ensisijaiset jälleenyhdistämisen jälkeen.
- Selain näyttää yhteyden, anturivirheet ja Picon vahvistamat asetukset. Historia sisältää aikavälikeskiarvot, minimi- ja maksimiarvot, lukumäärän ja CSV-viennin. Mittausten säilytys on 30 vrk (poisto seuraavan mittauksen saapuessa).

## Järjestelmän rakenne

![Lohkokaavio](documentation/lohkokaavio.png)

| Osa | Toteutus |
|---|---|
| Laitekoodi | MicroPython: `pico/main.py`, `pico/control.py` |
| Backend | Python 3.10+ standardikirjasto: `backend/server.py` |
| Tietovarasto | SQLite: settings ja samples |
| Frontend | `frontend/index.html`, `style.css`, `app.js` |
| Rajapinta | HTTP/JSON, paikallinen Wi-Fi, Pico lähettää noin 5 s välein |
| Aikaisempi ratkaisu | Shelly + Home Assistant, erillinen; valinnainen Webpage-kortti |

### Vuokaavio

![Vuokaavio](documentation/vuokaavio.png)

### Piirikaavio ja komponentit

![Piirikaavio](documentation/piirikaavio.png)

Tarvikkeet: Raspberry Pi Pico W (tai WH), BH1750 3,3 V yhteensopiva anturimoduuli, tavallinen pienjännite-LED, 330 Ω vastus, koekytkentälevy, hyppyjohtimet, dataa tukeva micro-USB-kaapeli sekä tietokone tai Raspberry Pi 5. Pico W tarvitsee 2,4 GHz WLANin. Valitse esimerkiksi punainen LED, jonka kynnysjännite sopii 3,3 V lähtöön.

| Pico (GPIO / fyysinen pinni) | Kytkentä |
|---|---|
| 3V3(OUT) / 36 | BH1750 VCC |
| GND / 8 | BH1750 GND ja ADDR (jos pinni on käytettävissä) |
| GP4 / 6 | BH1750 SDA |
| GP5 / 7 | BH1750 SCL |
| GP15 / 20 | 330 Ω vastus → LEDin anodi |
| GND / 18 | LEDin katodi |

Kytke johdot virrattomana. Tarkista anturimoduulin oma pinnijärjestys; I²C-vetovastusten tulee olla 3,3 volttiin. Useissa BH1750-moduuleissa ne ovat valmiina. Jos niitä ei ole, lisää esimerkiksi 4,7 kΩ SDA- ja SCL-linjoista 3,3 volttiin. Anturin osoite on 0x23 (ADDR low). Sijoita anturi niin, ettei LEDin oma valo vääristä mittausta. **Älä kytke verkkosähköä tai suuritehoista LED-kuormaa Picoon.** Tämä on pienjänniteprototyyppi.

## Käyttöönotto

### 1. Palvelin Raspberry Pi 5:ssä (Docker)

Pura projektin ZIP ja kopioi kansio Raspberry Pi 5:een. Samassa koneessa voi edelleen olla nykyinen Home Assistant -kontti. Käytä vapaata porttia 8080.

```bash
cd terassivalo
cp .env.example .env
python3 -c 'import secrets; print(secrets.token_hex(24))'
nano .env
```

Korvaa `.env`-tiedoston esimerkkiavain juuri luodulla satunnaisella avaimella (säilytä `DEVICE_TOKEN=`). Älä julkaise avainta GitHubissa.

```bash
docker compose up -d --build
docker compose logs -f
hostname -I
```

Avaa selaimella `http://PI:N_IP:8080` (korvaa PI:N_IP oikealla IPv4-osoitteella, esim. `http://192.168.1.100:8080`). Jos portti 8080 on varattu, vaihda compose.yaml:ssa isäntäkoneen portti esim. `8081:8080` ja käytä 8081 myös Picossa/selaimessa. SQLite-tiedosto syntyy `data/lighting.db`-polkuun ja säilyy konttien uudelleenkäynnistyksissä.

### 2. Vaihtoehto: palvelin ilman Dockeria

Python 3.10 tai uudempi; ulkoisia Python-paketteja ei tarvita. Suorita projektin juurihakemistossa.

Linux / Raspberry Pi:

```bash
export DEVICE_TOKEN='OMA_SATUNNAINEN_AVAIN'
export HOST=0.0.0.0
python3 backend/server.py
```

Windows PowerShell:

```powershell
$env:DEVICE_TOKEN = 'OMA_SATUNNAINEN_AVAIN'
$env:HOST = '0.0.0.0'
python backend/server.py
```

Windowsissa tarkista IPv4-osoite komennolla `ipconfig`. Salli tarvittaessa TCP 8080 vain yksityisessä verkossa. `HOST=127.0.0.1` riittää samalla tietokoneella ajettavaan simulaatioon.

### 3. Pico W:n käyttöönotto

1. Asenna Thonny ja Pico W:lle tarkoitettu MicroPython UF2: https://micropython.org/download/RPI_PICO_W/. Pidä BOOTSEL-painike pohjassa USB:n liittämisen aikana ja kopioi UF2 RPI-RP2-asemalle. Valitse Thonnyssa MicroPython (Raspberry Pi Pico) ja oikea sarjaportti.
2. Tee piirikaavion kytkennät virrattomana ja yhdistä USB.
3. Avaa `pico/config.example.py`, täytä Wi-Fi-nimi, Wi-Fi-salasana, palvelimen IPv4, portti ja sama `DEVICE_TOKEN` kuin backendissä. Tallenna **Picoon** nimellä `config.py` (ei vain tietokoneelle).
4. Tallenna `pico/control.py` ja `pico/main.py` Picon juureen samoilla nimillä. Ulkoisia MicroPython-kirjastoja ei tarvita.
5. Käynnistä Pico uudelleen. Tarkastele Thonnyn konsolia, jos yhteys ei toimi. Selain näyttää Picon online-tilan, kun ensimmäinen mittaus saapuu. LEDiä voi ohjata käyttöliittymästä.
6. Anturin osoitteen tarkistus tarvittaessa (pysäytä `main.py` Ctrl+C): `from machine import Pin, I2C; print(I2C(0,sda=Pin(4),scl=Pin(5)).scan())`. Odotettu tulos `[35]` eli 0x23. Jos tulos on `[92]`, ADDR on high (0x5C); korjaa kytkentä tai koodin `ADDR` vastaamaan moduulia. Käynnistä laite uudelleen.

### 4. Käyttöliittymän käyttö

- Avaa selaimessa palvelimen osoite. Yläosan korteissa näkyvät viimeisin lux-arvo, Picon todellinen PWM, tilatieto ja valitun jakson keskiarvo.
- Valitse manuaalinen tila, kytke LED päälle ja valitse kirkkaus. Paina **Tallenna asetukset**. Palvelin tallentaa komennon, Pico noutaa sen seuraavassa yhteydenotossa. Seuraava raportti vahvistaa asetukset; normaalisti ohjaus reagoi noin 5 sekunnissa ja vahvistus voi viedä noin 10 sekuntia.
- Valitse automaattitila ja aseta esim. 50 lx, 75 %. Peitä anturi tai muuta ympäristön valoa. Tarkastele PWM-arvoa. LEDin kirkkaus ei ole välttämättä lineaarinen silmälle; PWM-prosentti on ohjaussignaali, ei mitattu valovirta.
- Valitse historia 1 h, 6 h, 24 h, 7 vrk tai 30 vrk. Kaavio käyttää ryhmiteltyjä keskiarvoja; minimi, maksimi ja CSV perustuvat raakadataan. CSV:n aikaleima on Unix UTC ja käyttöliittymä näyttää selaimen paikallisen ajan.
- Katkaise tarvittaessa Wi-Fi tai pysäytä backend testataksesi offline-tilan. Pico jatkaa edellisillä asetuksilla. Palvelimen online-tila vaihtuu offlineen 20 s viimeisimmän mittauksen jälkeen (selaimen päivitysväli noin 5 s).

### 5. Home Assistant (valinnainen)

Lisää olemassa olevaan dashboardiin Webpage-kortti (`homeassistant/dashboard.example.yaml`) ja osoitteeksi uuden backendin IP. Jos HA käyttää HTTPS:ää, selain voi estää HTTP-sisällön upotuksen. Avaa silloin käyttöliittymä erilliseen välilehteen tai käytä asianmukaisesti suojattua HTTPS-välityspalvelinta. Shelly-automaatioon ei tehdä muutoksia.

### 6. Simulaatio ilman laitteita

Käynnistä backend, ja toisessa terminaalissa:

```bash
python3 tests/simulator.py --token OMA_SATUNNAINEN_AVAIN
```

Avaa `http://127.0.0.1:8080`. Simulaattori tuottaa keinotekoista vaihtuvaa lux-dataa ja käyttää samaa ohjausalgoritmia kuin Pico. Selaimessa tilatieto näyttää Pico online, koska simulaattori käyttää samaa rajapintaa. Ilmoita esityksessä selvästi, jos demo on simulaatio. Älä käytä simulaattoria ja oikeaa Picoa samaan aikaan (järjestelmä on yhden laitteen prototyyppi). Erota testidata oikeasta datasta käyttämällä simulaatiolle eri `DB_PATH`-tiedostoa.

## Rajapinta ja tietokanta

| Menetelmä ja polku | Tehtävä |
|---|---|
| GET `/api/status` | Palvelimen asetukset, viimeinen näyte ja online-tila |
| GET `/api/settings` | Tallennetut asetukset |
| POST `/api/settings` | Ohjausasetusten tallennus, JSON |
| POST `/api/device` | Picon näyte ja käytössä olevat asetukset; palauttaa uudet asetukset |
| GET `/api/history?hours=24` | Ryhmitelty historia ja tilastot |
| GET `/api/export.csv?hours=24` | Raakamittausten CSV |

Asetusesimerkki: `{"mode":"auto","enabled":false,"brightness":75,"threshold":50}`. Picon näyte: `{"lux":25,"output":38,"applied":{"mode":"auto","enabled":false,"brightness":75,"threshold":50}}`. Picon POST edellyttää `X-Device-Token`-otsaketta. Käyttöliittymän ohjaus-API ei sisällä käyttäjätunnistusta: **käytä vain luotetussa lähiverkossa, älä avaa porttia internetiin.** HTTP-liikenne ei ole salattu. Julkinen tuotantokäyttö vaatisi TLS:n, käyttäjätunnistuksen, kovennuksen ja laitekohtaiset tunnisteet.

SQLite: `settings(id, body)` sisältää yhden JSON-asetusrivin; `samples(id, ts, lux, output, applied)` sisältää aikaleiman, lux-arvon (NULL virheessä), PWM-prosentin ja Picon käyttämät asetukset. Aikaleimaindeksi nopeuttaa historihakua. Tietokannan varmuuskopio: pysäytä palvelu ja kopioi `data/lighting.db` turvalliseen paikkaan.

## Testausraportti

**1.12.2026 – ohjelmistotestaus kehitysympäristössä.** Testit käyttivät CPythonia, tilapäistä SQLite-tietokantaa sekä oikeaa paikallista HTTP-palvelinta. Käyttäjän fyysistä Picoa, anturia, LEDiä tai kotiverkkoa ei ollut käytettävissä. Alla olevat laitetestit ovat suoritusohjeita, eivät väitettyjä testituloksia.

Aja testit projektin juuresta:

```bash
python -m unittest discover -s tests -v
python -m py_compile backend/server.py pico/control.py pico/main.py tests/simulator.py
node --check frontend/app.js
```

| Automaattinen testi | Odotettu tulos | Tulos |
|---|---|---|
| Pimeä / valoisa | 75 % / 0 % oletuksilla | OK |
| Hystereesi | 52 lx säilyttää aiemman tilan, 55 lx sammuttaa | OK |
| Adaptiivinen PWM | Kirkkaus kasvaa pimeässä, 25 lx → 38 % | OK |
| Manuaalitila | PWM 42 % tai 40 % valinnan mukaan, OFF 0 % | OK |
| Anturivirhe | Automaattitilan PWM 0 % | OK |
| Asetusten validointi | Virheelliset arvot hylätään | OK |
| Frontendin tiedostot | HTML, JS ja CSS toimitetaan HTTP:llä | OK |
| Ohjausketju | Komento → Picoa vastaava logiikka → vahvistettu tila | OK |
| Historia ja CSV | Kolme näytettä, 2 kelvollista, keskiarvo 20 lx | OK |
| Laiteavain | Väärä avain → HTTP 401 | OK |
| Virheellinen API-data | HTTP 400 | OK |
| Tallennus | SQLite-asetukset ja näytteet säilyvät uudelleenavaamisessa | OK |
| Offline ja säilytys | Vanhentunut näyte → offline, yli 30 vrk poistetaan | OK |

**Yhteensä: 13/13 automaattista testiä läpäisty.** Python-tiedostojen syntaksitarkastus ja JavaScriptin Node-syntaksitarkastus läpäisty. Varsinainen MicroPython-ajonaikainen yhteensopivuus, Wi-Fi, selaimen visuaalinen toiminta ja Docker-asennus varmistetaan käyttöympäristössä. Automaattisen testiajon loki: [test-output.txt](documentation/test-output.txt).

### Fyysisen laitteen hyväksymistestaus (täytetään toteutuksen jälkeen)

| ID | Testi / hyväksymiskriteeri | Tulos ja havainnot |
|---|---|---|
| H1 | I²C scan löytää 0x23; lux muuttuu anturia peitettäessä | Ei testattu |
| H2 | Selain näyttää oikean Picon online-tilan ja uusia arvoja | Ei testattu |
| H3 | Manuaali 0/25/50/100 % ja OFF näkyvät LEDissä | Ei testattu |
| H4 | Automaattitila syttyy pimeässä, kirkkaus muuttuu ja sammuu yli rajan | Ei testattu |
| H5 | Katkaise WLAN, varmista paikallinen toiminta ja yhdistä uudelleen | Ei testattu |
| H6 | Picon uudelleenkäynnistys ilman WLANia säilyttää viimeiset asetukset | Ei testattu |
| H7 | Irrota anturi virrattomana ja käynnistä, automaattitila jää pois | Ei testattu |
| H8 | Backendin uudelleenkäynnistys säilyttää datan ja asetukset | Ei testattu laitteella |
| H9 | Selain: historian aikavälit, CSV, asetusten kuittaus | Ei testattu selaimessa |
| H10 | Docker Pi 5:ssä, mahdollinen HA-kortti | Ei testattu |

Kirjaa todellinen päivämäärä, testaaja, tulos ja mahdolliset korjaukset tähän taulukkoon ennen palautusta. Ota valokuva kytkennästä ja kuvakaappaus oikeasta mittausdatasta esitystä varten.

## Vianhaku

| Ongelma | Tarkista |
|---|---|
| Pico offline | 2,4 GHz WLAN, IP, portti, sama token, palomuuri, Thonny-konsoli |
| Anturivirhe | 3,3 V, GND, SDA/SCL, I²C-osoite, vetovastukset |
| LED ei syty | LEDin napaisuus, vastus, GP15, tila, kirkkaus ja lux-raja |
| Komento ei vahvistu | Odota seuraavat kaksi Picon raporttia ja tarkista yhteys |
| Ei historiaa | Ensimmäinen näyte, valittu aikaväli, tietokannan käyttöoikeudet |
| HA ei näytä sivua | HTTP/HTTPS mixed content tai IP-osoite; avaa erilliseen välilehteen |

## GitHubiin julkaiseminen

Luo ryhmälle tyhjä GitHub-repositorio. Projektin juurihakemistossa:

```bash
git init
git add .
git commit -m "Terassivalo IoT -projektin ensimmäinen versio"
git branch -M main
git remote add origin https://github.com/RYHMA/REPOSITORIO.git
git push -u origin main
```

Korvaa osoite oikealla. `.gitignore` estää paikallisen Wi-Fi-konfiguraation, tokenin sisältävän `.env`:n, tietokannan ja välimuistitiedostojen lisäämisen. Älä lisää salaisuuksia käsin. Lisää ryhmän jäsenten nimet ja omat laitetestitulokset README:hen ennen palautusta.

## Lähteet

- Raspberry Pi Pico -dokumentaatio: https://www.raspberrypi.com/documentation/microcontrollers/pico-series.html
- MicroPython Pico W -firmware: https://micropython.org/download/RPI_PICO_W/
- ROHM BH1750FVI -datalehti (mittausaika, I²C ja lux-muunnos): https://www.datasheetbank.com/en/datasheet-html/190684/ROHM/7page/BH1750FVI.html
- Python SQLite: https://docs.python.org/3/library/sqlite3.html

## Jatkokehitys

Oikean valaisimen ohjaus asianmukaisesti mitoitetun pienjänniteajurin kautta, puskuroidut offline-mittaukset, salattu yhteys, käyttäjähallinta, monilaitetuki ja pitkäkestoinen käyttökokeilu.

### Selainautomaatio (valinnainen lisätesti)

`tests/browser_test.py` tarkistaa Chromiumissa asetusten tallennuksen, simuloidun laitteen kuittauksen, kaavion, CSV-latauksen ja mobiilileveyden. Asenna testiriippuvuudet tarvittaessa `python -m pip install playwright` ja `python -m playwright install chromium`, sitten `python tests/browser_test.py --screenshot`. Kehitysympäristössä selaimen järjestelmänvalvojan käytäntö esti paikallisen URL:n avaamisen (`ERR_BLOCKED_BY_ADMINISTRATOR`), joten testi jäi suorittamatta; tästä ei voi päätellä käyttöliittymän toimivuutta. Lokitiedosto: `documentation/browser-test-output.txt`. HTML/CSS/JS-tiedostojen HTTP-toimitus ja JS-syntaksi kuitenkin läpäisivät automaattiset testit. Tarkista selaintesti omassa ympäristössä.
