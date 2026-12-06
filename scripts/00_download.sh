#!/usr/bin/env bash
# Download and unpack all raw inputs into data/raw/ (about 3 GB of downloads, 7 GB unpacked).
# Usage: bash scripts/00_download.sh [MASTR_EXPORT_URL]
# The MaStR full export is republished daily; take the current link from
# https://www.marktstammdatenregister.de/MaStR/Datendownload
set -euo pipefail
cd "$(dirname "$0")/.."
RAW=data/raw; AUX=$RAW/aux; X=$AUX/x
mkdir -p "$RAW/mastr" "$X"
get() { [ -s "$2" ] || curl -fSL -A "Mozilla/5.0" -o "$2" "$1"; }

# Marktstammdatenregister (Bundesnetzagentur), full export
MASTR_URL=${1:-https://download.marktstammdatenregister.de/Gesamtdatenexport_20261206_26.2.zip}
get "$MASTR_URL" "$RAW/mastr/mastr.zip"

# Census 2022, 100 m grid (Destatis)
Z=https://www.destatis.de/static/DE/zensus/gitterdaten
for f in Zensus2022_Bevoelkerungszahl Eigentuemerquote_in_Gitterzellen Gebaeude_mit_Wohnraum_nach_Gebaeudetyp_Groesse \
         Gebaeude_nach_Baujahr_Jahrzehnte Durchschnittsalter_in_Gitterzellen Gebaeude_mit_Wohnraum_nach_Energietraeger_der_Heizung \
         Religion Zensus2022_Durchschn_Nettokaltmiete Auslaenderanteil_in_Gitterzellen Durchschnittliche_Haushaltsgroesse_in_Gitterzellen \
         Durchschnittliche_Wohnflaeche_je_Bewohner_in_Gitterzellen Alter_in_infrastrukturellen_Altersgruppen; do
  get "$Z/$f.zip" "$AUX/$f.zip"
  unzip -qjo "$AUX/$f.zip" '*100m-Gitter.csv' -d "$X"
done

# Administrative areas with population (BKG VG250-EW)
get https://daten.gdz.bkg.bund.de/produkte/vg/vg250-ew_ebenen_1231/aktuell/vg250-ew_12-31.utm32s.gpkg.ebenen.zip "$AUX/vg250-ew_12-31.utm32s.gpkg.ebenen.zip"
unzip -qo "$AUX/vg250-ew_12-31.utm32s.gpkg.ebenen.zip" -d "$X"

# Postcode areas (OpenStreetMap contributors, ODbL)
get https://github.com/yetzt/postleitzahlen/releases/latest/download/postleitzahlen.geojson.br "$AUX/postleitzahlen.geojson.br"
[ -s "$X/plz.geojson" ] || python3 -c "import brotli,sys; open(sys.argv[2],'wb').write(brotli.decompress(open(sys.argv[1],'rb').read()))" "$AUX/postleitzahlen.geojson.br" "$X/plz.geojson"

# Global radiation 1991-2020 (DWD Climate Data Center)
get https://opendata.dwd.de/climate_environment/CDC/grids_germany/multi_annual/radiation_global/grids_germany_multi_annual_radiation_global_1991_2020.zip "$AUX/grids_germany_multi_annual_radiation_global_1991_2020.zip"
unzip -qo "$AUX/grids_germany_multi_annual_radiation_global_1991_2020.zip" -d "$X"

# Federal election 2025 by polling district (Bundeswahlleiterin)
get https://www.bundeswahlleiterin.de/dam/jcr/e79a7bd3-0607-4e87-9752-8e601e299e00/btw25_wbz.zip "$AUX/btw25_wbz.zip"
unzip -qo "$AUX/btw25_wbz.zip" -d "$X"

# Disposable income by district (VGR der Länder)
get https://www.statistikportal.de/sites/default/files/2026-11/vgrdl_r2b3_bs2025.xlsx "$AUX/vgrdl_r2b3.xlsx"

# Socioeconomic deprivation index (RKI GISD)
get https://raw.githubusercontent.com/robert-koch-institut/German_Index_of_Socioeconomic_Deprivation_GISD/main/GISD_Release_aktuell/00_GISD_Bund.xlsx "$AUX/gisd_bund.xlsx"

# Registered cars by district, 1 Jan 2026 (KBA FZ1)
get "https://www.kba.de/SharedDocs/Downloads/DE/Statistik/Fahrzeuge/FZ1/fz1_2026.xlsx?__blob=publicationFile" "$AUX/fz1_2026.xlsx"

# EEG payments 2025 per plant (transmission system operators via netztransparenz.de): master data (s_*) and payments (b_*)
EEG="$RAW/eeg"; mkdir -p "$EEG"
NT=https://www.netztransparenz.de/cdn/files
get "$NT/22b1ed13-39ab-43c0-29ca-08defc51206b/50hertz%20transmission%20gmbh%20eeg-zahlungen%20anlagenstammdaten%202025.zip" "$EEG/s_50hz.zip"
get "$NT/61f62098-ff56-4ce7-29fe-08defc51206b/amprion%20gmbh%20eeg-zahlungen%20anlagenstammdaten%202025.zip" "$EEG/s_amp.zip"
get "$NT/5356665b-8b4e-4181-29cc-08defc51206b/tennet%20tso%20gmbh%20eeg-zahlungen%20stammdaten%202025.zip" "$EEG/s_ten.zip"
get "$NT/96fbf4b0-1763-4a48-29cd-08defc51206b/transnetbw%20gmbh%20eeg-zahlungen%20anlagenstammdaten%202025.zip" "$EEG/s_tbw.zip"
get "$NT/0687a707-cf7c-45c1-29cf-08defc51206b/50hertz%20transmission%20gmbh%20eeg-zahlungen%20bewegungsdaten%202025.zip" "$EEG/b_50hz.zip"
get "$NT/56b98c32-4c16-44ed-29d0-08defc51206b/amprion%20gmbh%20eeg-zahlungen%20bewegungsdaten%202025.zip" "$EEG/b_amp.zip"
get "$NT/ff4ee575-7857-431e-f919-08def218fc48/tennet%20tso%20gmbh%20eeg-zahlungen%20bewegungsdaten%202025.zip" "$EEG/b_ten.zip"
get "$NT/a43d4021-c55e-420b-29d2-08defc51206b/transnetbw%20gmbh%20eeg-zahlungen%20bewegungsdaten%202025.zip" "$EEG/b_tbw.zip"

echo "done: $(du -sh "$RAW" | cut -f1) in $RAW"
