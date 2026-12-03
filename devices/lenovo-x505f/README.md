# Lenovo-X505F-Mainline v0.1

Eksperymentalny projekt dla Lenovo Tab M10 HD TB-X505F / Snapdragon 429. Pierwszy etap: kompilacja referencyjna ARM64 w GitHub Actions. **To nie jest gotowy kernel ani ROM dla Lenovo. Nie flashuj artefaktow.**

## Uruchomienie

1. Utworz puste repozytorium `Lenovo-X505F-Mainline` na https://github.com/new. Publiczne repo pozwala korzystac ze standardowych runnerow bez oplat za minuty; sprawdz ograniczenia swojego konta. Nie publikuj dumpow urzadzenia ani danych prywatnych.
2. Rozpakuj ZIP. Skopiuj jego zawartosc, wlacznie z ukrytym katalogiem `.github`, do katalogu repo. Nie umieszczaj dodatkowego folderu ponad `.github`.
3. Wyslij pliki na galaz `main`. Workflow uruchomi obie kompilacje przy pierwszym pushu. Mozesz tez wejsc w Actions -> Build reference ARM64 kernels (not flashable) -> Run workflow i wybrac jeden target.
4. Po udanym buildzie pobierz artefakt z zakladki podsumowania runu. Przy bledzie sprawdz log joba oraz artefakt diagnostics.

Domyslnie CI buduje Image.gz i referencyjne DTB, nie buduje modulow. W recznym uruchomieniu `build_modules` mozna wlaczyc (wieksze zuzycie dysku i czasu). Brak modulu w artefakcie domyslnym nie oznacza braku sterownika w zrodlach. Obie wersje korzystaja z konfiguracji postmarketOS wskazanej w dokumentacji referencyjnego portu Samsunga, bez fragmentow Androida. To baza dla natywnego Linuxa, nie gotowy Android 13.

## Zrodla

| Target | Repository | Branch |
| --- | --- | --- |
| mainline-7.1.3 | https://github.com/msm89x7-mainline/linux | msm89x7/7.1.3 |
| samsung-7.2.8 | https://github.com/yarons/linux_msm89x7 | gtowifi/android-7.2.8-r21 |
| configuration | https://github.com/yarons/gtowifi_lineageos | lineage-23.2 |

Konfiguracja: `kconfigs/config-postmarketos-qcom-msm89x7.aarch64`. Dokumentacja: https://github.com/yarons/gtowifi_lineageos . Repo pobiera wskazane galezie, sprawdza numer kernela i zapisuje dokladne SHA commitow w `build-info.txt`. Nie jest to jeszcze build przypiety do pelnych SHA przed rozpoczeciem. W CI wylaczamy debug info i zewnetrzne sciezki certyfikatow, aby ograniczyc miejsce i bledy konfiguracji. Nie dodajemy poprawek Androida ani Lenovo.

## Artefakty

- `Image.gz`: skompresowany kernel ARM64, NIE Android boot.img.
- `reference-dtbs/`: DTB dla urzadzen referencyjnych SDM429/439, NIE gotowy DTB Lenovo.
- `kernel.config` i `reference-input.config`: rzeczywista i wejsciowa konfiguracja.
- `hardware-audit.txt`: statyczna inspekcja symboli GPU, Venus/Iris, V4L2, DTS i innych sterownikow; nie potwierdza dzialania sprzetu.
- `build-info.txt`, `kernel-release.txt`, `build.log`, `SHA256SUMS`: pochodzenie i kontrola plikow.
- `modules.tar.gz`: tylko jesli opcja build_modules jest wlaczona i build zakonczony sukcesem.

Nie ma jeszcze boot.img, lk2nd dla Lenovo, rootfs, obrazu SD ani gotowego ROM. Nie ma automatycznego flashowania. Zobacz `docs/ROADMAP.md`.

## Odczyt danych z tabletu

Na komputerze z adb i wlaczonym debugowaniem USB: `bash scripts/collect-device-info.sh`. Skrypt wykonuje tylko odczyt. Na Windows mozna uzyc Git Bash z adb w PATH. Wynik zapisuje sie lokalnie w `device-info-local/`, ignorowanym przez git. Przejrzyj go przed udostepnieniem. Nie przesylaj dumpow boot, persist, modem ani innych obrazow partycji do publicznego repo.

Na tablecie bez komputera (np. Termux): `uname -a`, `getprop ro.board.platform`, `getprop ro.product.device`, `getprop ro.product.cpu.abilist`, `cat /proc/swaps`. Dane plyty i oryginalnego obrazu startowego beda potrzebne do kolejnego etapu, ale nie sa wymagane do pierwszej kompilacji referencyjnej.

## Lokalne testy i ograniczenia

`bash -n scripts/build-kernel.sh && bash -n scripts/collect-device-info.sh` oraz `python3 -m unittest discover -s tests -v`. Testy sprawdzaja format sztucznych probek, nie uruchamiaja kernela. Pierwsze rzeczywiste pobranie zrodel i kompilacja musza zostac zweryfikowane przez GitHub Actions. Status sprzetu pozostaje nieznany dla Lenovo.

Skrypty projektu nie zawieraja kodu kernela. Kernel Linux pozostaje na licencji jego repozytorium. Jezeli publicznie rozpowszechniasz binaria, zapewnij odpowiadajace im pelne zrodla, konfiguracje, ewentualne patche i skrypty budowania zgodnie z GPLv2.
