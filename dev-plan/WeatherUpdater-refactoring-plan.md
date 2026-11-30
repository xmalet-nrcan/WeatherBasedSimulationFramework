# Plan de développement / refactoring / clean code — `wbsTools/WeatherUpdater`

> Date : 2026-11-27
> Portée : `wbsTools/WeatherUpdater` (application MFC) et `wbsTools/WeatherUpdater/Tasks` (bibliothèque de tâches)

> **Mise à jour 2026-11-30** : la cible du portage Linux est un **module à part** `WBSFWeatherUpdater` dans `WBSFProjects`, sans MFC (voir [`WBSFProjects-porting-plan.md`, sect. 5.1](WBSFProjects-porting-plan.md#sect-5-1) et [phase 5bis](WBSFProjects-porting-plan.md#phase-5bis)). Les étapes de ce plan restent valables pour le refactoring interne des tâches. L'étape 2 (CMake) vise ce module plutôt que `wbsTools/WeatherUpdater`.

---

<a id="sect-1"></a>

## 1. État des lieux

<a id="sect-1-1"></a>

### 1.1 Architecture actuelle

| Couche | Fichiers | Rôle |
|---|---|---|
| Application MFC (SDI) | `WeatherUpdater.cpp`, `MainFrm.*`, `WeatherUpdaterDoc.*`, `*View.*`, `*Wnd.*`, `TaskTreeCtrl.*` | GUI : arbre de tâches, grille de propriétés, sortie, export, liste de stations |
| Ligne de commande | `WeatherUpdaterCmdLine.*`, `WUCmdLineInfo.*` | Exécution non interactive d'un projet (`/EXECUTE`, `/SHOW`) |
| Noyau des tâches | `Tasks/TaskBase.*`, `Tasks/TaskFactory.*` | `CTaskBase` (attributs, paramètres, XML), `CTasksProject`, fabrique par nom de classe |
| Tâches « UI » (config) | `Tasks/UI*.cpp` | Déclaration des attributs + `Execute()` des sources (EnvCan, GHCN, NOAA, provinces…) |
| Tâches « moteur » | `Tasks/HRDPS.cpp`, `HRRR.cpp`, `ERA5.cpp`, `GCM_10km.cpp`, … | Téléchargement / conversion effective (GRIB, NetCDF, …) |
| Outils | `CreateDailyDB`, `MergeWeather`, `QualityControl`, `ZipUnzip`, … | Traitements sur les bases météo |

Projets de build : `WeatherUpdater.sln`, `WeatherUpdater.vcxproj`, `WeatherUpdaterFrc.vcxproj` (variante FR), `Tasks/Tasks.vcxproj`.
**Aucune intégration CMake** (seul `wbsTools/CMakeLists.txt` existe, avec `BioSim` commenté).

<a id="sect-1-2"></a>

### 1.2 Métriques (mesurées)

| Indicateur | Valeur |
|---|---|
| Lignes de code (`.cpp` + `.h`) | +/-69 000 |
| Fichiers de tâches | +/-118 `.cpp/.h` dans `Tasks/` |
| Fichiers `.cpp` présents mais **non compilés** dans `Tasks.vcxproj` | **26** (voir [sect. 3, étape 1](#etape-1)) |
| Lignes de code commenté (approx.) | +/-5 300 |
| `virtual` dans les en-têtes / `override` utilisés | 1 161 / 42 |
| Tâches enregistrées (`RegisterTask`) | 69 |
| URL codées en dur (http/https/ftp) | +/-325 |
| Inclusions de `UI/Common/*` (lib MFC `wbsUI`) depuis `Tasks/` | 122 (`SYShowMessage.h` ×58, `UtilWWW.h` ×54, `UtilWin.h` ×10) — aucun appel `AfxMessageBox`/`CWnd`/`AfxGetApp` |
| Usages de types MFC (`CString`, `CInternetSession`, `CFtpFileFind`…) dans `Tasks/` | +/-537 |
| Boucles de *retry* écrites à la main (`nbRun`, `nbTry`, `while (!msg …)`) | +/-208 |
| Appels de processus externes (`WinExecWait`, `CreateProcess`, …) | +/-71 |
| `catch (...)` silencieux | 8 |
| Plus gros fichiers | `UIManitoba.cpp` (1 740 LOC), `UIEnvCanHourly.cpp` (2 314 LOC), `QualityControl.cpp` (1 741 LOC), `UIMesoWest.cpp` (1 728 LOC), `UICMIP6.cpp` (1 592 LOC), `HRDPS.cpp` (1 575 LOC) |

<a id="sect-1-3"></a>

### 1.3 Duplication observée

| Groupe | Constat |
|---|---|
| `GCM_10km` / `HadGEM2_10km` / `MIROC_10km` / `CESM1_10km` | +/-400 lignes chacun, **70–80 lignes de différence** seulement → quasi copier-coller |
| `CompareWeather` / `CompareWeather2` | +/-190 lignes de différence sur +/-200 |
| `UIGribCurrent` / `UIGribForecast` / `UIGribHistorical` | +/-800 lignes chacun, structure similaire |
| `stdafx.h` racine / `Tasks/stdafx.h` | fichiers **strictement identiques** |
| Tâches « réseau de stations » provinciales (`UIManitoba`, `UINewBrunswick`, `UIOntario`, `UIQuebec`, `UINovaScotia`, `UISaskatchewan`, …) | même squelette : liste de stations → téléchargement → parsing CSV → `CWeatherStation` |

<a id="sect-1-4"></a>

### 1.4 Principales odeurs de code

1. **Déclaration des attributs par tableaux parallèles** (`ATTRIBUTE_NAME[]`, `ATTRIBUTE_TYPE[]`, `enum TAttributes`, `switch` dans `Option()`/`Default()`) : fragile, l'ordre doit concorder manuellement.
2. **Valeurs par défaut dupliquées** (ex. `UIHRDPS.cpp` : niveaux ISBL écrits deux fois dans `Option()` et `Execute()`).
3. **Fabrique** : code mort (`int i = 0; i = 5;` dans `CTaskFactory::CreateObject`), cast C `(createF)` à l'enregistrement.
4. **Couplage noyau ↔ MFC** : `CTaskBase` utilise `UINT` d'IDs de ressources, `ASSERT`, presse-papier Windows ; les tâches affichent des boîtes de dialogue.
5. **Mots de passe stockés en clair** dans le XML du projet (`Encrypt` commenté dans `TaskBase.cpp` lignes 199/228).
6. **Fautes / incohérences de nommage** : `GetFilePaht()`, `m_filePaht`, `CreateFromClipbord`, `m_createHistiricalGeotiff`.
7. **Encodage** : fichiers en Latin‑1/CP1252 (`R�mi` affiché), commentaires FR/EN mélangés.
8. **C++ ancien** : constructeurs/opérateurs de copie manuels, `new` bruts, `typedef`, `NULL`, absence d'`override`/`final`.
9. **Méthodes vides** retournant `ERMsg()` (ex. `CUIHRDPS::GetStationList`) au lieu d'une capacité explicite.
10. **Classe de ligne de commande** avec +/-80 lignes commentées héritées d'un autre projet (`KNNMapping`).
11. **Réimplémentations de ce qui existe déjà dans `wbs/src`** : `Tasks/consolePipe.h` (675 LOC, inclus nulle part) vs `CCallcURL::CallApp`, parsing manuel `std::getline`/`Tokenize` (21 fichiers) vs `CSVIterator`, fonctions `UtilWin::` (MFC) ayant un équivalent `std::string` dans `Basic/UtilStd.h` (voir [sect. 1.5](#sect-1-5)).

<a id="sect-1-5"></a>

### 1.5 Ressources réutilisables de `wbs/src`

Les bibliothèques `wbs/src` sont déjà en CMake : `Basic`, `FileManager`, `Geomatic`, `ModelBase`, `Simulation`, `RangerLib` (**sans MFC**) et `wbsUI` (**MFC**, `UI/`). Objectif : que `Tasks` ne dépende plus que des bibliothèques sans MFC.

#### a) Déjà disponible et sous-utilisé → à généraliser

| Besoin dans WeatherUpdater | Composant `wbs/src` | Usage actuel dans WU | Réutilisation proposée | Étape |
|---|---|---|---|---|
| Téléchargement HTTP(S) sans MFC | `Basic/CallcURL.h` — `CCallcURL::get_URL_text`, `copy_file`, `copy_files` (parallèle), `URL_exists` | 27 occ. / 11 fichiers | Base de l'interface `IDownloader` (remplace WinINet `CHttpConnection`) | 5 |
| Variantes curl de `UtilWWW` | `UI/Common/UtilWWW.h` — `GetPageTextCurl`, `CopyFileCurl`, `FindFilesCurl`, `FindDirectoriesCurl` | 24 occ. / 7 fichiers | Migrer les 300+ appels WinINet (`GetHttpConnection` ×72, `GetPageText` ×58, `CopyFile` ×57, `FindFiles` ×48…) vers ces variantes, puis les **déplacer dans `Basic`** (elles ne dépendent pas de MFC) | 5 |
| Lancement de processus + capture de sortie | `CCallcURL::CallApp` / `CreateChildProcess` (Basic) ; `WBSF::WinExecWait` (`Basic/UtilStd.h` ligne 1072) | `UtilWin::WinExecWait` ×2, `consolePipe.h` mort | Supprimer `consolePipe.h` ; utiliser la version `Basic` uniquement ; y ajouter une fonction de *quoting* des arguments | 1, 3 |
| Parsing CSV | `Basic/CSV.h` — `CSVIterator`, `CSVRow` (délimiteur, guillemets, en-tête) | 59 occ. / 28 fichiers | Remplacer le parsing manuel `getline` + `Tokenize` (63 occ. / 21 fichiers) | 6, 7 |
| Tokenisation / chaînes | `Basic/UtilStd.h` — `Tokenize`, `TokenizeQuoted`, `TokenizeWithQuote`, `TrimConst`, `ReplaceString`, `PurgeFileName`, `UTF8_ANSI`/`ANSI_UTF8` | largement | Remplacer `UtilWin::StringTokenizerReal`, `UtilWin::ToUTF8` | 1 |
| Utilitaires de fichiers | `Basic/UtilStd.h` — `GetPath`, `GetFileTitle`, `SetFileTitle`, `SetFileExtension`, `GetFileExtension`, `GetFilesList`, `GetDirectoriesList`, `FileExists`, `CreateMultipleDir`, `RenameFile` | partiel | Remplacer les +/-60 appels `UtilWin::` équivalents (version `CString`, MFC) | 1 |
| JSON (API REST) | `Basic/json/json11.hpp` | 121 occ. / 9 fichiers | Standard unique pour les nouvelles sources REST (MesoWest, NEWA, Wunderground…) | 6 |
| Compression | `Basic/ZIP.h`, `Basic/gzip.h` (`gzip::compress/decompress`) | 43 occ. / 19 fichiers | Remplacer les appels à `7z`/exécutables externes quand possible | 3, 6 |
| Fuseaux horaires | `Geomatic/TimeZones.h` (`CTimeZones`) | 39 occ. / 19 fichiers | OK — centraliser la conversion UTC ↔ local dans la base `CStationNetworkUpdater` | 6 |
| GRIB | `Geomatic/SfcGribsDatabase.h` (`CGribsMap`, `CSfcGribDatabase`) | 152 occ. / 43 fichiers | Base de `CGribUpdaterBase` (étape 6) | 6 |
| Localisation / métadonnées station | `Basic/ExtractLocationInfo.h`, `Basic/Location.h`, `Basic/WeatherStation.h` | 7 occ. / 6 fichiers | Remplacer les recherches d'élévation/nom maison dans les tâches provinciales | 6 |
| Horodatage de fichiers | `Basic/FileStamp.h` | 56 occ. / 41 fichiers | Réutiliser pour un `NeedDownload()` commun (aujourd'hui dupliqué) | 6 |
| Paramètres application | `Basic/Registry.h` (`CRegistry`, `GetValue<T>`/`SetValue<T>`) | 28 occ. / 10 fichiers | Stockage de préférences hors projet ; **pas** pour les secrets | 3 |
| Progression / annulation | `Basic/Callback.h` (`PushTask`, `StepIt`, `GetUserCancel`, `AddMessage`) | partout | Seul canal de remontée des messages (remplace toute GUI directe) | 5 |
| Messages d'erreur | `Basic/ERMsg` | partout | OK ; ajouter un convertisseur `CException → ERMsg` **côté Basic** pour se passer de `SYGetMessage` (72 appels, lib `wbsUI`) tant que WinINet subsiste | 5 |
| Ligne de commande | `UI/Common/StandardCmdLine.h` (`CStdCmdLine` : `EXECUTE`, `LOG`, `SHOW`, `HELP`) | 12 occ. / 3 fichiers | Conserver pour l'exe MFC ; extraire la logique vers une CLI sans MFC | 5 |
| Tests unitaires | `wbs/test` (MSUnitTestFramework + `vstest`, CMake `FindMSUnitTestFramework.cmake`) | — | Réutiliser le même cadre et le même module CMake pour `WeatherUpdater/test` | 0 |
| Modèle de build | `wbsTools/BioSIM/CMakeLists.txt`, `wbs/src/*/CMakeLists.txt` | — | Copier le modèle (MFC, boost, GDAL, `/DELAYLOAD`) | 2 |

#### b) Disponible mais à utiliser avec précaution

| Composant | Constat | Recommandation |
|---|---|---|
| `Basic/UtilStd.h` — `Encrypt` / `Decrypt` | Existe, déjà prévu dans `TaskBase.cpp` (lignes 199/228, commenté) et `SolutionMesonetHourly.cpp` ligne 73, **mais la clé par défaut est codée en dur dans un dépôt public** | Réactivation possible comme *quick win* (obfuscation), mais la cible doit être DPAPI / Credential Manager (étape 3) |
| `Basic/Rijndael.h` (AES, mode ECB par défaut) | Primitive bas niveau, ECB sans IV | Ne pas utiliser directement pour les secrets |
| `Simulation/ExecutableFactory.h` | Fabrique à tableaux fixes (`MAX_CLASS = 20`) | **Ne pas** s'en inspirer ; `CTaskFactory` est meilleure. À terme, une fabrique générique commune pourrait servir aux deux |
| `UI/Common/UtilWWW.h` (partie WinINet) | API MFC (`CString`, `CHttpConnectionPtr`) ; impose la lib `wbsUI` | À déprécier progressivement au profit des variantes curl |

#### c) Contraintes de compatibilité imposées par `wbs/src`

- `Simulation/WeatherUpdater.cpp` (`CWeatherUpdate::Execute`) lance `WeatherUpdater.exe "<projet>" -e -l "<log>" [-Show]` via `CRegistry::WEATHER_UPDATER` → **ce contrat CLI doit être conservé** (y compris le fichier `.log`).
- `CWeatherUpdate::GenerateWUProject` écrit lui-même un projet XML (`<WeatherUpdater version="2">`, tâche `type="GoogleDrive"`, paramètres `GoogleDriveLink`, `DownloadPath`, `OutputPath`, `ShowProgress`, `UnzipFile`) → ces noms ne doivent pas changer ; à ajouter au corpus de tests *round‑trip* (étape 0).

---

<a id="sect-2"></a>

## 2. Principes directeurs

- **Pas de régression fonctionnelle** : les fichiers projet `.xml` existants doivent continuer à se charger (noms de classes et d'attributs = format de persistance, **ne pas les renommer**).
- **Petites PR atomiques**, une étape = une ou plusieurs PR relisibles.
- **Filet de sécurité d'abord** (build reproductible + tests de caractérisation) avant tout refactoring structurel.
- Pas de réécriture « big bang » : stratégie *strangler* tâche par tâche.
- Respecter les conventions du dépôt (`namespace WBSF`, préfixe `C` pour les classes, `ERMsg` pour les erreurs).

---

<a id="sect-3"></a>

## 3. Plan de travail par étapes

<a id="etape-0"></a>

### Étape 0 — Préparation et filet de sécurité *(prérequis à tout le reste)*

**Objectif** : pouvoir modifier le code en sachant détecter une régression.

- [ ] Vérifier que `WeatherUpdater.sln` compile en Debug/Release x64 (v143, C++17) et documenter la procédure (dépendances : `wbs/src/*`, boost, GDAL, curl, MFC).
- [ ] Constituer un **corpus de projets `.xml` de référence** (un par type de tâche enregistrée) : chargement → sauvegarde → comparaison binaire (test *round‑trip*).
- [ ] Ajouter un test listant les 69 tâches enregistrées : chaque `CreateObject(name)` réussit, `GetNbAttributes()` cohérent avec `Name(i)`/`Type(i)`.
- [ ] Tests de caractérisation des fonctions pures (ex. `CUIHRDPS::GetTRef`, parsers CSV/texte des sources) à partir d'échantillons de fichiers bruts enregistrés dans `wbs/test` ou un nouveau dossier `wbsTools/WeatherUpdater/test/data`.
- [ ] Inclure dans le corpus le projet généré par `CWeatherUpdate::GenerateWUProject` (`wbs/src/Simulation/WeatherUpdater.cpp`) et un test du contrat CLI `"<projet>" -e -l "<log>" [-Show]` utilisé par BioSIM.
- [ ] Réutiliser le cadre de `wbs/test` (MSUnitTestFramework, `wbs/test/cmake/FindMSUnitTestFramework.cmake`) pour créer `wbsTools/WeatherUpdater/test`.
- [ ] Ajouter `.editorconfig` / `.clang-format` (sans reformater massivement à ce stade).

**Livrable** : build documenté + suite de tests exécutable localement.
**Critère de fin** : les tests passent sur `master` actuel.

---

<a id="etape-1"></a>

### Étape 1 — Nettoyage sans risque (quick wins)

**Objectif** : réduire le bruit sans changer le comportement.

- [ ] **Code mort — fichiers non compilés** (26) : décider pour chacun *supprimer* ou *réintégrer* :
  `20thReanalysisProject`, `AnusplineVsBioSIM`, `CESM1_10km`, `CompareWeather`, `CompareWeather2`, `CreateNormalFromGrid`, `CreateOURANOSNormal`, `CRU31Extractor`, `DailyDBFromHourly`, `GCM_10km`, `GCM4`, `HadGEM2_10km`, `MADIS`, `MIROC_10km`, `NormalDBCreator`, `NormalDBFromNormal`, `SolutionMesonetHourly`, `Stardex`, `TYNExtractor`, `UIBC_PAWS`, `UIBCSnowPillows`, `UIClimaticChange`, `UICMIP5`, `UIMDDELCC`, `UISOPFEUHourly`, `UIUSHourly`.
  → Les déplacer d'abord dans `Tasks/legacy/` (historique Git conservé), puis supprimer après validation.
- [ ] Supprimer le code commenté obsolète (+/-5 300 lignes), en priorité `WeatherUpdaterCmdLine.cpp` et les blocs `//ERMsg msg = …`.
- [ ] Vérifier l'usage de `WUCmdLineInfo.*` et supprimer si inutilisé.
- [ ] Supprimer `Tasks/consolePipe.h` (675 LOC, inclus nulle part ; `CCallcURL::CallApp` de `Basic` couvre le besoin).
- [ ] Remplacer les appels `UtilWin::` (MFC, `CString`) par leurs équivalents `WBSF::` de `Basic/UtilStd.h` : `SetFileExtension` (×18), `GetFileTitle` (×11), `GetFileList` → `GetFilesList` (×6), `GetPath`, `SetFileTitle`, `CreateMultipleDir`, `FileExist` → `FileExists`, `GetDirList` → `GetDirectoriesList`, `WinExecWait`, `ToUTF8` → `ANSI_UTF8`, `StringTokenizerReal` → `Tokenize`.
- [ ] Fusionner les deux `stdafx.h` identiques (un seul PCH partagé).
- [ ] Supprimer le code mort de `CTaskFactory::CreateObject` (`int i = 0; i = 5;`).
- [ ] Convertir tous les fichiers source en **UTF‑8 (avec BOM pour MSVC)** ; garder `WeatherUpdater.rc` en UTF‑16 si nécessaire.
- [ ] Ajouter `override` partout (clang-tidy `modernize-use-override`), retirer les `virtual` redondants.
- [ ] `NULL` → `nullptr`, `typedef` → `using`.

**Critère de fin** : build vert, tests étape 0 verts, diff purement « cosmétique ».

---

<a id="etape-2"></a>

### Étape 2 — Build moderne et CI

**Objectif** : intégrer WeatherUpdater à la chaîne CMake du dépôt (CLion) et à la CI.

- [ ] Créer `wbsTools/WeatherUpdater/Tasks/CMakeLists.txt` → bibliothèque statique `WeatherUpdaterTasks` (liste **explicite** des sources, pas de `GLOB`, pour éviter de recompiler le code legacy), liée à `Basic`, `Geomatic`, `FileManager` ; `wbsUI` seulement tant que `UtilWWW`/`SYGetMessage` sont nécessaires (dépendance à retirer à l'étape 5).
- [ ] Créer `wbsTools/WeatherUpdater/CMakeLists.txt` → exécutable `WIN32` MFC (`CMAKE_MFC_FLAG 2`, `_AFXDLL`), sur le modèle de `wbsTools/BioSIM/CMakeLists.txt`.
- [ ] Gérer la variante française (`WeatherUpdaterFrc`) via une option CMake / ressource satellite plutôt qu'un second `.vcxproj` dupliqué.
- [ ] `add_subdirectory(WeatherUpdater)` dans `wbsTools/CMakeLists.txt`.
- [ ] Ajouter la cible de test (étape 0) à `.github/workflows/build-and-test.yml`.
- [ ] Activer `/W4` progressif + `/permissive-` sur la bibliothèque `Tasks`.

**Critère de fin** : `cmake --build` produit un exécutable fonctionnel équivalent ; CI verte.

---

<a id="etape-3"></a>

### Étape 3 — Sécurité et robustesse

**Objectif** : corriger les risques concrets avant d'aller plus loin.

- [ ] **Mots de passe** : ne plus écrire les attributs `T_PASSWORD` en clair dans le XML. Option rapide : réactiver `WBSF::Encrypt/Decrypt` (`Basic/UtilStd.h`, appels déjà commentés dans `TaskBase.cpp`) — simple obfuscation car la clé est publique. Cible : Windows Credential Manager / DPAPI (`CryptProtectData`), avec migration transparente des anciens projets (lecture clair → réécriture chiffrée). Ne pas utiliser `CRegistry` ni `Rijndael` (ECB) directement pour les secrets.
- [ ] Recenser les identifiants codés en dur (ex. `CopyFTP.cpp` ligne 79 — credentials anonymes) et les URL `http://`/`ftp://` → passer en `https://` lorsque le serveur le permet.
- [ ] Appels `WinExecWait` / lignes de commande construites par concaténation : **échapper / citer** systématiquement les chemins et paramètres utilisateurs (risque d'injection de commande).
- [ ] Remplacer les 8 `catch (...)` silencieux par une journalisation via `ERMsg`/`CCallback`.
- [ ] Centraliser les délais/réessais (+/-208 boucles manuelles, 18 `Sleep`) dans une politique de *retry* commune, en s'appuyant sur ce qui existe déjà : paramètre `maxTry` de `GetHttpConnection`/`GetFtpConnection` et `WaitServer()` (`UI/Common/UtilWWW.h`), à déplacer dans `Basic`.
- [ ] Ajouter une fonction de *quoting* des arguments dans `Basic/UtilStd` et l'utiliser pour tous les `WinExecWait` / `CCallcURL::CallApp`.
- [ ] Vérifier l'annulation (`callback.GetUserCancel()`) dans toutes les boucles longues.

**Critère de fin** : aucun secret en clair dans les projets sauvegardés ; revue sécurité OK.

---

<a id="etape-4"></a>

### Étape 4 — Refonte du noyau `CTaskBase` / `CTaskFactory`

**Objectif** : rendre l'ajout/maintenance d'une tâche simple et sûre.

- [ ] **Descripteur d'attributs unique** remplaçant les tableaux parallèles :
  ```cpp
  struct AttributeDef { const char* name; size_t type; std::string (*option)(); std::string (*def)(const CTaskBase&); };
  static const std::array<AttributeDef, NB_ATTRIBUTES> ATTRIBUTES = {{ … }};
  ```
  `Name()`, `Type()`, `Option()`, `Default()` deviennent génériques dans la classe de base. Migration tâche par tâche (compatibilité XML garantie par les noms).
- [ ] **Enregistrement** : macro ou template `REGISTER_TASK(CUIHRDPS)` supprimant le cast `(createF)` ; `create()` via `std::make_shared`.
- [ ] Remplacer les `IsHourly()/IsDaily()/…` virtuels par un `CUpdaterTypeMask` retourné par une seule méthode `Capabilities()`.
- [ ] Remplacer les méthodes vides (`GetStationList`, `GetWeatherStation`, `GetGribsList`…) par des **interfaces de capacité** (`IStationProvider`, `IGribsProvider`, `IRadarProvider`) découvertes via `dynamic_cast` ou le masque de capacités.
- [ ] Corriger les fautes d'API en gardant un alias déprécié : `GetFilePaht` → `GetFilePath`, `CreateFromClipbord` → `CreateFromClipboard`.
- [ ] Supprimer les constructeurs/opérateurs de copie triviaux (`CTaskAttribute`) → règle du zéro.
- [ ] `SetLastMsg() const` avec `const_cast` → `mutable` ou suppression.

**Critère de fin** : toutes les tâches compilées utilisent le nouveau descripteur ; tests *round‑trip* XML identiques.

---

<a id="etape-5"></a>

### Étape 5 — Découplage GUI / logique métier

**Objectif** : rendre `Tasks` utilisable sans MFC (CLI, tests, futur portage Linux — voir le dossier `Ubuntu/`).

- [ ] Retirer les dépendances à `wbsUI` depuis `Tasks/` : `SYShowMessage.h` n'est utilisé que pour `SYGetMessage(CException&)` (72 appels dans les `catch` WinINet) → fournir un convertisseur dans `Basic` puis le supprimer quand WinINet aura disparu. Les messages passent exclusivement par `CCallback`/`ERMsg`.
- [ ] Isoler les dépendances Windows (presse-papier, `UINT` d'IDs de ressources, `ShellExecute`) derrière une petite interface `IPlatform`.
- [ ] Séparer clairement **config** (`UI*` : attributs) et **moteur** (`HRDPS`, `HRRR`, …) — généraliser le motif déjà présent `CUIHRDPS` → `CHRDPS`.
- [ ] Introduire une **couche HTTP/FTP unique** (`IDownloader`) implémentée avec `Basic/CallcURL` (`get_URL_text`, `copy_file`, `copy_files` parallèle) et les variantes `*Curl` de `UtilWWW` (à déplacer dans `Basic`) ; injectable pour les tests (mock). Migrer source par source les +/-300 appels WinINet (`GetHttpConnection`, `GetPageText`, `CopyFile`, `FindFiles`, …) et éliminer les +/-537 usages de types MFC dans `Tasks/`.
- [ ] Externaliser les URL des sources dans une table de configuration (une par source) plutôt que des littéraux dispersés.
- [ ] Ajouter une vraie **CLI** (`WeatherUpdaterCli`) exécutant un projet sans fenêtre, basée sur `CTasksProject::Execute`, en conservant les options de `CStdCmdLine` (`-e`, `-l`, `-Show`) attendues par `CWeatherUpdate` (BioSIM).

**Critère de fin** : la bibliothèque `Tasks` compile sans `afxwin.h` dans ses en-têtes publics (hors ressources), CLI fonctionnelle.

---

<a id="etape-6"></a>

### Étape 6 — Déduplication des familles de tâches

**Objectif** : réduire massivement le volume de code.

| Famille | Action proposée |
|---|---|
| `GCM_10km`, `HadGEM2_10km`, `MIROC_10km`, `CESM1_10km` | Une classe `CGCM10kmBase` paramétrée (nom du modèle, URL, variables) ; décider d'abord s'ils sont encore utiles (non compilés actuellement) |
| `UIGribCurrent` / `UIGribForecast` / `UIGribHistorical` | Extraire `CGribUpdaterBase` (sélection des variables, niveaux, période, téléchargement) |
| `CompareWeather` / `CompareWeather2` | Fusionner en une tâche avec option |
| Réseaux provinciaux (`UIManitoba`, `UINewBrunswick`, `UIOntario`, `UIQuebec`, `UINovaScotia`, `UISaskatchewan`, `UINewfoundland`, …) | Classe de base `CStationNetworkUpdater` : *template method* `LoadStationList()` → `DownloadStation()` → `ParseRecord()` → `ToWeatherStation()` |
| `UIEnvCanHourly` / `UIEnvCanDaily` | Mutualiser la gestion de la liste de stations ECCC et des requêtes |
| Listes `Option()` répétées (variables, niveaux) | Constantes partagées (ex. niveaux ISBL de HRDPS dupliqués dans `Option()` et `Execute()`) |

Briques `wbs/src` à utiliser dans ces classes de base : `CSVIterator` (parsing), `json11` (API REST), `CTimeZones` (UTC/local), `CFileStamp` (`NeedDownload()` commun), `CLocationExtractor`/`CLocation` (métadonnées stations), `CGribsMap`/`CSfcGribDatabase` (GRIB), `gzip`/`ZIP` (archives).

**Critère de fin** : réduction mesurable des lignes (objectif indicatif : −20 %), tests verts.

---

<a id="etape-7"></a>

### Étape 7 — Découpage des fichiers géants et lisibilité

**Objectif** : fonctions < +/-80 lignes, fichiers < +/-800 lignes.

- [ ] `UIEnvCanHourly.cpp` (2 314 LOC), `UIManitoba.cpp`, `QualityControl.cpp`, `UIMesoWest.cpp`, `UIACIS.cpp`, `UICMIP6.cpp`, `HRDPS.cpp`, `UINewBrunswick.cpp`, `TYNExtractor.cpp` : extraire parsers, listes de stations, conversions d'unités dans des fichiers dédiés (`<Source>/Parser.cpp`, `<Source>/Stations.cpp`).
- [ ] Organiser `Tasks/` en sous-dossiers : `core/`, `updaters/hourly`, `updaters/daily`, `updaters/gribs`, `updaters/forecast`, `tools/`.
- [ ] Nommage explicite des variables (`str`, `m`, `d`, `hh` → noms métier), suppression des nombres magiques (indices de colonnes, offsets de sous-chaînes).
- [ ] Uniformiser la langue des commentaires (anglais) et l'en-tête de licence.

---

<a id="etape-8"></a>

### Étape 8 — Modernisation C++ et outillage qualité

- [ ] `clang-tidy` (profils `modernize-*`, `bugprone-*`, `performance-*`, `readability-*`) en CI, en mode « nouveaux avertissements interdits ».
- [ ] `clang-format` appliqué **dossier par dossier** (une PR dédiée, sans changement fonctionnel).
- [ ] `new` bruts (+/-92) → `std::make_unique` / `std::make_shared`.
- [ ] `std::filesystem` à la place des utilitaires de chemins maison lorsque pertinent.
- [ ] Revue de l'usage d'OpenMP (18 `#pragma omp`) : sécurité des accès partagés (`CCallback`, conteneurs).
- [ ] Analyse statique MSVC (`/analyze`) ponctuelle.

---

<a id="etape-9"></a>

### Étape 9 — Documentation

- [ ] `wbsTools/WeatherUpdater/README.md` : architecture, build, ajout d'une nouvelle tâche (guide pas à pas), format XML du projet, usage CLI.
- [ ] Tableau des sources de données (nom, URL, type horaire/journalier/GRIB, état : maintenue / obsolète).
- [ ] Changelog des ruptures éventuelles (noms d'API corrigés, stockage des mots de passe).

---

<a id="sect-4"></a>

## 4. Séquencement et effort indicatif

```
Étape 0 ──► Étape 1 ──► Étape 2 ──► Étape 3
                              │
                              └──► Étape 4 ──► Étape 5 ──► Étape 6 ──► Étape 7
                                                                     │
Étape 8 (continu, à partir de l'étape 2) ◄───────────────────────────┘
Étape 9 (continu, finalisé en dernier)
```

| Étape | Effort estimé | Risque | Priorité |
|---|---|---|---|
| 0 — Filet de sécurité | 3–5 jours | Faible | 🔴 Haute |
| 1 — Nettoyage | 2–3 jours | Faible | 🔴 Haute |
| 2 — CMake / CI | 3–5 jours | Moyen (dépendances) | 🔴 Haute |
| 3 — Sécurité | 3–4 jours | Moyen (compat. projets) | 🔴 Haute |
| 4 — Noyau Task | 5–8 jours | Moyen | 🟠 Moyenne |
| 5 — Découplage GUI | 8–12 jours | Élevé | 🟠 Moyenne |
| 6 — Déduplication | 8–12 jours | Moyen | 🟠 Moyenne |
| 7 — Découpage fichiers | 5–8 jours | Faible | 🟡 Basse |
| 8 — Modernisation / outillage | continu | Faible | 🟡 Basse |
| 9 — Documentation | 2–3 jours | Faible | 🟡 Basse |

<a id="sect-5"></a>

## 5. Risques et mesures

| Risque | Mesure |
|---|---|
| Casser la compatibilité des projets `.xml` existants | Tests *round‑trip* (étape 0) ; ne jamais renommer `CLASS_NAME` ni les noms d'attributs |
| Casser l'intégration BioSIM (`CWeatherUpdate` dans `wbs/src/Simulation`) | Tests du contrat CLI (`-e -l -Show`) et du XML généré par `GenerateWUProject` |
| Déplacer du code de `wbsUI` vers `Basic` impacte les autres outils (BioSIM, éditeurs) | Déplacement avec alias de compatibilité dans `UtilWWW.h`, build complet du dépôt en CI |
| Sources de données distantes indisponibles / changeantes pendant les tests | Échantillons figés + `IDownloader` mocké ; tests réseau optionnels et non bloquants |
| Dépendances lourdes (GDAL, boost, curl) compliquant CMake | Réutiliser les variables existantes (`EXTERNAL_LIB_DIR`, `GDAL_LIB_DIRS`) du build racine |
| Suppression de code « mort » encore utilisé ailleurs | Passage par `Tasks/legacy/` + validation de l'équipe métier avant suppression |
| Régressions dans les traitements longs (GRIB, QC) | Comparaison de sorties sur jeux de données de référence avant/après |

<a id="sect-6"></a>

## 6. Définition de « terminé » (par PR)

- Build Debug + Release x64 vert (vcxproj **et** CMake une fois l'étape 2 faite).
- Tests unitaires et *round‑trip* verts.
- Pas de nouveau avertissement clang-tidy / compilateur.
- Comportement vérifié manuellement sur au moins un projet réel pour les tâches touchées.
- Documentation mise à jour si l'API ou l'usage change.
