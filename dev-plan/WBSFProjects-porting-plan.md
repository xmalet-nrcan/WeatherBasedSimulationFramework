# Plan de portage — `WeatherBasedSimulationFramework` → `WBSFProjects` (Linux)

> Date : 2026-11-30
> Source : `xmalet-nrcan/WeatherBasedSimulationFramework` (branche `master`, dernier commit amont `9ae6225` du 2026-10-16)
> Cible : `xmalet-nrcan/WBSFProjects` (branche `main`, dernier commit `e22abed` du 2026-06-29)
> Portée : répertoires principaux `wbs`, `wbsTools`, `wbsModels` ; répertoires secondaires `bin`, `external`
> Outil de mesure : `dev-plan/scripts/compare_trees.py` (permet de régénérer les chiffres de ce document)

---

<a id="glossaire"></a>

## Glossaire des acronymes

Les acronymes sont en anglais, comme dans le code. « sect. » renvoie à une section de ce document.

| Acronyme | Signification |
|---|---|
| API | *Application Programming Interface* : interface de programmation (ex. `BioSIM_API`) |
| CI | *Continuous Integration* : intégration continue (GitHub Actions) |
| CLI | *Command-Line Interface* : outil en ligne de commande |
| DLL / `.so` | Bibliothèque partagée Windows (*Dynamic-Link Library*) / Linux (*Shared Object*) |
| GUI | *Graphical User Interface* : interface graphique (en français : IHM) |
| LFS | *Large File Storage* : extension Git pour les gros fichiers |
| LOC | *Lines Of Code* : lignes de code (`.h` + `.cpp`) |
| LTS | *Long-Term Support* : version d'Ubuntu maintenue à long terme |
| MFC | *Microsoft Foundation Classes* : bibliothèque de GUI Windows, non portable |
| MSVC | *Microsoft Visual C++* : compilateur de Visual Studio |
| PCH | *Precompiled Header* : en-tête précompilé |
| PR | *Pull Request* |
| OGR | Partie vectorielle de GDAL (shapefiles, DBF, etc.) |
| tzdb | Base des fuseaux horaires (*time zone database*), utilisée par `std::chrono` en C++20 |
| MB / KB | Mégaoctet / kilooctet |

---

<a id="objectif"></a>

## Objectif principal : un code qui s'exécute sous Linux

> **Le but du portage est que le code de `WBSFProjects` compile, s'exécute et donne des résultats corrects sous Linux.**
> Compiler sous Linux ne suffit pas : chaque bibliothèque, modèle et outil porté doit être **exécuté et testé sous Linux**.
> Windows reste supporté (preset `vs2022`), mais comme plateforme secondaire : une pièce qui ne fonctionne que sous Windows n'est pas considérée comme portée.

Exigences qui en découlent, applicables à tout le plan :

| Exigence | Ce que cela implique concrètement |
|---|---|
| **Linux d'abord** | Le développement et la validation se font sous Linux (Ubuntu LTS, GCC et Clang). Les presets `linux-debug` et `linux-release` sont les références |
| **Exécution réelle, pas seulement compilation** | Les tests `ctest` (`WBSFTest`, `BioSIM_APITest`) tournent sous Linux en CI. Chaque modèle porté est chargé comme `.so` et exécuté sur des données de test |
| **Aucune API Windows** | Pas de MFC, Win32, COM, registre, `.rc`, `TCHAR`/`_T()`, `CString`. Code standard C++20, Boost, GDAL. Un `#ifdef _WIN32` n'est admis que s'il fournit aussi le chemin Linux |
| **Système de fichiers Linux** | Chemins construits avec `std::filesystem` (pas de `\\` en dur), casse exacte pour les fichiers sources et les `#include`, noms sans espaces. Les fichiers de données d'un projet (bases météo, entrées…) sont cherchés **sans tenir compte de la casse** (voir [lot 4.1](#lot-4-1)) |
| **Pas de binaires Windows en dur** | Pas de `.exe` ni de `.dll` codés en dur. Bibliothèques des modèles en `.so`. Outils externes appelés par leur nom Linux ou remplacés par l'API équivalente (GDAL, libcurl) |
| **Résultats identiques** | Les sorties Linux sont comparées aux sorties de référence de la version Windows source, avec une tolérance numérique définie |
| **Installation Linux** | `cmake --install` produit sous Linux un paquet utilisable : `.so` des modèles, `.mdl`, données (`Layers`, `Palette`), `proj.db` |

Résidus Windows **déjà présents dans la cible**, à corriger pour que le code tourne réellement sous Linux ([tâche 1.4](#task-1-4)) :

| Fichier cible | Problème |
|---|---|
| `WBSF/src/ModelBased/Model.cpp` | `CModel::EXTENTION = ".dll"` et recherche de `".dll"` dans le nom de bibliothèque. Sous Linux, les modèles sont des `.so` (préfixe `lib` possible) |
| `WBSF/src/Basic/GeoBasic.cpp` | appel de `GDALBuildVRT.exe` → utiliser `GDALBuildVRT()` de l'API GDAL |
| `WBSF/src/Basic/CallcURL.cpp`, `WBSF/src/Basic/Location.cpp` | appel de `curl.exe` / `External\\curl.exe` → libcurl (vcpkg) ou `curl` système |
| `WBSF/src/**/*.cpp` | 18 chaînes littérales contenant des chemins avec `\\` |
| `WBSF/src/Basic/UtilStd.cpp` | `WinExecWait` (nom et options Windows : `bShow`, console) à revoir pour un usage Linux |
| `WBSF/src/WeatherBased/WeatherDatabase.cpp` | chargement de `External/azure_weather.dll` |
| tous les `CMakeLists.txt` | OpenMP n'est activé nulle part : les 31 `#pragma omp` (ex. `GDALDatasetEx.cpp`, `SfcGribsDatabase.cpp`) sont ignorés et le code tourne sur un seul cœur. Ajouter `find_package(OpenMP)` + `OpenMP::OpenMP_CXX` |

---

<a id="sect-0"></a>

## 0. Résumé

`WBSFProjects` est déjà un portage partiel et avancé : le **noyau de calcul** (bibliothèques `WBSFBasic`, `WBSFGeomatic`, `WBSFModelBased`, `WBSFWeatherBased`), **l'API `BioSIM_API`** et **la quasi-totalité des modèles** compilent sous Linux et Windows avec CMake + vcpkg, avec une CI (Windows 2022 + Ubuntu) et des tests de non-régression des modèles.

Le travail restant se répartit en quatre blocs :

1. **Resynchroniser** ce qui est déjà porté : la source a continué d'évoluer après l'import (29 commits sur `wbs`, 21 sur `wbsModels`, 22 sur `wbsTools` depuis le 2026-03-02). Ces changements doivent être reportés à la main, car le code cible a été reformaté et réécrit (pas de fusion Git possible).
2. **Compléter les modèles** : 4 modèles/variantes absents, 7 fichiers `.mdl` absents, 44 `.mdl` divergents.
3. **Porter le moteur de simulation non graphique** (`FileManager`, `Simulation`, et le reste de `Basic`/`Geomatic`/`ModelBase`) : +/-80 000 lignes absentes de la cible, dont une partie à remplacer plutôt qu'à porter.
4. **Laisser les GUI à part** (`wbs/src/UI`, éditeurs, `BioSIM`, `WeatherUpdater` GUI) : +/-71 000 lignes MFC. Dans `WBSFProjects`, la GUI est **secondaire** : elle reste pour l'instant dans le dépôt source (Windows) et pourra revenir plus tard comme module optionnel ([sect. 10, phase 6](#phase-6)).

Deux axes transverses s'ajoutent : **remplacer du code maison par des bibliothèques externes** maintenues ([sect. 7](#sect-7), +/-61 000 lignes copiées et jusqu'à +/-40 000 lignes maison en moins) et **conteneuriser** l'application ([sect. 8](#sect-8), image Docker Linux).

Dans les quatre blocs, le critère de réussite est le même : **le code s'exécute sous Linux** et donne les mêmes résultats que la version Windows source.

Un troisième axe transverse : **réduire le temps de build** ([sect. 9](#sect-9)), critiqué dès les premiers développements.

Recommandation : traiter les blocs 1 et 2 en priorité (la divergence augmente à chaque commit amont), puis le bloc 3 module par module. Le bloc 4 reste hors du portage.

---

<a id="sect-1"></a>

## 1. Correspondance des répertoires

| Source (`WeatherBasedSimulationFramework`) | Cible (`WBSFProjects`) | État |
|---|---|---|
| `wbs/src/Basic` | `WBSF/src/Basic` + `WBSF/src/WeatherBased` | Partiel : 123 / 172 fichiers portés |
| `wbs/src/Geomatic` | `WBSF/src/Geomatic` | Partiel : 19 / 64 fichiers portés |
| `wbs/src/ModelBase` | `WBSF/src/ModelBased` + `WBSF/src/WeatherBased` | Presque complet : 48 / 56 |
| `wbs/src/Simulation` | `WBSF/src/WeatherBased` (4 fichiers seulement) | Très partiel : 4 / 57 |
| `wbs/src/FileManager` | — | Absent : 0 / 30 |
| `wbs/src/RangerLib` | — | Absent : 0 / 35 |
| `wbs/src/UI` (MFC) | — | Absent : 0 / 243 |
| `wbs/test` (MS Unit Test) | `WBSF/test` (GoogleTest) | Réécrit |
| `wbsModels/*` | `WBSFModels/src/*` | Presque complet (voir [sect. 4](#sect-4)) |
| `wbsTools/BioSIM_API` | `WBSFTools/BioSIM_API` | Porté, divergé |
| `wbsTools/CompressWeatherDatabase` | `WBSFTools/CompressWeather` | Équivalent probable, à vérifier |
| — | `WBSFTools/WeatherGenerator`, `WBSFTools/ModelExecution` | Nouveaux outils CLI de la cible |
| `wbsTools/BioSIM_API_CLI`, `TestBioSIMAPI` | `WBSFTools/BioSIM_APITest` (GoogleTest) | Remplacé |
| autres `wbsTools/*` | — | Absents (voir [sect. 5](#sect-5)) |
| `bin/Releasex64/Models` | `WBSFInstall/Models` | Presque complet (voir [sect. 4.3](#sect-4-3)) |
| `bin/Releasex64/{Layers,Palette,zoneinfo}` | — | Absents (voir [sect. 6.1](#sect-6-1)) |
| `bin/Releasex64/bin` (DLL Windows) | vcpkg | Remplacé |
| `external/*` + `extLibs/ExternalCode/*.7z` | `vcpkg.json` + sources intégrées dans `WBSF/src/Basic` | Partiellement remplacé (voir [sect. 6.2](#sect-6-2)) |

---

<a id="sect-2"></a>

## 2. Architecture cible (référence à respecter)

| Élément | Source | Cible |
|---|---|---|
| Build | `.sln`/`.vcxproj` + CMake partiel (Windows, `/MP`, MFC) | CMake ≥ 3.25 seul, `CMakePresets.json` (`vs2022`, `linux-debug`, `linux-release`) |
| Standard | C++17 | C++20 |
| Dépendances | `.7z` à extraire dans `external/` (gdal, boost, dlib, lib64…) | `vcpkg.json` (boost-*, gdal, gtest, gsl) + overlay `libaec` |
| Bibliothèques | `Basic`, `Geomatic`, `ModelBase`, `FileManager`, `Simulation`, `RangerLib`, `wbsUI` | `WBSFBasic`, `WBSFGeomatic`, `WBSFModelBased`, `WBSFWeatherBased` (statiques) |
| Modèles | DLL, liées aux libs statiques | Bibliothèques partagées liées à `BioSIM_API` (partagée) pour éviter les doubles libérations de globales à la sortie (commit `7622575`) |
| Tests | MS Unit Test (`WBSF_UnitTest`) | GoogleTest : `WBSFTest` + `BioSIM_APITest` (71 tests de modèles, données dans `testData`) |
| CI | badge GitHub Actions (Windows) | `.github/workflows/cmake.yml` : matrice `windows-2022` / `ubuntu-latest`, build + `ctest` |
| Installation | `CopyInstall.bat` | règles `install()` dans `CMakeLists.txt` racine → `package/` |

Toute pièce portée doit entrer dans ce cadre : pas de `.vcxproj`, pas de MFC, dépendances via vcpkg, tests GoogleTest **exécutés sous Linux**.

**`WBSFProjects` est d'abord sans GUI** : bibliothèques, `BioSIM_API`, modèles et outils en ligne de commande. La GUI est secondaire. Elle reste à part pour l'instant (dépôt source, Windows). Si elle revient un jour dans `WBSFProjects`, ce sera comme module optionnel qui ne consomme que l'API publique (voir [phase 6](#phase-6)). Règle dès maintenant : **aucun code du noyau, des modèles ou des outils ne dépend d'une GUI**.

---

<a id="sect-3"></a>

## 3. `wbs` → `WBSF`

<a id="sect-3-1"></a>

### 3.1 Mesures fichier par fichier (`wbs/src` ↔ `WBSF/src`)

Appariement par nom de fichier (insensible à la casse). « Modifié » = contenu différent après normalisation des fins de ligne.

| Module source | Fichiers | Identiques | Modifiés | Absents de la cible | Lignes absentes |
|---|---:|---:|---:|---:|---:|
| `Basic` | 172 | 5 | 118 | 49 | 14 500 |
| `Geomatic` | 64 | 1 | 18 | 45 | 25 814 |
| `ModelBase` | 56 | 0 | 48 | 8 | 1 403 |
| `Simulation` | 57 | 0 | 4 | 53 | 34 217 |
| `FileManager` | 30 | 0 | 0 | 30 | 3 015 |
| `RangerLib` | 35 | 0 | 0 | 35 | 48 642 |
| `UI` (MFC) | 243 | 0 | 0 | 243 | 71 270 |
| racine (`wbs_version.h`, `WeatherBasedSimulation*.h`) | 3 | 0 | 0 | 3 | 1 506 |
| **Total** | **660** | **6** | **188** | **466** | **+/-200 000** |

Déplacements constatés vers `WBSF/src/WeatherBased` : 45 fichiers de `Basic` (bases météo, normales, degrés-jours, ETc, saison de croissance…), 4 de `ModelBase` (`MTClim43`, `SnowMelt`) et 4 de `Simulation` (`WeatherGenerator`, `WeatherGradient`).

Fichiers propres à la cible (128) : `muparser` (remplace `MTParser`), `pugixml` et `xml.hpp` (remplacent `XMLite`/`zenXml`), `nlohmann/json`, `tclap` (ligne de commande), `KMeanLocal` et `Newmat` (rapatriés de `external`), `mpfit`, `Sun`, `tortellini.hh`, `Geomatic/GDALDatasetEx` (remplace `GDALBasic`), `Geomatic/ShapeFile` (remplace `ShapeFileBase`), `Geomatic/LandTrendCore|Util`, `ModelBased/InitialPopulation`, `WBSFconfig.h`.

<a id="sect-3-2"></a>

### 3.2 Nature des transformations déjà appliquées dans la cible

Ces transformations servent de **recette** pour la suite du portage :

| Transformation | Exemple observé |
|---|---|
| Suppression de `stdafx.h`, `wtypes.h`, `crtdbg.h`, `windows.h` | `Basic/UtilStd.h` |
| `ASSERT`/`VERIFY`/`_ASSERTE` → `assert` | `Basic/UtilStd.h` |
| Constantes communes centralisées | `WBSFconfig.h` (`NOT_INIT`, `UNKNOWN_POS`, `strcasecmp` sous MSVC) |
| `WinExecWait`/`CreateProcess` → `boost::process` | `Basic/UtilStd.cpp` |
| `XMLite`/`zenXml` → `pugixml` | `Basic/xml.hpp` |
| `MTParser` → `muparser` (`MUPARSER_STATIC`) | `Basic/muparser` |
| `GDALBasic` → `GDALDatasetEx` | `Geomatic/GDALDatasetEx.*` |
| `CString`/`_T()` retirés du noyau | 0 fichier `CString` dans `WBSF/src` |
| Reformatage complet (accolades, indentation) | `ModelBased/EntryPoint.h` ; >50 % des lignes diffèrent sur 144 fichiers |
| Noms de fichiers sans espaces ni parenthèses | modèles et `.mdl` |
| Noms de classes de modèles uniques (collision de symboles sous Linux) | `CSnowMelt` → `CSnowMeltModel` (commit `39f160e`) |

Conséquence : **aucune fusion Git automatique n'est possible** entre les deux dépôts. Tout report de changement amont se fait par lecture du diff source et réapplication manuelle.

<a id="sect-3-3"></a>

### 3.3 Dérive amont depuis l'import

L'import des sous-modules dans `WBSFProjects` date du 2026-03-02 (commit `411f10a`). Le code de `WBSF` provient d'un instantané antérieur (sous-modules suivis depuis 2025-12-05). La liste ci-dessous est donc un **minimum** ; la date exacte du point de bifurcation reste à établir (étape 0.2).

Fichiers non-GUI de `wbs/src` modifiés en amont depuis le 2026-03-02 :

| Statut cible | Fichiers |
|---|---|
| Déjà portés → **report à faire** | `Basic/AdvancedNormalStation.*`, `Basic/CallcURL.*`, `Basic/ModelStat.*`, `Basic/SimulatedAnnealing.*`, `Basic/UtilMath.cpp`, `Basic/UtilStd.*`, `Basic/UtilTime.cpp`, `Basic/WeatherStation.*`, `Geomatic/LandsatDataset2.*`, `Geomatic/Projection.cpp`, `Geomatic/UtilGDAL.cpp`, `ModelBase/BioSIMModelBase.*`, `ModelBase/DevRateEquation.*`, `ModelBase/EquationTableLookup.*`, `ModelBase/IndividualBase.h`, `ModelBase/ModelDistribution.*`, `ModelBase/SurvivalEquation.*` |
| Pas encore portés → prendre la version amont au moment du portage | `Geomatic/GDALBasic.*`, `Simulation/ATM.*`, `Simulation/Dispersal.*`, `Simulation/InsectParameterization.*`, `Simulation/Mapping.cpp`, `Simulation/ModelParameterization.*`, `Simulation/MonthlyMeanGrid.*`, `Simulation/WGInputAnalysis.*` |

Changements fonctionnels notables à reporter : ordre aléatoire des paramètres et facteur de réduction dans le recuit simulé, suppression des `INF`/`NA` dans les équations de développement et les distributions, correction des codes d'erreur cURL, option `begin/middle/end` pour le remplissage des données manquantes, écart-type du vent des normales en log, correction de `WinExecWait`.

<a id="sect-3-4"></a>

### 3.4 Dépendances et pièges Linux identifiés dans le code restant

| Piège | Mesure | Traitement |
|---|---|---|
| Inclusions avec mauvaise casse (`basic/`, `geomatic/`, `Filemanager/`) | 88 fichiers non-GUI | Corriger au portage. Ajouter un job CI Linux qui échoue dès la première occurrence |
| Séparateurs `\` dans les `#include` | ex. `hxGrid/interface\IAgent.h` | Corriger |
| API Win32 dans le noyau | `WinExecWait` ×14, `Sleep` ×11, `MultiByteToWideChar`/`WideCharToMultiByte` ×16, `_splitpath` ×4, `GetTempPath` ×4, `CreateProcess` ×3 | `boost::process`, `std::this_thread::sleep_for`, `std::filesystem`, conversions UTF-8 |
| `hxGrid` (calcul distribué COM/Windows) | `Basic/hxGrid.h`, `Geomatic/Variogram.cpp`, `GridInterpolBase.cpp`, `UniversalKriging.cpp`, `ModelBase/BioSIMModelBase.cpp` | Supprimer. Remplacer par OpenMP (`Basic/OpenMP.h` existe) |
| `cctz` | `Simulation/ATM.cpp` | `std::chrono` C++20 (`tzdb`) ou port vcpkg `cctz` |
| `Eigen` | `Geomatic/tps.hpp` | Ajouter `eigen3` à `vcpkg.json` |
| `dlib` | `Geomatic/Variogram.cpp` (`dlib/svm.h`) | Ajouter `dlib` à `vcpkg.json`, ou réécrire la partie concernée |
| `MTParser` | 4 fichiers `Geomatic`, 2 `Simulation` | Passer à `muparser` (déjà dans la cible) |
| Encodage Latin‑1/CP1252 | visible jusque dans la cible (`R�mi`) | Conversion UTF-8 systématique des fichiers touchés |
| Collisions de symboles entre bibliothèques partagées | cas `CSnowMelt` | Noms de classes uniques ; étudier `-fvisibility=hidden` |

---

<a id="sect-4"></a>

## 4. `wbsModels` → `WBSFModels`

<a id="sect-4-1"></a>

### 4.1 Répertoires

- Source : 56 répertoires, dont 8 sans `CMakeLists.txt` (`CreateBioSIMDatabase`, `Entomophaga_maimaiga`, `IPSTypographus`, `IstochetaAldrichi`, `Laricobius spp`, `SPB Infestation Index`, `SpottedLanternfly`, `WaterBalance`). 99 bibliothèques CMake, 112 `.vcxproj`.
- Cible : 47 répertoires, tous sous CMake, 110 bibliothèques.

Réorganisations déjà faites dans la cible (à ne pas défaire) :

| Source | Cible |
|---|---|
| `AllenWave`, `BlueStain`, `ClimateMoistureIndex`, `Climdex`, `UnderbarkTemperature` | regroupés dans `src/Climatic` |
| `SpuceBudwormManitoba` (faute de frappe) | `src/SpruceBudworm` (cible `SpruceBudwormManitoba`) |
| `Climatic/LAI*` | `src/LeafAreaIndex` |
| `Biophysical site indices (Ecoloap)`, `Popillia Japonica`, `SPB Infestation Index` | noms sans espaces |
| `HemlockWoollyAdelgid` / `HWAPhenology` | `HemlockWoollyAdelgidColdTolerance` / `HemlockWoollyAdelgidPhenology` |
| `*-OBL-SBW` | `*_OBL_SBW` |

<a id="sect-4-2"></a>

### 4.2 Éléments absents de la cible

| Élément source | Taille | Origine | Action |
|---|---|---|---|
| `GypsyMothEggHatch/` | 7 fichiers, 1 300 LOC | ajouté en amont (2026-09) | Porter (nouvelle bibliothèque + `.mdl` + test) |
| `GypsyMoth/SaintAmantModel.*` | 2 fichiers | ajouté en amont (2026-09), modèle par défaut | Porter dans `GypsyMothLib` |
| `WesternSpruceBudworm/WSBDispersal.*` | 2 fichiers | ajouté en amont (2026-07) | Porter (dépend de `Simulation/Dispersal`, voir [sect. 3](#sect-3)) |
| `IstochetaAldrichi/` | 6 fichiers, 1 251 LOC | modifié en amont, sans CMake | Porter |
| `HemlockLooperRemi/` | 2 fichiers, 384 LOC | variante expérimentale | Décision : porter ou abandonner |
| `CreateBioSIMDatabase/` | 2 fichiers, 277 LOC | modèle utilitaire (`CreateNormalsDatabase.mdl`) | Porter si la création de normales via BioSIM est requise |
| `Climatic/ClimaticFromTPOnly.*` | 2 fichiers | ancien | Décision : porter ou abandonner |
| `Climatic/UnitTest` | MS Unit Test | — | Réécrire en GoogleTest dans `BioSIM_APITest` |

<a id="sect-4-3"></a>

### 4.3 Fichiers `.mdl` (`bin/Releasex64/Models` ↔ `WBSFInstall/Models`)

Les `.mdl` ont été renommés dans la cible (espaces supprimés). Après normalisation des noms :

| Statut | Nombre |
|---|---:|
| Identiques | 136 |
| Contenu divergent | 44 |
| Absents de la cible | 7 : `CreateNormalsDatabase`, `GypsyMothEggHatch`, `GypsyMothEggHatch(param)`, `IstochetaAldrichi`, `IstochetaAldrichi(param)`, `LaricobiusNigrinus_LarvalSampling`, `WesternSpruceBudwormDispersal` |
| Renommés (correspondance manuelle) | 3 : `Climate Mosture Index (Annual)` → `ClimateMoistureIndex(Annual)`, `HemlockWoollyAdelgid (Annual/Daily)` → `HWAColdTolerance(Annual/Daily)` |

Les 44 divergences mêlent changements de nom de DLL (`<EXE>`) voulus par la cible et changements de paramètres amont (Laricobius, Leucotaraxis, Gypsy Moth, Western Spruce Budworm…). Il faut les trier une par une.

<a id="sect-4-4"></a>

### 4.4 Dérive amont des modèles depuis le 2026-03-02

Fichiers `.cpp/.h` modifiés par modèle : `GypsyMoth` 9, `WesternSpruceBudworm` 8, `SpruceBudworm` 8, `GypsyMothEggHatch` 7, `LeucotaraxisPiniperda` 6, `LeucotaraxisArgenticollis` 6, `LaricobiusOsakensis` 6, `LaricobiusNigrinus` 6, `IstochetaAldrichi` 6, `CreateBioSIMDatabase` 6, `AprocerosLeucopoda` 6, `Popillia Japonica` 4, `MPB` 4, `HemlockLooper` 4, `WhitemarkedTussockMoth` 3, `Tranosema` 3, `ObliqueBandedLeafroller` 3, `MeteorusTrachynotus` 3, `ForestTentCaterpillar` 3, `ActiaInterrupta` 3, `Climatic` 2. Plus 14 `.mdl` modifiés.

---

<a id="sect-5"></a>

## 5. `wbsTools` → `WBSFTools`

| Outil source | Lignes | Technologie | État cible | Décision proposée |
|---|---:|---|---|---|
| `BioSIM_API` | 1 626 | DLL C++ | Porté, divergé (925 lignes de diff dans `.cpp`, 224 dans `.h`) | Reporter les changements amont |
| `CompressWeatherDatabase` | 376 | console | `CompressWeather` | Vérifier l'équivalence fonctionnelle |
| `xls2csv` | 248 | console | absent | Porter (dépend de `libxls` → vcpkg) ou remplacer par un script |
| `ZeligWeather` | 510 | DLL | absent | Porter si un consommateur existe |
| `Azure_Weather` | 202 | DLL | absent | Vérifier l'usage. Sinon abandonner |
| `WeatherUpdater` (+ `Tasks`) | 88 344 | MFC + tâches | absent | **Module à part** `WBSFWeatherUpdater` (voir [sect. 5.1](#sect-5-1)) : bibliothèque de tâches sans MFC + CLI ; GUI hors portage |
| `BioSIM` | 5 450 | MFC (GUI) | absent | Hors portage. Le moteur passe par `Simulation` ([sect. 10, phase 4](#phase-4)) et une CLI |
| `BioSIM_API_CLI` | 2 238 | C++/CLI + C# | absent | Non portable (C++/CLI). Abandonner ou remplacer par une liaison Python/C |
| `TestBioSIMAPI` | 267 | C# | remplacé par `BioSIM_APITest` | Abandonner |
| `DailyEditor`, `HourlyEditor`, `NormalsEditor` | 18 148 | MFC | absent | Hors portage (GUI) |
| `MatchStations` | 13 305 | MFC | absent | Extraire la logique en CLI si besoin. GUI hors portage |
| `MiniTab2CSV`, `TDate` | 2 448 | MFC | absent | Réécrire en petites CLI si encore utilisés |

Dérive amont : 48 fichiers de `WeatherUpdater`, 3 de `BioSIM`, 1 de `MiniTab2CSV` modifiés depuis le 2026-03-02.

<a id="sect-5-1"></a>

### 5.1 `WeatherUpdater` : module à part

**Recommandation : oui, extraire `WeatherUpdater` en module à part, d'abord dans le dépôt `WBSFProjects` (répertoire de premier niveau `WBSFWeatherUpdater/`), et seulement plus tard, si le besoin se confirme, dans un dépôt Git séparé.**

#### Pourquoi un module à part

| Constat | Mesure |
|---|---|
| **Couplage à sens unique et déjà faible** | Rien dans les bibliothèques du noyau ne dépend des tâches. BioSIM n'appelle `WeatherUpdater` que comme **exécutable externe** (`Simulation/WeatherUpdater.cpp` lance `WeatherUpdater.exe "<projet>" -e -l "<log>"`). Le seul échange est un fichier projet XML et les bases météo produites |
| **Taille** | 88 344 lignes, dont 82 759 dans `Tasks` (211 fichiers) et seulement 5 585 pour la GUI MFC. C'est plus que tout `Simulation` |
| **Cycle de vie différent** | Composant le plus actif en amont (48 fichiers modifiés depuis mars 2026). Les sources de données (URL, formats, API REST) changent souvent, indépendamment des modèles |
| **Dépendances propres** | Réseau (HTTP, FTP), identifiants de services, GRIB, NetCDF (`netcdf-cxx`), décompression (`7za.exe` à remplacer). Le reste de WBSF n'en a pas besoin |
| **Exécution différente** | Tâche planifiée (mise à jour quotidienne/horaire des bases météo), alors que BioSIM/`BioSIM_API` répondent à des simulations. En conteneur : image et cadence distinctes, accès réseau et secrets seulement pour cette image |
| **Plan de refactoring dédié** | `dev-plan/WeatherUpdater-refactoring-plan.md` existe déjà |

#### Pourquoi pas un dépôt Git séparé tout de suite

- Les tâches incluent massivement le noyau : 295 inclusions de `Basic`, 83 de `Geomatic`. Ces bibliothèques bougent encore (phases [1](#phase-1) et [3](#phase-3)) : des changements croisés entre deux dépôts seraient coûteux.
- `WBSFProjects` n'exporte pas encore de paquet CMake (`find_package(WBSF)`) ni de port vcpkg : un dépôt séparé ne pourrait pas consommer proprement le noyau.
- Un seul dépôt garde une seule CI, une seule version de vcpkg et des PR atomiques.

**Conditions pour passer plus tard à un dépôt séparé** : API du noyau stabilisée, `WBSFProjects` installable comme paquet CMake versionné (cible `install(EXPORT …)` + `WBSFConfig.cmake`), besoin réel de publier `WeatherUpdater` à un rythme différent ou par une autre équipe.

#### Structure proposée

```
WBSFProjects/
├── WBSF/                    # noyau (inchangé)
├── WBSFModels/
├── WBSFTools/
└── WBSFWeatherUpdater/      # nouveau module
    ├── CMakeLists.txt       # option WBSF_BUILD_WEATHERUPDATER (ON par défaut)
    ├── src/
    │   ├── Core/            # CTaskBase, CTaskFactory, projet XML (sans MFC)
    │   ├── Network/         # téléchargement HTTP/FTP sur libcurl (remplace UtilWWW/WinINet)
    │   └── Tasks/           # tâches par famille (stations, GRIB, CMIP/GCM, outils)
    ├── app/                 # CLI WeatherUpdater (contrat compatible avec BioSIM)
    ├── test/                # GoogleTest + données de test (réponses HTTP enregistrées)
    └── docker/              # image dédiée (tâche planifiée)
```

Cibles CMake : `WBSFWeatherUpdaterCore` (bibliothèque), `WeatherUpdater` (CLI), `WBSFWeatherUpdaterTest`. Le module ne dépend que des bibliothèques publiques du noyau (`WBSFBasic`, `WBSFGeomatic`, `WBSFWeatherBased`), jamais de `UI`.

#### Frontières et contrats à figer

| Contrat | Règle |
|---|---|
| **Ligne de commande** | Garder `WeatherUpdater "<projet>" -e -l "<log>"` (contrat utilisé par `CWeatherUpdate::Execute`). `-Show` sans effet sous Linux |
| **Format du projet XML** | `<WeatherUpdater version="2">` et noms des tâches/paramètres inchangés (`CWeatherUpdate::GenerateWUProject` les écrit). Tests aller-retour |
| **Format des bases météo produites** | Défini et lu par `WBSFWeatherBased` (noyau), pas par le module. Le module écrit via ces classes |
| **Localisation de l'exécutable** | `Simulation/WeatherUpdater.cpp` trouve aujourd'hui l'exécutable via le registre Windows (`CRegistry::WEATHER_UPDATER`) → remplacer par un chemin configurable (argument ou `WBSF_WEATHERUPDATER`) |
| **Secrets** | Identifiants des services hors du XML : variables d'environnement ou secrets du conteneur |

#### Code à déplacer vers le noyau ou à remplacer avant l'extraction

| Utilisé par les tâches | Origine | Destination |
|---|---|---|
| `UI/Common/UtilWWW.h` (54 inclusions), `UtilWin.h` (10) | GUI MFC | Variantes curl → `WBSFWeatherUpdater/src/Network` sur libcurl ; utilitaires de fichiers → `Basic/UtilStd` |
| `UI/Common/SYShowMessage.h` (58 inclusions) | GUI MFC | `ERMsg` + `CCallback` + journal sur `std::format` ([sect. 7.2](#sect-7-2)) |
| `Basic/FileStamp`, `Basic/ExtractLocationInfo`, `Basic/decode_html_entities_utf8` | absents de la cible | Porter dans `WBSFBasic` ([phase 3](#phase-3)) |
| `Geomatic/TimeZones`, `ProjectionTransformation`, `ShapeFileBase`, `GDALBasic`, `GridInterpolBase`, `UniversalKriging`, `Variogram` | absents de la cible | Porter ou remplacer dans `WBSFGeomatic` ([phase 3](#phase-3) ; `TimeZones` → `std::chrono`, `GDALBasic` → `GDALDatasetEx`) |
| `Basic/Registry`, `Basic/Timer`, `Basic/units.hpp` | Windows / remplaçables | Configuration fichier/environnement, `std::chrono`, bibliothèque d'unités ([sect. 7.2](#sect-7-2)) |
| `Simulation/MonthlyMeanGrid`, `WeatherGeneration` (quelques tâches) | `Simulation` | Attendre la [phase 4](#phase-4), ou isoler ces tâches dans un lot tardif |
| `7za.exe`, `WinExecWait` | binaires Windows | `minizip-ng` pour les ZIP (`libarchive` seulement si des archives `.7z` doivent être lues), `boost::process` (déjà présent) |

Le détail du refactoring interne (déduplication des familles de tâches, découpage des gros fichiers, sécurité des identifiants) reste celui de `WeatherUpdater-refactoring-plan.md`. La seule différence : la cible n'est plus `wbsTools/WeatherUpdater` avec MFC, mais le module `WBSFWeatherUpdater` sans MFC sous Linux.

Nouveaux dans la cible, sans équivalent source direct : `WeatherGenerator` (CLI, `tclap` + JSON), `ModelExecution` (présent mais **non référencé** dans `WBSFTools/CMakeLists.txt`), `BioSIM_APITest`.

---

<a id="sect-6"></a>

## 6. Répertoires secondaires

<a id="sect-6-1"></a>

### 6.1 `bin`

| Élément | Taille | Action |
|---|---:|---|
| `Releasex64/Models` (184 `.mdl`, 2 `.csv`, 4 `.pdf`) | 3,6 MB | Synchroniser dans `WBSFInstall/Models` ([sect. 4.3](#sect-4-3)) |
| `Releasex64/Layers` (shapefiles Canada/USA, listes de stations) | 27 MB | Requis par `WeatherUpdater` et la cartographie. Ajouter à `WBSFInstall/Layers` (envisager Git LFS) + règle `install()` |
| `Releasex64/Palette` | 80 KB | Requis par `QGISPalette`/cartographie. Ajouter à `WBSFInstall` quand `Mapping` sera porté |
| `Releasex64/zoneinfo` | 4,1 MB | Données `cctz`. Inutile si passage à `std::chrono` (tzdata système sous Linux) |
| `Releasex64/bin` (`gdal19.dll`, `mfc140u.dll`, runtimes MSVC, `ShowMap.exe`) | 17 MB | Ne pas porter : fourni par vcpkg / système |
| `Debugx64`, `Tools`, `CreateLink.bat` | — | Ne pas porter |

<a id="sect-6-2"></a>

### 6.2 `external` et `extLibs`

| Élément | Usage | Statut cible | Action |
|---|---|---|---|
| `KMeanLocal` | k-moyennes | intégré dans `WBSF/src/Basic/KMeanLocal`, mais utilisé par aucun fichier de la cible | À supprimer (voir [sect. 7.2](#sect-7-2) et [lot 4.3](#lot-4-3)) |
| `Newmat` | algèbre linéaire | intégré dans `WBSF/src/Basic/Newmat` | Fait. À terme : remplacer par Eigen ou GSL |
| `MTParser` | parseur d'expressions (MFC) | remplacé par `muparser` | Migrer les 6 usages restants (`Geomatic`, `Simulation`) |
| `UltimateGrid` | grille MFC | GUI seulement | Ne pas porter |
| `hxGrid` | calcul distribué Windows | — | Ne pas porter (OpenMP) |
| `msvc/*.vcxproj` (`dlib`, `cctz`, `libxls`, `libisotree`, `zlib`, `JSON`, `ChartCtrl`…) | projets Windows | — | Remplacer par des ports vcpkg au besoin : `dlib`, `eigen3`, `libxls`, `zlib`/`minizip` (pour `Basic/ZIP`), `curl` (pour `CallcURL`) |
| `extLibs/ExternalCode/*.7z` (≈ 186 MB) | binaires/sources Windows | — | Ne pas porter. Inventaire du contenu à faire (non listé dans cette analyse) |

---

<a id="sect-7"></a>

## 7. Bibliothèques externes pour simplifier le code

Oui : une bonne partie du code maison ou copié dans le dépôt peut être remplacée par des bibliothèques maintenues, disponibles dans vcpkg et fonctionnant sous Linux. Gains attendus : moins de code à porter et à maintenir, corrections de sécurité et de bogues fournies par l'amont, moins de code spécifique à Windows.

<a id="regle-dependances"></a>

**Règle de choix des dépendances**, dans cet ordre :

1. **Bibliothèque standard C++ (`std::`) en premier** : `std::filesystem`, `std::chrono` (y compris les fuseaux horaires C++20), `std::format`, `std::thread`/`std::mutex`, `<random>`, `<algorithm>`… Aucune dépendance ajoutée.
2. **Bibliothèque spécialisée, si elle existe déjà et remplit le rôle nécessaire**, quand `std::` ne couvre pas le besoin (algèbre linéaire, SIG, réseau, compression, cryptographie…). En priorité une bibliothèque **déjà présente** dans le projet (Boost, GDAL/OGR, GSL), sinon une bibliothèque maintenue disponible dans vcpkg.
3. **Code maison** seulement si ni 1 ni 2 ne conviennent, ou si le code existant est propre au domaine et validé.

Principes complémentaires :

- **Ne pas porter puis remplacer** : quand un fichier absent de la cible a un équivalent (niveau 1 ou 2), on passe directement à cet équivalent.
- **Une dépendance par besoin** : deux bibliothèques JSON ou deux parseurs de ligne de commande, c'est une de trop. Pas de surcouche (*wrapper*) d'une bibliothèque déjà présente.
- **Toute dépendance passe par `vcpkg.json`** : plus de copie de sources tierces dans `WBSF/src/Basic`.
- **Pas de dépendance déclarée sans usage** : `boost-property-tree` et `boost-interprocess` sont dans `vcpkg.json` mais utilisés par aucun fichier → à retirer (gain de temps de build aussi).
- **Remplacement derrière une interface existante** quand le type est très utilisé, pour limiter la taille des PR.
- **Test de non-régression avant et après** chaque remplacement (mêmes sorties, à la tolérance près).

<a id="sect-7-1"></a>

### 7.1 Sources tierces copiées dans la cible → ports vcpkg (gain rapide, risque faible)

| Code copié dans `WBSF/src/Basic` | Lignes | Remplacement vcpkg | Remarque |
|---|---:|---|---|
| `nlohmann/` (3.12.0) | 27 775 | `nlohmann-json` | Même bibliothèque. Seuls les `#include` changent |
| `json/json11.*` | 1 347 | `nlohmann-json` | Doublon JSON (5 fichiers l'utilisent) → migrer vers nlohmann et supprimer |
| `pugixml/` (1.14) | 14 887 | `pugixml` | Même bibliothèque |
| `muparser/` (2.3.6 dev) | 11 623 | `muparser` | Même bibliothèque. Supprimer `MUPARSER_STATIC` si le port est lié dynamiquement |
| `tclap/` | 5 329 | `tclap` | Garder `tclap` (déjà utilisé par 13 fichiers) : pas de second parseur |
| `tortellini.hh` | 516 | garder tel quel | Un seul usage, en-tête unique. Pas de nouvelle dépendance |

Environ **61 000 lignes** sortent du dépôt sans changement fonctionnel.

<a id="sect-7-2"></a>

### 7.2 Code maison remplaçable par une bibliothèque (gain moyen à fort)

Niveau : **std** = bibliothèque standard ; **présente** = bibliothèque déjà dans le projet ; **nouvelle** = bibliothèque spécialisée à ajouter ; **maison** = code existant conservé.

| Code maison | LOC | Remplacement | Niveau | Gain | Risque |
|---|---:|---|---|---|---|
| `FileManager/*` (répertoires d'un projet BioSIM, absent) | 2 985 | `std::filesystem` + petit module réécrit (voir [lot 4.1](#lot-4-1)) | std | Plus de MFC, de `\\` en dur, de `__time64_t` ni de registre | Faible |
| `Timer.h` (minuteur Win32, absent) | 447 | `std::chrono` | std | Plus de Win32 | Nul |
| `TimeZones` + `cctz` + `bin/zoneinfo` | 384 + 4,1 MB | `std::chrono` C++20 (`tzdb`, GCC ≥ 14, MSVC 2019 16.10+) | std | Données tz du système, plus de `zoneinfo` livré | Faible. Repli `date` (H. Hinnant) seulement si un compilateur cible ne fournit pas `tzdb` |
| `units.hpp` (Calum Grant 2007, absent ; 3 inclusions, dans WeatherUpdater) | 1 170 | Constantes et fonctions `constexpr` de conversion | std | Supprime 1 170 lignes pour quelques conversions | Faible. Vérifier les conversions réellement utilisées |
| `hxGrid` (calcul distribué Windows) | — | OpenMP (option du compilateur, déjà utilisé par 31 `#pragma omp`, à activer : voir [« Objectif principal »](#objectif)) ou `std::thread` | std / compilateur | Parallélisme portable sans bibliothèque ajoutée | Faible |
| Messages `SYShowMessage`, `cout` dispersés (34 fichiers) | — | Petit journal interne (+/-50 LOC) sur `std::format` + `std::clog`, avec niveaux, branché sur `ERMsg`/`CCallback` | std | Sortie homogène sur `stderr` (utile en conteneur, [sect. 8](#sect-8)) | Faible. `spdlog` seulement si des besoins avancés apparaissent (fichiers tournants, asynchrone) |
| Boost remplaçable par `std::` | — | `boost/format` (3 fichiers) → `std::format` ; `boost/timer` (4) → `std::chrono` ; `boost/filesystem` (4) → `std::filesystem` ; `boost/thread` (1) → `std::thread` | std | Moins de composants Boost à compiler | Faible |
| `XMLite`, `zenXml`, `xml/zen*` (absents) | +/-6 800 | `pugixml` | présente | Ne pas porter | Nul |
| `mpfit/` (moindres carrés non linéaires) | 2 681 | GSL `gsl_multifit_nlinear` | présente | Supprime un code C ancien | Faible à moyen |
| `Geomatic/ShapeFile*` + `Basic/Dbf3` (lecture shapefile/DBF) | 3 727 + 1 306 | GDAL/OGR | présente | Supprime un format maison redondant | Moyen : vérifier les usages dans `Location`/stations |
| `GeoBasic.cpp` : `GDALBuildVRT.exe` | — | API GDAL `GDALBuildVRT()` | présente | Plus de processus externe | Faible |
| `gzip` | 89 | `boost-iostreams` | présente | Simplification | Faible |
| `Newmat/` (algèbre linéaire, 37 fichiers utilisateurs) | 17 211 | `eigen3` (déjà requis par `tps.hpp`) | nouvelle | Bibliothèque de référence, en-têtes seuls | Moyen : API différente, à faire derrière les appels existants |
| `ANN/` + `ApproximateNearestNeighbor` (plus proches voisins, 20 fichiers) | 5 593 | `nanoflann` | nouvelle | En-têtes seuls, kd-tree maintenu ; `ANN` est lui-même une ancienne bibliothèque copiée | Moyen : choix des stations par la génération météo. Tests de référence indispensables |
| `CallcURL` + appels `curl.exe` | 368 | libcurl (`curl`), sans surcouche | nouvelle (souvent déjà tirée par GDAL) | Plus de processus externe, erreurs réseau gérées | Faible |
| `ZIP` (absent de la cible) | 712 | `minizip-ng` | nouvelle | Ne pas porter le code maison (pas d'archive ZIP dans `std::` ni dans Boost) | Faible |
| `Rijndael` (AES maison, absent) | 1 577 | D'abord vérifier le besoin : si les identifiants sortent du XML (variables d'environnement, secrets du conteneur), aucun chiffrement n'est nécessaire. Sinon `openssl` | aucune / nouvelle | Pas de cryptographie maison | Faible. Ne jamais garder une crypto maison |
| `KMeanLocal/` (k-moyennes) | 5 110 | Tri des localisations selon une courbe de remplissage (Morton ou Hilbert) avec `std::sort` (+/-30–50 LOC), puis suppression de `KMeanLocal` (voir [lot 4.3](#lot-4-3)) | std | Supprime 5 110 LOC copiées. Seul usage réel : ordonner les localisations dans `WeatherGeneration` ; aucun usage dans la cible | Faible. Vérifier que les résultats ne dépendent pas de l'ordre de traitement |
| `CSV` maison | +/-240 | garder | maison | Fonctionne, petit | — |
| `RangerLib` (forêts aléatoires, absent) | 48 642 | `ranger` officiel en dépendance externe, ou ne pas porter | nouvelle / aucune | Évite 48 000 lignes copiées | À décider avec la télédétection ([sect. 10, phase 3](#phase-3)) |
| `See5*` (absent) | 5 640 | `C5.0` (GPL, vérifier la compatibilité de licence) en dépendance externe, ou ne pas porter | nouvelle / aucune | Idem | À décider |

Abandonnés par rapport à la première version de ce plan : `cpr` (surcouche de libcurl), `ceres` (GSL suffit), `tbb` (OpenMP ou `std::thread`), `inih` et `rapidcsv` (code existant suffisant), `spdlog` (journal sur `std::format`), `dlib` et `nanoflann` pour `KMeanLocal` (un simple tri `std::` suffit), `mp-units` (constantes `constexpr`).

<a id="sect-7-3"></a>

### 7.3 À garder (pas de remplacement recommandé maintenant)

| Code | Raison |
|---|---|
| `ERMsg` (358 fichiers), `CTRef` (233), `CStatistic` (161), `CRandomGenerator` (62) | Types au cœur de toute l'API et des modèles. Un remplacement (`std::expected`, `std::chrono`, `boost-accumulators`, `<random>`) toucherait des centaines de fichiers et le format des résultats. À envisager après la bascule, si besoin |
| `SimulatedAnnealing`, équations de développement, `MTClim43`, `ARModel` | Code scientifique propre au domaine, validé par les chercheurs |
| `Psychrometrics_SI` | Code scientifique autonome, facile à porter tel quel |
| Boost déjà utilisé sans équivalent `std::` en C++20 : `boost/math` (35 fichiers : lois statistiques, fonctions spéciales), `boost/serialization`/`archive`, `boost/dynamic_bitset`, `boost/bimap`, `boost/multi_array`, `boost/crc`, `boost/process`, `boost/dll`, `boost/iostreams`, `boost/locale` | Bibliothèque spécialisée déjà présente qui remplit le rôle (niveau 2). `boost/algorithm/string` (9 fichiers) peut migrer peu à peu vers `std::` (C++20 `starts_with`, `<ranges>`), sans urgence |

<a id="sect-7-4"></a>

### 7.4 Ajouts au `vcpkg.json`

| Action | Ports vcpkg |
|---|---|
| Remplacer des sources déjà copiées (aucune nouvelle bibliothèque) | `nlohmann-json`, `pugixml`, `muparser`, `tclap` |
| Ajouter (bibliothèque spécialisée, pas d'équivalent `std::`) | `eigen3`, `nanoflann`, `curl`, `minizip-ng` |
| Ajouter seulement si le besoin est confirmé | `openssl` (chiffrement), `dlib` (`Variogram`), `ranger`, `date` (repli `tzdb`) |
| Retirer | `boost-property-tree`, `boost-interprocess` (inutilisés) ; `boost-format`, `boost-timer` une fois migrés vers `std::` |

Le code retiré (+/-61 000 lignes copiées + jusqu’à +/-40 000 lignes maison remplacées ou non portées, hors `RangerLib` et `See5`) réduit d'autant le travail des phases [3](#phase-3) et [4](#phase-4).

---

<a id="sect-8"></a>

## 8. Conteneurisation

Objectif : livrer les outils et l'API de `WBSFProjects` sous forme d'**image Docker Linux**, utilisable en ligne de commande, en traitement par lots et derrière la WebAPI (le `README` de `WBSFProjects` indique que `BioSIM_API` est consommé par des processus gRPC C++).

La conteneurisation renforce l'objectif Linux : une image qui fonctionne prouve que le code tourne sous Linux sans dépendre de la machine du développeur.

<a id="sect-8-1"></a>

### 8.1 Exigences sur le code (à respecter dès maintenant)

| Exigence | Conséquence dans le code |
|---|---|
| **Aucune GUI, aucune interaction** | Tout passe par la ligne de commande, l'API ou des fichiers de configuration. Aucune boîte de dialogue, aucun `std::cin` bloquant |
| **Chemins configurables** | Répertoires des modèles, des données météo, des `Layers`, des sorties et des fichiers temporaires réglables par argument ou variable d'environnement (ex. `WBSF_MODELS_DIR`, `WBSF_DATA_DIR`, `WBSF_TMP_DIR`). `GetApplicationPath()` ne sert que de valeur par défaut |
| **Pas d'écriture dans le répertoire d'installation** | L'image est en lecture seule. Sorties et index (`.idx` des bases météo) vont dans un volume |
| **Journaux sur `stdout`/`stderr`** | Pas de fichier de log imposé. Niveau réglable (journal sur `std::format`, [sect. 7.2](#sect-7-2)) |
| **Codes de sortie fiables** | `0` = succès, autre valeur = erreur. Nécessaire pour l'orchestration (Kubernetes, files de traitement) |
| **Pas de processus externes cachés** | Plus de `curl.exe`, `GDALBuildVRT.exe` : API GDAL et libcurl ([sect. 7.2](#sect-7-2)) |
| **Données GDAL/PROJ trouvées sans réglage manuel** | `PROJ_DATA` et `GDAL_DATA` définis dans l'image. Aucun chemin `External\\projlib` |
| **Parallélisme maîtrisé** | Nombre de fils réglable (`OMP_NUM_THREADS`), respect des limites CPU du conteneur |
| **Exécution sans droits root** | Aucun besoin d'écrire hors des volumes |
| **Locale et fuseau neutres** | Fonctionne avec `LANG=C.UTF-8`. Séparateur décimal `.` forcé à la lecture/écriture des CSV |
| **Arrêt propre** | Gestion de `SIGTERM` pour les traitements longs (interrompre proprement, pas de fichier de sortie corrompu) |

<a id="sect-8-2"></a>

### 8.2 Image proposée

| Élément | Choix |
|---|---|
| Construction | `Dockerfile` **multi-étapes** à la racine de `WBSFProjects` |
| Étape `build` | Ubuntu LTS + GCC + CMake + vcpkg, `cmake --preset linux-release`, `ctest`, `cmake --install` |
| Étape `runtime` | Ubuntu LTS minimal (ou `debian:stable-slim`) avec seulement le paquet installé : outils CLI, `libBioSIM_API.so`, `.so` des modèles, `.mdl`, `Layers`, `Palette`, données PROJ/GDAL |
| Utilisateur | Non root (`USER wbsf`) |
| Volumes | `/data` (bases météo, entrées), `/output` (résultats) |
| Point d'entrée | Outils CLI (`WeatherGenerator`, `ModelExecution`, future CLI `BioSIM`) |
| Images | Deux images : `wbsf` (simulation : outils, `BioSIM_API`, modèles) et `wbsf-weatherupdater` (module [sect. 5.1](#sect-5-1) : mise à jour des bases météo, accès réseau et secrets, exécutée en tâche planifiée). Elles partagent l'étape `build` et le volume `/data` |
| Cache vcpkg | Cache binaire vcpkg (GitHub Actions ou registre) pour éviter de tout recompiler à chaque build |
| Conteneur de développement | `.devcontainer/` basé sur l'étape `build`, utilisé comme environnement Linux de référence ([tâche 0.7](#task-0-7)) |
| Publication | Image versionnée et publiée par la CI dans un registre (ex. GitHub Container Registry) |
| Taille | Viser une image d'exécution sans compilateur ni sources. GDAL étant lourd, mesurer et suivre la taille |

<a id="sect-8-3"></a>

### 8.3 Validation

- La CI construit l'image à chaque PR et exécute `ctest` **dans** le conteneur.
- Un test de bout en bout lance l'image sur un jeu de données de test monté en volume et compare les sorties à la référence.
- Analyse de vulnérabilités de l'image (ex. Trivy) avant publication.

---

<a id="sect-9"></a>

## 9. Réduire le temps de build

Le temps de build a été critiqué dès les premiers développements. L'analyse de `WBSFProjects` montre plusieurs causes, dont certaines se corrigent en quelques heures.

<a id="sect-9-1"></a>

### 9.1 Causes identifiées

| Cause | Constat dans `WBSFProjects` | Impact estimé |
|---|---|---|
| **Build non parallèle par défaut** | Les presets Linux utilisent `Unix Makefiles` et les `buildPresets` n'ont pas de `jobs` : `cmake --build --preset linux-release` lance `make` **sur un seul cœur**. Côté Windows, plus de `/MP` (présent dans la source) ni de `/m` pour MSBuild | Très élevé : facteur 4–16 selon la machine |
| **Dépendances vcpkg compilées depuis les sources** | 21 dépendances, dont `gdal` avec toutes ses fonctionnalités par défaut (PROJ, GEOS, curl, SQLite, TIFF, PNG, JPEG…) et une vingtaine de bibliothèques Boost | Très élevé au premier build et en CI (souvent plus d'une heure) |
| **Debug + Release pour chaque dépendance** | Le triplet par défaut (`x64-linux`, `x64-windows`) compile chaque dépendance deux fois | Double le temps des dépendances |
| **Cache binaire vcpkg non configuré explicitement en CI** | `lukka/run-vcpkg@v11` sans `VCPKG_BINARY_SOURCES` : rien ne garantit la réutilisation des dépendances d'un run à l'autre | Élevé en CI |
| **En-têtes lourds inclus partout** | `ModelBased/BioSIMModelBase.h`, inclus par chaque modèle (189 fichiers `.cpp`), tire 32 en-têtes du projet (+/-14 600 lignes) et 12 en-têtes Boost lourds (`boost/thread.hpp`, `boost/archive/text_iarchive.hpp`, `boost/serialization/export.hpp`, `boost/bimap.hpp`, `boost/multi_array.hpp`…). `WeatherBased/WeatherStation.h` seul en tire 21 et 10 | Élevé : coût répété +/-190 fois |
| **Aucun en-tête précompilé ni build unitaire** | Pas de `target_precompile_headers` ni `CMAKE_UNITY_BUILD` | Élevé |
| **Beaucoup d'éditions de liens** | 102 bibliothèques partagées (une par modèle) liées avec l'éditeur de liens par défaut (GNU `ld`) | Moyen, élevé en Debug |
| **Code compilé inutilement** | `file(GLOB_RECURSE *.cpp)` dans `WBSF/src/Basic` compile aussi `muparser/muParserTest.cpp` (1 782 LOC) et `muParserDLL.cpp` (1 273 LOC), et +/-61 000 lignes de sources tierces copiées ([sect. 7.1](#sect-7-1)) | Moyen |
| **Tout est reconstruit** | Pas d'option pour ne construire que le noyau, ou quelques modèles, ou sans tests | Moyen (développement quotidien) |
| **Pas de cache de compilation** | Ni `ccache` ni `sccache` | Élevé pour les rebuilds et en CI |

Dans le dépôt source (`WeatherBasedSimulationFramework`), les causes sont similaires : 112 `.vcxproj` de modèles, `dlib` compilé par `ExternalProject_Add`, archives `.7z` à extraire. Le portage vers `WBSFProjects` est l'occasion de les régler une fois pour toutes.

<a id="sect-9-2"></a>

### 9.2 Mesures, par ordre de rentabilité

**Gains rapides (quelques heures chacun, [phase 0](#phase-0)) :**

| # | Mesure | Détail |
|---|---|---|
| <a id="build-b1"></a>B1 | **Build parallèle** | Générateur `Ninja` dans les presets Linux (parallèle par défaut) ; ou `"jobs"` dans les `buildPresets` / `CMAKE_BUILD_PARALLEL_LEVEL`. Windows : réactiver `/MP` et passer `/m` à MSBuild (`nativeToolOptions`), ou utiliser Ninja avec MSVC |
| <a id="build-b2"></a>B2 | **Triplets « release seulement »** | `x64-linux-release` / `x64-windows-release` (ou triplet maison avec `VCPKG_BUILD_TYPE release`) pour les presets Release et la CI : dépendances compilées une seule fois |
| <a id="build-b3"></a>B3 | **Cache binaire vcpkg** | En CI : `VCPKG_BINARY_SOURCES` vers le cache GitHub Actions ou un flux NuGet/registre de paquets. En local : cache par défaut de vcpkg, partageable sur un disque réseau. Les dépendances ne sont recompilées que si `vcpkg.json` ou la baseline changent |
| <a id="build-b4"></a>B4 | **Réduire les fonctionnalités de GDAL** | `"default-features": false` et liste explicite des fonctionnalités réellement utilisées (à établir : GeoTIFF, GRIB, PROJ, NetCDF pour WeatherUpdater, curl si besoin réseau) |
| <a id="build-b5"></a>B5 | **Cache de compilation** | `CMAKE_CXX_COMPILER_LAUNCHER=ccache` (Linux) ou `sccache` (Linux et Windows), avec cache persistant en CI |
| <a id="build-b6"></a>B6 | **Éditeur de liens rapide** | `mold` ou `lld` sous Linux (`CMAKE_LINKER_TYPE` avec CMake ≥ 3.29, ou `-fuse-ld=`). Gain important sur les 102 bibliothèques des modèles |
| <a id="build-b7"></a>B7 | **Image Docker de développement avec dépendances préinstallées** | L'étape `build` ([sect. 8.2](#sect-8-2)) met les dépendances vcpkg dans une couche séparée, invalidée seulement quand `vcpkg.json` change. Un développeur ou la CI part d'une image où tout est déjà compilé |

**Gains structurels (quelques jours, phases [1](#phase-1) à [3](#phase-3)) :**

| # | Mesure | Détail |
|---|---|---|
| <a id="build-b8"></a>B8 | **Mesurer avant d'optimiser** | `-ftime-trace` (Clang) + ClangBuildAnalyzer, ou `ninja -d stats` / `.ninja_log`, pour identifier les fichiers et en-têtes les plus coûteux |
| <a id="build-b9"></a>B9 | **En-têtes précompilés** | `target_precompile_headers` sur `WBSFBasic`, `WBSFModelBased`, `WBSFWeatherBased`, et un PCH commun aux modèles (`REUSE_FROM`) contenant `BioSIMModelBase.h`, les en-têtes standard et Boost les plus utilisés |
| <a id="build-b10"></a>B10 | **Hygiène des en-têtes** | Retirer `boost/thread.hpp` (→ `std::mutex`/`std::thread`), sortir `boost/archive/*` et `boost/serialization/export.hpp` des en-têtes publics (les garder dans les `.cpp`), déclarations anticipées, `include-what-you-use`. Objectif : que `BioSIMModelBase.h` n'impose plus la sérialisation Boost à chaque modèle |
| <a id="build-b11"></a>B11 | **Build unitaire (*unity build*)** | `CMAKE_UNITY_BUILD` sur les bibliothèques du noyau (145 fichiers `.cpp`), après correction des collisions de noms statiques/anonymes |
| <a id="build-b12"></a>B12 | **Options de build** | `WBSF_BUILD_MODELS`, `WBSF_MODELS` (liste de modèles à construire), `WBSF_BUILD_TESTS`, `WBSF_BUILD_TOOLS`, `WBSF_BUILD_WEATHERUPDATER`, `WBSF_BUILD_GUI` (désactivée). Presets de développement dédiés (ex. `linux-dev-core` : noyau + tests seulement) |
| <a id="build-b13"></a>B13 | **Moins de code à compiler** | Supprimer les sources tierces copiées ([sect. 7.1](#sect-7-1)) et ne plus compiler les fichiers de test/DLL de `muparser` ; remplacer `file(GLOB_RECURSE)` par des listes explicites |
| <a id="build-b14"></a>B14 | **Informations de débogage plus légères** | En Debug Linux : `-gsplit-dwarf` (et `-g1` pour les dépendances). Préférer `RelWithDebInfo` au quotidien |

**Organisation de la CI :**

| # | Mesure | Détail |
|---|---|---|
| <a id="build-b15"></a>B15 | Cache des dépendances et du compilateur | B3 + B5 obligatoires dans `.github/workflows/cmake.yml` |
| <a id="build-b16"></a>B16 | Linux en premier | Le job Linux (plateforme de référence) donne le verdict rapide. Le job Windows peut tourner en parallèle, sans bloquer le retour Linux |
| <a id="build-b17"></a>B17 | Tests par niveaux | Tests unitaires rapides à chaque PR ; tests de non-régression de tous les modèles et tests dans l'image Docker sur `main` ou chaque nuit, si leur durée devient gênante |

<a id="sect-9-3"></a>

### 9.3 Objectifs à mesurer

À la [tâche 0.10](#task-0-10), mesurer trois durées de référence, puis les suivre en CI :

| Durée | Description |
|---|---|
| Build à froid des dépendances | Machine propre, sans cache vcpkg |
| Build à froid du projet | Dépendances en cache, projet complet |
| Rebuild incrémental | Modification d'un seul fichier `.cpp` d'un modèle, puis d'un en-tête du noyau (`UtilStd.h`) |

Cibles indicatives après [B1–B7](#build-b1) : dépendances servies par le cache en CI (quelques minutes au lieu de dizaines), rebuild incrémental d'un modèle en quelques secondes.

---

<a id="sect-10"></a>

## 10. Plan de travail par phases

Règles communes à chaque phase :

- **Linux est la plateforme de référence** : une pièce est portée seulement quand elle compile **et s'exécute** sous Linux (voir [« Objectif principal »](#objectif)) ;
- une PR par module ou par lot cohérent, CI Linux verte (`linux-release` + `ctest`), CI Windows non cassée ;
- code porté conforme à [sect. 3.2](#sect-3-2) (pas de MFC, pas de Win32 direct, UTF-8, inclusions à la bonne casse) ;
- chaque fichier porté consigné dans un tableau de suivi (source, commit amont de référence, PR cible).

<a id="phase-0"></a>

### Phase 0 — Préparation *(prérequis)*

| # | Tâche | Livrable |
|---|---|---|
| <a id="task-0-1"></a>0.1 | Geler un **commit de référence amont** pour le portage et le noter dans le tableau de suivi | SHA de référence |
| <a id="task-0-2"></a>0.2 | Établir le point de bifurcation réel de `WBSF` (historique des anciens sous-modules `RNCan/WBSF`, `WBSFModels`, `WBSFTools`) | Liste complète des changements amont non reportés (complète [sect. 3.3](#sect-3-3)) |
| <a id="task-0-3"></a>0.3 | Installer le script de comparaison (`dev-plan/scripts/compare_trees.py`) et l'exécuter à chaque fin de phase | Rapport de couverture |
| <a id="task-0-4"></a>0.4 | Ajouter `.clang-format` (reproduisant le style de la cible) et `.editorconfig` (UTF-8, LF) dans `WBSFProjects` | Fichiers de configuration |
| <a id="task-0-5"></a>0.5 | Ajouter `ModelExecution` au CMake ou le supprimer | Arbre `WBSFTools` cohérent |
| <a id="task-0-6"></a>0.6 | Décider du gel des nouveaux développements dans la source, ou d'une règle « double commit » pendant la transition | Règle d'équipe écrite |
| <a id="task-0-7"></a>0.7 | Mettre en place l'environnement Linux de référence : premier `Dockerfile` (étape `build`, [sect. 8.2](#sect-8-2)) et `.devcontainer/` Ubuntu LTS avec GCC, Clang, vcpkg et les outils de build | Environnement reproductible, base de la future image |
| <a id="task-0-8"></a>0.8 | Renforcer la CI Linux : build GCC **et** Clang, `ctest` obligatoire, build Debug avec AddressSanitizer/UBSan, contrôle de la casse des `#include` | Workflow CI mis à jour |
| <a id="task-0-9"></a>0.9 | Produire les **sorties de référence** sous Windows avec la version source (projets et modèles de test), pour comparaison avec les sorties Linux | Jeu de données de référence |
| <a id="task-0-10"></a>0.10 | Mesurer les durées de build de référence ([sect. 9.3](#sect-9-3)) | Tableau des durées, suivi en CI |
| <a id="task-0-11"></a>0.11 | Appliquer les gains rapides de build [B1–B7](#build-b1) ([sect. 9.2](#sect-9-2)) : build parallèle/Ninja, triplets release, cache binaire vcpkg, fonctionnalités GDAL réduites, ccache/sccache, mold/lld | Presets et CI mis à jour, nouvelles durées mesurées |

<a id="phase-1"></a>

### Phase 1 — Resynchroniser le noyau déjà porté

| # | Tâche |
|---|---|
| <a id="task-1-1"></a>1.1 | Reporter dans `WBSF/src` les changements amont des fichiers listés en [sect. 3.3](#sect-3-3) (Basic, Geomatic, ModelBase), un lot par module |
| <a id="task-1-2"></a>1.2 | Reporter les changements amont de `wbsTools/BioSIM_API` dans `WBSFTools/BioSIM_API` |
| <a id="task-1-3"></a>1.3 | Ajouter un test GoogleTest par correction fonctionnelle reportée (recuit simulé, `INF`/`NA`, cURL, remplissage des manquants) |
| <a id="task-1-4"></a>1.4 | Corriger les résidus Windows de la cible listés dans [« Objectif principal »](#objectif) (`.dll`, `GDALBuildVRT.exe`, `curl.exe`, `azure_weather.dll`, chemins avec `\\`, `WinExecWait`) |
| <a id="task-1-5"></a>1.5 | Activer OpenMP dans CMake (`find_package(OpenMP)`) et vérifier les 31 `#pragma omp` sous Linux |
| <a id="task-1-6"></a>1.6 | Remplacer les sources tierces copiées par les ports vcpkg ([sect. 7.1](#sect-7-1) : `nlohmann-json`, `pugixml`, `muparser`, `tclap`) et migrer `json11` vers `nlohmann-json` |
| <a id="task-1-7"></a>1.7 | Remplacer `curl.exe` par libcurl et `GDALBuildVRT.exe` par l'API GDAL ([sect. 7.2](#sect-7-2)) |

Critère de fin : chaque fichier porté correspond au commit amont de référence, sauf différences de portage documentées, et tous les tests passent sous Linux.

<a id="phase-2"></a>

### Phase 2 — Compléter et resynchroniser les modèles

| # | Tâche |
|---|---|
| <a id="task-2-1"></a>2.1 | Reporter la dérive amont des 21 modèles listés en [sect. 4.4](#sect-4-4) |
| <a id="task-2-2"></a>2.2 | Porter `GypsyMothEggHatch`, `GypsyMoth/SaintAmantModel`, `IstochetaAldrichi` |
| <a id="task-2-3"></a>2.3 | Décider pour `HemlockLooperRemi`, `ClimaticFromTPOnly`, `CreateBioSIMDatabase` |
| <a id="task-2-4"></a>2.4 | Trier les 44 `.mdl` divergents et ajouter les 7 `.mdl` absents (noms sans espaces) |
| <a id="task-2-5"></a>2.5 | Ajouter les règles `install()` des nouvelles bibliothèques dans le `CMakeLists.txt` racine |
| <a id="task-2-6"></a>2.6 | Ajouter un test de non-régression par nouveau modèle dans `BioSIM_APITest` (sorties de référence produites par la version Windows source) |

`WSBDispersal` attend la [phase 4](#phase-4) (dépend de `Simulation/Dispersal`).

<a id="phase-3"></a>

### Phase 3 — Compléter `Basic`, `Geomatic`, `ModelBase`

Trier les fichiers absents (liste en [annexe A](#annexe-a)) en trois catégories :

| Catégorie | Fichiers | Action |
|---|---|---|
| **Remplacés** par la cible | `XMLite`, `zenXml`, `UtilZen`, `xml/zen*`, `GDALBasic`, `ShapeFileBase`, `hxGrid` | Ne pas porter. Migrer les appelants vers `pugixml`, `GDALDatasetEx`, `ShapeFile`, OpenMP |
| **Remplacés par `std::` ou une bibliothèque** ([sect. 7.2](#sect-7-2)) | `Timer` (→ `std::chrono`), `TimeZones` (→ `std::chrono` tzdb), `units.hpp` (→ constantes `constexpr`), `ZIP` (→ `minizip-ng`), `Rijndael` (→ aucun chiffrement si les secrets sortent du XML, sinon `openssl`) | Ne pas porter le code maison. Adapter les appelants |
| **Spécifiques Windows** | `Registry`, `DynamicRessource`, `GoogleDrive` (à vérifier), `CreateAnimation` (à vérifier) | Remplacer par un fichier de configuration (`tortellini`/JSON) ou abandonner |
| **À porter** | `Psychrometrics_SI`, `FileStamp`, `FrequencyTable`, `QGISPalette`, `decode_html_entities_utf8`, `ExtractLocationInfo` ; `Geomatic` : `GridInterpol*`, `IWD`, `UniversalKriging`, `Variogram`, `ThinPlateSpline`/`tps` (sur `eigen3`), `SpatialRegression`, `XValidation`, `PrePostTransfo`, `ProjectionTransformation`, `OGRBasic`, `srsinfo` ; `ModelBase` : `TempGenHelp`, `GridHelp`, `SpectrumGridHelp`, `ShapeFileHelp` | Porter selon [sect. 3.2](#sect-3-2) et [sect. 3.4](#sect-3-4) |
| **À décider** (télédétection, hors BioSIM) | `LandsatDataset1`, `LandsatCloudsCleaner`, `MODISDataset`, `See5*`, `RandomForest` + `RangerLib` (48 642 LOC) | Porter seulement si `GeomaticTools` doit suivre sous Linux |

Remplacements de code maison déjà porté ([sect. 7.2](#sect-7-2)), chacun dans sa PR avec test de non-régression avant/après :

| # | Tâche |
|---|---|
| <a id="task-3-1"></a>3.1 | `Newmat` → `eigen3` (derrière les appels existants) |
| <a id="task-3-2"></a>3.2 | `ANN` → `nanoflann` (vérifier que les stations choisies par la génération météo sont identiques) |
| <a id="task-3-3"></a>3.3 | `mpfit` → `gsl` (`gsl_multifit_nlinear`) |
| <a id="task-3-4"></a>3.4 | `ShapeFile*` + `Dbf3` → GDAL/OGR |
| <a id="task-3-5"></a>3.5 | Journalisation `SYShowMessage`/`cout` → petit journal sur `std::format` |
| <a id="task-3-6"></a>3.6 | Gains de build structurels [B8–B14](#build-b8) ([sect. 9.2](#sect-9-2)) : mesure, PCH, hygiène des en-têtes (`BioSIMModelBase.h`, `WeatherStation.h`), build unitaire, options de build. Peut commencer dès la [phase 1](#phase-1) |

Ajouts vcpkg attendus : voir [sect. 7.4](#sect-7-4).

<a id="phase-4"></a>

### Phase 4 — Moteur de simulation sans GUI (`FileManager` + `Simulation`)

Créer deux bibliothèques : `WBSFFileManager` (réécrit, voir [lot 4.1](#lot-4-1) ; source : 30 fichiers, 3 015 LOC) et `WBSFSimulation` (53 fichiers, 34 217 LOC), dans cet ordre :

| Lot | Contenu | Dépendances |
|---|---|---|
| <a id="task-4-1"></a>4.1 | `FileManager` **réécrit** sur `std::filesystem` (voir [lot 4.1](#lot-4-1)) | `Basic`, `WeatherBased`, `ModelBased` |
| <a id="task-4-2"></a>4.2 | Socle d'exécution : `Executable`, `ExecutableFactory`, `ExecutableGroup`, `DBBase`, `Result`, `SectionData`, `BioSIMProject`, `LoadStaticData` | 4.1 |
| <a id="task-4-3"></a>4.3 | Exécutions de base : `WeatherGeneration` (sans `KMeanLocal`, voir [lot 4.3](#lot-4-3)), `ModelExecution`, `Export`, `CopyExport`, `ImportData`, `MergeExecutable`, `Script` | 4.2, `WeatherBased` |
| <a id="task-4-4"></a>4.4 | Analyses : `Analysis`, `FunctionAnalysis`, `WGInputAnalysis`, `MonthlyMeanGrid`, `Graph` (partie données seulement) | 4.3 |
| <a id="task-4-5"></a>4.5 | Cartographie : `Mapping` | 4.3, `Geomatic` ([phase 3](#phase-3)) |
| <a id="task-4-6"></a>4.6 | Paramétrisation : `ModelParameterization`, `InsectParameterization` (7 756 LOC) | 4.3, `SimulatedAnnealing` |
| <a id="task-4-7"></a>4.7 | Dispersion : `Dispersal`, `ATM` (6 020 LOC, `cctz` → `std::chrono`) puis `WSBDispersal` ([phase 2](#phase-2)) | 4.3 |
| <a id="task-4-8"></a>4.8 | `Simulation/WeatherUpdater` (lance la CLI du module `WBSFWeatherUpdater`, chemin configurable au lieu du registre) | [sect. 5.1](#sect-5-1) |
| <a id="task-4-9"></a>4.9 | CLI `BioSIM` sans GUI : charger un projet BioSIM et l'exécuter | 4.2–4.7 |

<a id="lot-4-1"></a>

#### Lot 4.1 — Réécrire `FileManager` sur `std::filesystem`

`FileManager` n'est pas porté tel quel : il est réécrit en un petit module qui n'utilise que la bibliothèque standard (`std::filesystem`), **sans aucune dépendance ajoutée**.

Utilisateurs dans la source : `Simulation` (16 fichiers l'incluent, 36 utilisent `CFileManager`), les GUI MFC, et une inclusion morte dans `BioSIM_API`. Les bibliothèques de base et les modèles ne l'utilisent pas.

**Opérations sur les fichiers → `std::filesystem` :**

| Code actuel | Remplacement |
|---|---|
| `GetFilesList(ext)`, `UtilWin::GetFilesList` (MFC) | `std::filesystem::directory_iterator` + filtre d'extension |
| `DeleteFile`, `RenameFile`, `CopyFile`, `FileExists` | `std::filesystem::remove`, `rename`, `copy_file`, `exists` |
| `GetLastUpdate` / `GetFileStamp` (`__time64_t`) | `std::filesystem::last_write_time` (`file_time_type`) |
| Chaînes concaténées avec `"Weather\\"`, `IsPathEndOk`, `GetCleanPath` | `std::filesystem::path` et l'opérateur `/` |
| `VerifieOrCreateDir`, `CreateDefaultDirectories` | `std::filesystem::create_directories` |

**Logique BioSIM conservée, mais simplifiée :**

| Élément | Décision |
|---|---|
| 13 sous-classes (`CDailyDirectoryManager`, `CNormalsDirectoryManager`, …) qui ne fixent qu'un sous-répertoire et une extension | Une seule classe générique configurée par une table `{type, sous-répertoire, extensions, chemin local, chemins globaux}`. Cas particuliers (création/ouverture des bases météo, extension par modèle pour `ModelInput` et `PVD`) en petites fonctions |
| Ordre de recherche : projet, puis liste de répertoires globaux séparés par `\|` | Conservé. Liste stockée en `std::vector<std::filesystem::path>` |
| **Recherche de fichiers et d'extensions** | **Insensible à la casse** sur toutes les plateformes : `Daily.CSV`, `daily.csv` et `DAILY.csv` sont trouvés de la même façon. Comparaison par une fonction utilitaire unique (minuscules ASCII/UTF-8) sur le nom et l'extension lors du parcours `directory_iterator`. Si deux fichiers ne diffèrent que par la casse dans un même répertoire, retourner une erreur explicite plutôt qu'en choisir un au hasard |
| Singleton `GetFM()` / `CFileManager::GetInstance()` | Supprimé. Une instance est créée par projet et passée par référence (c'est déjà la signature des `Execute(...)` de `Simulation`) |
| Valeurs par défaut lues dans le registre Windows (`LoadDefaultFileManager`) | Fichier de configuration du projet + variables d'environnement (`WBSF_WEATHER_PATH`…), cohérent avec la [sect. 8.1](#sect-8-1) |
| `GetLastWeatherUpdate`, `GetLastModelUpdate` | Conservés, sur `last_write_time` |
| Chaînes de ressources (`WeatherBasedSimulationString.h`) | Constantes ou messages `ERMsg` |

Tests GoogleTest à écrire avec le module : recherche locale puis globale, recherche insensible à la casse (y compris le cas ambigu), extension par modèle, détection de mise à jour, création des répertoires par défaut dans un répertoire temporaire.

Résultat attendu : de +/-3 000 LOC à quelques centaines, aucune API Windows, aucune dépendance externe.

<a id="lot-4-3"></a>

#### Lot 4.3 — `WeatherGeneration` sans `KMeanLocal`

**Constat.** `KMeanLocal` (k-moyennes, 5 110 LOC copiées) n'a qu'un seul usage réel dans la source : `CWeatherGeneration::GetLocationIndexGrid()` (`Simulation/WeatherGeneration.cpp`). Cette fonction :
1. convertit les localisations en coordonnées 3D (x, y, z sur la sphère terrestre) ;
2. les regroupe en +/-√N groupes avec `KMlocalSwap` ;
3. renvoie les indices triés par groupe, pour que la boucle parallèle OpenMP (lignes 746–782) traite ensemble des localisations voisines.

Les autres références sont une inclusion morte (`Geomatic/ThinPlateSpline.cpp`) et du code commenté dans une GUI (`UI/LOCGeneratorDlg.cpp`). Dans `WBSFProjects`, aucun fichier n'utilise `KMeanLocal` : il est compilé pour rien.

**Décision : remplacer les k-moyennes par un tri selon une courbe de remplissage, en `std::` seulement.**

| Étape | Détail |
|---|---|
| 1 | Garder la conversion en coordonnées 3D existante |
| 2 | Quantifier x, y, z sur une grille entière (ex. 21 bits par axe) et calculer une clé de Morton (entrelacement des bits) ou de Hilbert (meilleure localité) |
| 3 | `std::sort` des indices selon la clé : des localisations proches dans l'espace se suivent dans la liste |
| 4 | Remplacer le corps de `GetLocationIndexGrid()` (même signature, même sortie `locPos`) |
| 5 | Supprimer `WBSF/src/Basic/KMeanLocal/` et l'inclusion morte de `ThinPlateSpline.cpp` |

Propriétés : +/-30–50 LOC, aucune dépendance, déterministe, O(N log N).

**Vérification obligatoire.** Seul l'ordre de traitement change. Avant de fusionner, un test de non-régression doit confirmer que les sorties de la génération météo sont identiques avec l'ancien et le nouvel ordre. Elles pourraient différer si, par exemple, les générateurs aléatoires étaient initialisés dans l'ordre de la boucle. Si c'est le cas, rendre l'initialisation indépendante de l'ordre (graine dérivée de l'identifiant de la localisation) avant de changer le tri.

Tests GoogleTest : la permutation renvoyée contient chaque indice une seule fois ; des points voisins obtiennent des positions proches ; résultat identique d'une exécution à l'autre.

Points d'attention : séparer la logique de `Graph`, `Mapping` et des exports des dépendances MFC ; supprimer les `#include` de ressources (`WeatherBasedSimulationString.h`, `.rc`) en remplaçant les chaînes de ressources par des constantes ou un catalogue de messages.

Critère de fin : un projet BioSIM de référence (génération météo + modèle + export) donne sous Linux les mêmes résultats que sous Windows, à une tolérance définie près.

<a id="phase-5"></a>

### Phase 5 — Outils en ligne de commande

| # | Tâche |
|---|---|
| <a id="task-5-1"></a>5.1 | Vérifier l'équivalence `CompressWeatherDatabase` ↔ `CompressWeather` |
| <a id="task-5-2"></a>5.2 | Porter `xls2csv`, `ZeligWeather` selon les besoins confirmés |
| <a id="task-5-3"></a>5.3 | `WeatherUpdater` : voir la [phase 5bis](#phase-5bis) (module à part) |
| <a id="task-5-4"></a>5.4 | Réécrire en CLI la logique utile de `MatchStations`, `MiniTab2CSV`, `TDate` |

<a id="phase-5bis"></a>

### [Phase 5bis](#phase-5bis) — Module `WBSFWeatherUpdater` ([sect. 5.1](#sect-5-1))

Peut démarrer dès que les dépendances de la [phase 3](#phase-3) utilisées par les tâches sont portées. Avance en parallèle de la [phase 4](#phase-4).

| # | Tâche |
|---|---|
| <a id="task-5b-1"></a>5b.1 | Créer `WBSFWeatherUpdater/` (CMake, option `WBSF_BUILD_WEATHERUPDATER`, CI Linux) avec `Core` (`CTaskBase`, `CTaskFactory`, lecture/écriture du projet XML) et tests aller-retour du format |
| <a id="task-5b-2"></a>5b.2 | Couche `Network` sur libcurl (HTTP, FTP, liste de fichiers, reprise) remplaçant WinINet/`UtilWWW` ; tests avec réponses enregistrées |
| <a id="task-5b-3"></a>5b.3 | CLI `WeatherUpdater` respectant le contrat `"<projet>" -e -l "<log>"` |
| <a id="task-5b-4"></a>5b.4 | Porter les tâches **par famille** (étape 6 du plan WeatherUpdater) : réseaux de stations (EnvCan, GHCN, NOAA, provinces), GRIB (HRDPS, HRRR…), CMIP/GCM, outils (`CreateDailyDB`, `MergeWeather`, `QualityControl`…) |
| <a id="task-5b-5"></a>5b.5 | Identifiants hors du XML (variables d'environnement, secrets du conteneur) |
| <a id="task-5b-6"></a>5b.6 | Image Docker dédiée ([sect. 8.2](#sect-8-2)) exécutable en tâche planifiée (cron, Kubernetes `CronJob`) |
| <a id="task-5b-7"></a>5b.7 | `Simulation/WeatherUpdater.cpp` ([phase 4.8](#task-4-8)) appelle la CLI du module |

Critère de fin : sous Linux, la CLI met à jour une base météo de test à partir de réponses enregistrées, et les tâches réelles prioritaires tournent dans l'image dédiée.

<a id="phase-6"></a>

### Phase 6 — GUI *(secondaire, reste à part pour l'instant)*

`wbs/src/UI` (243 fichiers, 71 270 LOC), `BioSIM`, `WeatherUpdater` (GUI), les éditeurs et `MatchStations` reposent sur MFC et `UltimateGrid`.

**Décision pour le portage : la GUI reste à part.**

- Les GUI MFC restent dans `WeatherBasedSimulationFramework`, telles quelles, pour les utilisateurs Windows. Aucun travail de portage n'est prévu sur elles.
- `WBSFProjects` ne contient aucune GUI. Le build, la CI, les tests et les images Docker n'en dépendent pas.
- Pour préparer un retour éventuel, le portage garde des frontières propres : toute la logique (projets BioSIM, exécution, exports, tâches WeatherUpdater) passe par les bibliothèques et `BioSIM_API`, jamais par du code de GUI.

**Plus tard (hors plan chiffré)**, si une GUI doit revenir dans `WBSFProjects` :

| Règle | Détail |
|---|---|
| Module optionnel | Répertoire `WBSFGui/`, option CMake `WBSF_BUILD_GUI` **désactivée par défaut** |
| Dépendances | Uniquement l'API publique (`BioSIM_API`, bibliothèques WBSF). Aucune logique métier dans la GUI |
| Technologie | À décider : Qt (application de bureau Windows/Linux) ou GUI web au-dessus d'un service (s'accorde avec la conteneurisation, [sect. 8](#sect-8)) |
| CI | Job séparé, qui ne bloque pas le build principal |

Option intermédiaire possible : faire consommer aux GUI MFC du dépôt source les bibliothèques de `WBSFProjects`. Coût non négligeable (types `CString`, ressources). À évaluer seulement si les deux bases de code doivent cohabiter longtemps.

<a id="phase-7"></a>

### Phase 7 — Données d'exécution et installation

| # | Tâche |
|---|---|
| <a id="task-7-1"></a>7.1 | Ajouter `Layers` et `Palette` à `WBSFInstall` (Git LFS conseillé pour 27 MB de shapefiles) avec règles `install()` |
| <a id="task-7-2"></a>7.2 | Retirer la dépendance à `zoneinfo` (tzdata système) |
| <a id="task-7-3"></a>7.3 | Documenter dans `README.md` les données requises à l'exécution (`PROJ_LIB`, `Layers`, `Models`) |

<a id="phase-8"></a>

### Phase 8 — Conteneurisation

Le squelette (étape `build`, devcontainer) existe dès la [tâche 0.7](#task-0-7). Les exigences de [sect. 8.1](#sect-8-1) s'appliquent à chaque PR dès la [phase 1](#phase-1). Cette phase finalise l'image d'exécution.

| # | Tâche |
|---|---|
| <a id="task-8-1"></a>8.1 | Rendre tous les chemins configurables par argument ou variable d'environnement (`WBSF_MODELS_DIR`, `WBSF_DATA_DIR`, `WBSF_TMP_DIR`…) |
| <a id="task-8-2"></a>8.2 | Écrire l'étape `runtime` du `Dockerfile` (utilisateur non root, volumes `/data` et `/output`, `PROJ_DATA`/`GDAL_DATA`) |
| <a id="task-8-3"></a>8.3 | Exécuter `ctest` et un test de bout en bout **dans** l'image en CI |
| <a id="task-8-4"></a>8.4 | Mettre en place le cache binaire vcpkg et la publication versionnée de l'image (ex. GitHub Container Registry) |
| <a id="task-8-5"></a>8.5 | Ajouter l'analyse de vulnérabilités de l'image et suivre sa taille |
| <a id="task-8-6"></a>8.6 | Documenter l'usage de l'image dans `README.md` (exemples `docker run` avec volumes) |

Critère de fin : `docker run` sur un jeu de données de test monté en volume produit les sorties de référence, sans droits root et sans écrire hors des volumes.

<a id="phase-9"></a>

### Phase 9 — Bascule

| # | Tâche |
|---|---|
| <a id="task-9-1"></a>9.1 | Relancer `compare_trees.py` : tout fichier source non-GUI est porté, remplacé ou abandonné avec justification |
| <a id="task-9-2"></a>9.2 | Déclarer `WBSFProjects` dépôt de référence, et l'image Docker livrable de référence. Rediriger les nouveaux développements |
| <a id="task-9-3"></a>9.3 | Archiver ou réduire le dépôt source aux GUI Windows |

---

<a id="sect-11"></a>

## 11. Séquencement et effort indicatif

Effort en jours-personne (*person-days*), pour un développeur qui connaît le code. Ce sont des ordres de grandeur à réviser après la [phase 0](#phase-0).

| Phase | Effort | Dépend de | Parallélisable |
|---|---:|---|---|
| 0 — Préparation (dont environnement, CI Linux et gains rapides de build) | 8–12 | — | — |
| 1 — Resynchronisation noyau + résidus Windows + ports vcpkg ([sect. 7.1](#sect-7-1)) | 12–17 | 0 | avec 2 |
| 2 — Modèles | 10–15 | 0, 1 (pour `ModelBase`) | avec 1 |
| 3 — Compléter Basic/Geomatic/ModelBase + remplacements [sect. 7.2](#sect-7-2) | 25–40 (+25–40 si télédétection et `RangerLib`) | 1 | partiellement avec 4.1–4.3 |
| 4 — FileManager + Simulation | 40–60 | 3 (pour 4.5 et 4.7) | lots 4.4, 4.6, 4.7 entre eux |
| 5 — Outils CLI (hors WeatherUpdater) | 10–15 | 3 | — |
| 5bis — Module `WBSFWeatherUpdater` | 40–60 (cohérent avec les étapes 0–9 du plan WeatherUpdater, 39–60 jours ; à réviser car ce plan ne visait pas Linux) | 3 (dépendances des tâches) | avec 4 |
| 3.6 — Temps de build ([B8–B14](#build-b8)) | 5–8 | 0.11 | avec 1, 2, 3 |
| 6 — GUI | hors plan : reste à part (dépôt source) | — | — |
| 7 — Données et installation | 3–5 | 2, 4.5 | — |
| 8 — Conteneurisation | 5–8 | 0.7, 4, 7 | squelette dès la [phase 0](#phase-0) |
| 9 — Bascule | 3–5 | toutes | — |
| **Total hors GUI et WeatherUpdater** | **≈ 120–185** | | |
| **Total avec le module `WBSFWeatherUpdater`** | **≈ 160–245** | | |

Ordre recommandé : **0 → (1 ∥ 2) → 3 → 4 → 5 → 7 → 8 → 9**, la [phase 6](#phase-6) (GUI) restant à part. Les remplacements par des bibliothèques externes ([sect. 7](#sect-7)) réduisent le volume à porter en phases [3](#phase-3) et [4](#phase-4) : ils sont comptés dans les estimations ci-dessus.

---

<a id="sect-12"></a>

## 12. Risques et mesures

| Risque | Mesure |
|---|---|
| La dérive amont continue pendant le portage | Commit de référence (0.1), règle de transition (0.6), report par lots fréquents |
| Pas d'ancêtre commun Git → reports manuels coûteux et sujets aux oublis | Tableau de suivi par fichier, rapport `compare_trees.py` à chaque phase |
| Écarts numériques Windows/Linux (bibliothèque mathématique, ordre des `std::map`/`unordered_map`, aléatoire) | Tests de référence avec tolérance ; graines aléatoires fixées ; comparaison sur projets réels |
| Symboles dupliqués entre bibliothèques partagées (crash à la sortie) | Lier les modèles à `BioSIM_API` partagé (déjà fait) ; noms de classes uniques ; visibilité des symboles |
| Casse des chemins et noms avec espaces | Job CI Linux ; normalisation des noms (déjà amorcée pour modèles et `.mdl`) |
| Dépendances lourdes (`dlib`, `RangerLib`, `See5`) peu utilisées | Les classer « à décider » et ne les porter que sur besoin confirmé |
| Divergence des `.mdl` (nom de DLL vs paramètres) | Tri manuel, test de chargement de chaque `.mdl` dans `BioSIM_APITest` |
| Gros volume de données dans le dépôt | Git LFS pour `Layers` et données de test |
| Un remplacement de bibliothèque ([sect. 7](#sect-7)) change les résultats (ex. `ANN` → `nanoflann` change l'ordre des voisins à égalité, `Newmat` → `eigen3` change l'arrondi) | Une PR par remplacement, test de non-régression avant/après, tolérance documentée |
| Version d'une dépendance vcpkg qui bouge et casse le build | `builtin-baseline` figée dans `vcpkg.json` (déjà en place), mises à jour volontaires uniquement |
| Licences des bibliothèques ajoutées (ex. `C5.0`/`See5` en GPL) incompatibles avec la licence MIT du projet | Vérifier la licence avant tout ajout ; préférer MIT/BSD/Apache |
| Image Docker trop lourde (GDAL, PROJ) ou build trop long | Image multi-étapes, cache binaire vcpkg, suivi de la taille en CI |
| Chemins ou écritures codés en dur qui cassent en conteneur (lecture seule, non root) | Exigences [sect. 8.1](#sect-8-1) vérifiées par le test de bout en bout dans l'image |
| Le temps de build redevient trop long à mesure que le code porté s'ajoute | Durées suivies en CI ([sect. 9.3](#sect-9-3)) ; toute PR qui les dégrade nettement est justifiée ou corrigée |
| Du code de GUI ou une dépendance à la GUI se glisse dans le noyau | Règle « aucune dépendance à une GUI » ([sect. 2](#sect-2)) vérifiée en revue ; `WBSF_BUILD_GUI` désactivée par défaut |

---

<a id="sect-13"></a>

## 13. Définition de « terminé » (par PR)

- **Le code porté s'exécute sous Linux** : build `linux-release` vert et `ctest` vert sous Linux (GCC et Clang). Pour un modèle, le `.so` est chargé et exécuté par `BioSIM_APITest`.
- Sorties Linux conformes aux sorties de référence Windows, à la tolérance définie près.
- Build `vs2022` non cassé.
- Aucune nouvelle inclusion MFC/Win32 hors bloc `#ifdef _WIN32` justifié.
- Aucune nouvelle source tierce copiée dans le dépôt : toute dépendance passe par `vcpkg.json`. Aucun code maison ajouté là où une bibliothèque de [sect. 7](#sect-7) convient.
- Pas de dégradation notable du temps de build ([sect. 9.3](#sect-9-3)). Pas de nouvel en-tête lourd (Boost, GDAL) dans un en-tête public sans justification.
- Aucune dépendance vers une GUI.
- Compatible conteneur ([sect. 8.1](#sect-8-1)) : chemins configurables, aucune écriture hors des répertoires de sortie, journaux sur `stdout`/`stderr`, code de sortie fiable.
- Fichiers touchés en UTF-8, formatés avec `.clang-format`, inclusions à la bonne casse.
- Commit amont de référence cité dans la description de PR pour chaque fichier porté ou resynchronisé.
- Test ajouté ou mis à jour pour toute logique portée ou corrigée.
- Tableau de suivi et rapport de couverture mis à jour.

---

<a id="annexe-a"></a>

## Annexe A — Fichiers source absents de la cible (hors `UI` et `RangerLib`)

Nombre de lignes (`.h` + `.cpp`) entre parenthèses.

**`wbs/src/Basic` — 49 fichiers (14 500 LOC)** : `CreateAnimation` (198), `DynamicRessource` (42), `ExtractLocationInfo` (49), `FileStamp` (143), `FrequencyTable` (166), `GoogleDrive` (306), `Psychrometrics_SI` (1 243), `QGISPalette` (620), `Registry` (522), `Rijndael` (1 577), `Timer` (447), `UtilZen` (196), `XMLite` (2 574), `ZIP` (712), `decode_html_entities_utf8` (429), `hxGrid` (37), `units.hpp` (1 170), `zenXml` (19), `xml/zen/*` (8 fichiers, 2 033), `xml/zenxml/*` (8 fichiers, 2 017).

**`wbs/src/Geomatic` — 45 fichiers (25 814 LOC)** : `GDALBasic` (3 983), `GridInterpol` (1 383), `GridInterpolBase` (1 321), `IWD` (267), `LandsatCloudsCleaner` (193), `LandsatDataset1` (1 567), `MODISDataset` (1 520), `OGRBasic` (501), `PrePostTransfo` (329), `ProjectionTransformation` (289), `RandomForest` (405), `See5defns` (462), `See5global` (293), `See5hooks` (4 885), `ShapeFileBase` (3 109), `SpatialRegression` (952), `TPSInterpolate.hpp` (157), `ThinPlateSpline` (374), `TimeZones` (384), `UniversalKriging` (814), `Variogram` (1 705), `XValidation` (159), `srsinfo` (466), `tps.hpp` (296).

**`wbs/src/ModelBase` — 8 fichiers (1 403 LOC)** : `GridHelp` (324), `ShapeFileHelp` (124), `SpectrumGridHelp` (375), `TempGenHelp` (580).

**`wbs/src/FileManager` — 30 fichiers (3 015 LOC)** : `BaseFile` (157), `DailyDirectoryManager` (121), `DirectoryManager` (928), `FileManager` (509), `GribDirectoryManager` (78), `HourlyDirectoryManager` (123), `InputDirectoryManager` (77), `LocationDirectoryManager` (219), `MapInputDirectoryManager` (89), `ModelDirectoryManager` (143), `ModelInputDirectoryManager` (105), `NormalDirectoryManager` (115), `ParametersVariationsDirectoryManager` (116), `ScriptDirectoryManager` (118), `WGInputDirectoryManager` (117).

**`wbs/src/Simulation` — 53 fichiers (34 217 LOC)** : `ATM` (6 020), `Analysis` (1 383), `BioSIMProject` (234), `CopyExport` (513), `DBBase` (1 381), `Dispersal` (1 053), `Executable` (1 519), `ExecutableFactory` (121), `ExecutableGroup` (154), `Export` (228), `ExportDefine.h` (72), `FunctionAnalysis` (815), `Graph` (805), `ImportData` (983), `InsectParameterization` (7 756), `LoadStaticData` (85), `Mapping` (737), `MergeExecutable` (634), `ModelExecution` (1 559), `ModelParameterization` (1 790), `MonthlyMeanGrid` (1 363), `Result` (696), `Script` (275), `SectionData` (689), `WGInputAnalysis` (1 954), `WeatherGeneration` (1 134), `WeatherUpdater` (264).

<a id="annexe-b"></a>

## Annexe B — Régénérer les mesures

```bash
python3 dev-plan/scripts/compare_trees.py ../WeatherBasedSimulationFramework/wbs/src ../WBSFProjects/WBSF/src
```

Le script apparie les fichiers par nom (insensible à la casse) et affiche, par module source, les fichiers identiques, modifiés et absents, puis les fichiers propres à la cible. Il s'applique aussi à `wbsModels` ↔ `WBSFModels/src`.
