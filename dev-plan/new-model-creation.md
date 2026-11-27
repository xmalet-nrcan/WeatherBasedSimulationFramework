# Créer un nouveau modèle dans `wbsModels`

> Guide déduit des modèles existants (`Solar`, `YellowheadedSpruceSawfly`, `LaricobiusOsakensis`, …) et de `wbs/src/ModelBase`.

---

## 1. Comment fonctionne un modèle BioSIM

Un modèle se compose de **deux éléments** qui doivent rester cohérents :

| Élément | Rôle | Emplacement |
|---|---|---|
| **DLL** (`<Nom>.dll`) | Code C++ : lit les paramètres, la météo, calcule les sorties | Source : `wbsModels/<Nom>/` → binaire copié dans `bin/<Config>x64/Models/` |
| **Fichier de définition** (`<Nom>.mdl`, XML) | Décrit le modèle pour BioSIM : titre, DLL, paramètres d'entrée (interface), variables de sortie, pas de temps | `bin/Releasex64/Models/<Nom>.mdl` (suivi par Git) |

Chaîne d'exécution :

```
BioSIM ──lit──► <Nom>.mdl ──charge──► <Nom>.dll
                                       │  (exports fournis par ModelBase/EntryPoint.cpp :
                                       │   RunModelFile, RunModelStream, RunSimulatedAnnealing…)
                                       ▼
                         CModelFactory::CreateObject()  → votre classe dérivée de CBioSIMModelBase
                                       ▼
                         ProcessParameters(parameters)   ← valeurs de <InputVariableArray>
                                       ▼
                         Execute() → OnExecuteHourly/Daily/Monthly/Annual/Atemporal()
                                       (choisi selon le pas de temps demandé : <OutputTypeMode>)
                                       ▼
                         m_output (CModelStatVector)     → colonnes = <OutputVariableArray>
```

Vous n'écrivez **aucun export DLL** : il suffit de lier `ModelBase` et d'enregistrer votre classe avec `CModelFactory::RegisterModel`.

> ⚠️ **Le `.mdl` n'est jamais généré automatiquement** à partir de la DLL : il se crée et se maintient à la main (voir [Étape 7](#étape-7--créer-le-fichier-mdl)).

---

## 2. Choisir un gabarit

| Type de modèle | Exemple à copier | Structure |
|---|---|---|
| **Simple** (indice climatique, degrés-jours, phénologie par équation) | `wbsModels/Solar`, `wbsModels/YellowheadedSpruceSawfly` | `<Nom>Model.h/.cpp` seulement |
| **Individus / population** (cycle de vie, stades, mortalité, ponte) | `wbsModels/LaricobiusOsakensis`, `LaricobiusNigrinus`, `AprocerosLeucopoda` | `<Nom>Model.*` (modèle BioSIM) + `<Nom>.*` (individu/hôte/peuplement : `CIndividual`, `CHost`, `CStand`) + `<Nom>Equations.*` (`CEquationTableLookup`) |
| **Famille de modèles partageant du code** | `SpruceBudworm` (`SpruceBudwormLib` + plusieurs DLL), `Climatic` (`ClimaticLib`), `Tranosema` | Une bibliothèque statique `*Lib` + une DLL par variante |

---

## 3. Marche à suivre

### Étape 1 — Créer le dossier

```
wbsModels/
└── MonInsecte/                    ← pas d'espace dans le nom (contrairement à "Popillia Japonica")
    ├── CMakeLists.txt
    ├── MonInsecteModel.h
    ├── MonInsecteModel.cpp
    ├── (MonInsecte.h / .cpp)            ← si modèle à individus
    └── (MonInsecteEquations.h / .cpp)   ← si équations de développement/survie
```

Encoder les fichiers en **UTF‑8 avec BOM** (certains modèles utilisent des identifiants grecs : `μ`, `ѕ`, `ʎ`…).

### Étape 2 — Écrire la classe du modèle

**`MonInsecteModel.h`**

```cpp
#pragma once

#include "ModelBase/BioSIMModelBase.h"

namespace WBSF
{
	class CMonInsecteModel : public CBioSIMModelBase
	{
	public:

		CMonInsecteModel();

		virtual ERMsg ProcessParameters(const CParameterVector& parameters) override;
		virtual ERMsg OnExecuteDaily() override;
		//virtual ERMsg OnExecuteAnnual() override;   // si sorties annuelles

		static CBioSIMModelBase* CreateObject() { return new CMonInsecteModel; }

	private:

		bool   m_bCumulative;
		double m_threshold;
	};
}
```

**`MonInsecteModel.cpp`**

```cpp
//*****************************************************************************
// 2026-11-27	1.0.0	<Auteur>	Creation
//*****************************************************************************
#include "ModelBase/EntryPoint.h"
#include "Basic/DegreeDays.h"
#include "MonInsecteModel.h"

using namespace std;
using namespace WBSF::HOURLY_DATA;

namespace WBSF
{
	// Links this class with the DLL entry point (ModelBase/EntryPoint.cpp)
	static const bool bRegistred =
		CModelFactory::RegisterModel(CMonInsecteModel::CreateObject);

	enum TOutput { O_DD, O_CUMUL_DD, O_EMERGENCE, NB_OUTPUTS };

	CMonInsecteModel::CMonInsecteModel()
	{
		// Must equal the number of *variables* in <InputVariableArray> of the .mdl
		// (titles, lines and static texts are not counted). -1 disables the check.
		NB_INPUT_PARAMETER = 2;
		VERSION = "1.0.0 (2026)";

		m_bCumulative = false;
		m_threshold = 5;
	}

	ERMsg CMonInsecteModel::ProcessParameters(const CParameterVector& parameters)
	{
		ERMsg msg;

		size_t c = 0;
		m_bCumulative = parameters[c++].GetBool();   // same order as the .mdl
		m_threshold = parameters[c++].GetFloat();

		return msg;
	}

	ERMsg CMonInsecteModel::OnExecuteDaily()
	{
		ERMsg msg;

		CTPeriod p = m_weather.GetEntireTPeriod(CTM(CTM::DAILY));
		m_output.Init(p, NB_OUTPUTS, -999);           // -999 = <MissingValue> of the .mdl

		CDegreeDays DD(CDegreeDays::DAILY_AVERAGE, m_threshold);

		for (size_t y = 0; y < m_weather.size(); y++)
		{
			double sumDD = 0;
			CTPeriod py = m_weather[y].GetEntireTPeriod(CTM(CTM::DAILY));
			for (CTRef TRef = py.Begin(); TRef <= py.End(); TRef++)
			{
				const CWeatherDay& wDay = m_weather.GetDay(TRef);
				double dd = DD.GetDD(wDay);
				sumDD += dd;

				m_output[TRef][O_DD] = dd;
				m_output[TRef][O_CUMUL_DD] = sumDD;
				m_output[TRef][O_EMERGENCE] = 100.0 / (1.0 + exp(-(sumDD - 300.0) / 40.0));
			}

			HxGridTestConnection();  // keeps distributed (hxGrid) sessions alive in long loops
		}

		return msg;
	}
}
```

Points clés de l'API (`wbs/src/ModelBase/BioSIMModelBase.h`) :

| Membre / méthode | Usage |
|---|---|
| `m_weather` (`CWeatherStation`) | Météo d'entrée ; `m_weather.IsHourly()`, `ComputeHourlyVariables()` si le modèle a besoin de l'horaire |
| `m_info` (`CTransferInfoIn`) | Localisation (`m_info.m_loc.m_lat/m_lon/m_elev`), pas de temps demandé (`m_info.m_TM`), graine |
| `m_output` / `SetOutput()` | Résultat : une ligne par pas de temps, une colonne par variable de sortie |
| `OnExecuteHourly/Daily/Monthly/Annual/Atemporal` | Appelée selon le pas de temps choisi dans BioSIM ; n'implémenter que ceux déclarés dans le `.mdl` |
| `RandomGenerator()` | Générateur aléatoire initialisé avec la graine de la simulation (à utiliser pour la stochasticité) |
| `CModelStatVectorTemplate<N>` | Variante typée de `CModelStatVector` (voir `YHSSModel.cpp`) |

Utilitaires réutilisables : `Basic/DegreeDays.h`, `Basic/UtilTime.h`, `Basic/Statistic.h`, `Basic/Evapotranspiration.h`, `ModelBase/DevRateEquation.h`, `ModelBase/SurvivalEquation.h`, `ModelBase/ModelDistribution.h`, `ModelBase/IndividualBase.h`, `ModelBase/SnowMelt.h`, distributions `boost::math`.

### Étape 3 — (Modèle à individus) Individu, hôte, peuplement, équations

Sur le modèle de `LaricobiusOsakensis` :

- **`<Nom>Equations`** dérive de `CEquationTableLookup` et implémente `ComputeDailyDevlopmentRate`, `ComputeDailySurvivalRate`, `ComputeOvipositionRatio` ; paramètres par défaut dans des tableaux `static const double` indexés par des `enum`.
- **Individu** dérive de `CIndividual` : `Live()`, `Brood()`, `Die()`, `GetStat()`, `GetNbStages()`, `CreateCopy()`.
- **Hôte** dérive de `CHost`, **peuplement** de `CStand` (contient les équations partagées).
- Le modèle crée le peuplement, l'hôte, initialise la population (`pHost->Initialize<CIndividu>(CInitialPopulation(...))`) puis boucle sur les jours : `stand.Live(day)`, `stand.GetStat(d, output[d])`, `stand.AdjustPopulation()`.

### Étape 4 — `CMakeLists.txt` du modèle

Copier celui de `wbsModels/Solar/CMakeLists.txt` en changeant le nom :

```cmake
cmake_minimum_required(VERSION 3.24)

project(MonInsecte)

set(CMAKE_CXX_STANDARD 17)

file(GLOB SOURCE_FILES ./*.h ./*.cpp)

include_directories(
  ${CMAKE_CURRENT_SOURCE_DIR}
  ${CMAKE_CURRENT_SOURCE_DIR}/../../wbs/msvc/stdafx
  ${CMAKE_CURRENT_SOURCE_DIR}/../../wbs/src
  ${EXTERNAL_PROJECTS_DIR}
)

add_library(MonInsecte SHARED ${SOURCE_FILES})

# The DLL file name must match <EXE> in the .mdl
# set_target_properties(MonInsecte PROPERTIES OUTPUT_NAME "Mon Insecte")

target_link_libraries(MonInsecte PUBLIC
	${EXTERNAL_LIB_DIR}/libboost_thread-vc143-mt$<$<CONFIG:Debug>:-gd>-x64-1_84.lib
	${EXTERNAL_LIB_DIR}/libboost_chrono-vc143-mt$<$<CONFIG:Debug>:-gd>-x64-1_84.lib
	${EXTERNAL_LIB_DIR}/libboost_filesystem-vc143-mt$<$<CONFIG:Debug>:-gd>-x64-1_84.lib
	${EXTERNAL_LIB_DIR}/libboost_serialization-vc143-mt$<$<CONFIG:Debug>:-gd>-x64-1_84.lib
	version.lib
	Basic
	ModelBase
)
```

> Remarque : les modèles existants utilisent `../../msvc/stdafx`, un chemin qui n'existe pas (le bon dossier est `wbs/msvc/stdafx`). Ça fonctionne quand même parce que les modèles n'incluent pas `stdafx.h`.

Pour une famille de modèles : créer `add_library(MonInsecteLib STATIC …)` avec le code commun, puis une DLL par variante liée à `MonInsecteLib` (voir `SpruceBudworm/CMakeLists.txt`).

### Étape 5 — Enregistrer le modèle dans `wbsModels/CMakeLists.txt`

```cmake
add_subdirectory(MonInsecte)
...
if ("${CMAKE_CXX_COMPILER_ID}" STREQUAL "MSVC")
  ...
  set_target_properties(MonInsecte PROPERTIES FOLDER "wbsModels")
endif()
```

### Étape 6 — (Optionnel) Projet Visual Studio

Les modèles ont aussi un `.sln`/`.vcxproj` autonome. Pour en créer un : copier `Solar.vcxproj` + `Solar.sln`, renommer, **générer un nouveau `ProjectGuid`**, et garder :

- `ConfigurationType = DynamicLibrary`, `PlatformToolset = v143`, `LanguageStandard = stdcpp17` ;
- `AdditionalIncludeDirectories = ..\..\External;..\..\wbs\src` ;
- `ProjectReference` vers `..\..\wbs\msvc\Basic.vcxproj` et `..\..\wbs\msvc\ModelBase.vcxproj` ;
- l'étape post-build qui copie la DLL :
  `copy "$(OutDir)$(TargetName)$(TargetExt)" "..\..\bin\Release$(Platform)\Models\$(TargetName)$(TargetExt)"`.

> Le build CMake **ne copie pas** la DLL dans `bin/…/Models` : la copier à la main ou ajouter une commande `POST_BUILD`.

### Étape 7 — Créer le fichier `.mdl`

> [!IMPORTANT]
> **Le fichier `.mdl` n'est PAS généré automatiquement.**
> - Aucune étape de build (CMake, `.vcxproj`) ni aucun code ne le produit à partir de la DLL.
> - La DLL n'expose que sa version (`GetModelVersion`), **pas** la description de ses paramètres ni de ses sorties : BioSIM ne peut donc pas déduire le `.mdl` du code.
> - La cohérence DLL ↔ `.mdl` est **entièrement manuelle**. Une incohérence n'est détectée qu'à l'exécution, par exemple :
>   `ERROR_BAD_NUMBER_PARAMETER` → *« Model error: bad number of input parameters. Verify inputs parameters in the model definition (.mdl) »* (`wbs/src/ModelBase/ModelBaseError.cpp`).
>   D'autres écarts (ordre des paramètres, nombre ou ordre des colonnes de sortie) ne produisent **aucune erreur** : seulement des résultats faux ou mal étiquetés.
> - À chaque modification des paramètres ou des sorties dans le code, **mettre à jour le `.mdl` à la main**.

Deux façons de le créer :

1. **Avec l'éditeur de BioSIM (recommandé)** — Gestionnaire de fichiers → page **Modèles** :
   - **Nouveau** : crée un `.mdl` vide (`CModelMListBox::OnAfterAddItem` → `GetFM().Model().Set(name, CModel())`, `wbs/src/UI/FileManagerPages.cpp`) ;
   - **Éditer** : ouvre `CModelDlg` (`wbs/src/UI/ModelDlg.cpp`) pour saisir le titre, la DLL, les paramètres d'entrée, les variables de sortie, etc. ;
   - l'enregistrement passe par `CModel::Save` (`wbs/src/ModelBase/Model.cpp`).
2. **À la main** : copier un `.mdl` proche (ex. `bin/Releasex64/Models/Solar.mdl` ou `Yellowheaded Spruce Sawfly.mdl`) et adapter le XML.

Squelette (format `version="3"`) :

```xml
<?xml version="1.0" encoding="Windows-1252"?>
<Model version="3">
    <Title>MonInsecte</Title>
    <Version>1.0</Version>
    <ID>.nul</ID>
    <EXE>MonInsecte.dll</EXE>                      <!-- = nom exact de la DLL -->
    <Behaviour>0</Behaviour>
    <Description>Phénologie de MonInsecte</Description>
    <WindowRect>0 0 100 300</WindowRect>
    <SimulatedCategory>TN T TX</SimulatedCategory> <!-- variables météo requises -->
    <TransferFileVersion>2</TransferFileVersion>
    <SSI/>
    <NbYearMin>1</NbYearMin>
    <NbYearMax>999</NbYearMax>
    <ThreadSafe>true</ThreadSafe>
    <InputVariableArray>
        <InputVariable>
            <Name>Cumulative</Name>
            <Caption>Cumulative output:</Caption>
            <Description/>
            <Type>0</Type>                         <!-- 0=Bool 1=Int 2=Real 3=String 4=File 5..7=List 8=Title 9=Line 10=StaticText -->
            <Rect>5 5 25 260</Rect>
            <SeparatorPos>160</SeparatorPos>
            <DefaultValue>0</DefaultValue>
            <MinValue>-999</MinValue>
            <MaxValue>999</MaxValue>
            <TextValue/>
        </InputVariable>
        <InputVariable>
            <Name>Threshold</Name>
            <Caption>Threshold (°C):</Caption>
            <Description/>
            <Type>2</Type>
            <Rect>30 5 50 260</Rect>
            <SeparatorPos>160</SeparatorPos>
            <DefaultValue>5</DefaultValue>
            <MinValue>-10</MinValue>
            <MaxValue>20</MaxValue>
            <TextValue/>
        </InputVariable>
    </InputVariableArray>
    <OutputTypeMode>2 0</OutputTypeMode>           <!-- pas de temps : 0=Annuel 1=Mensuel 2=Journalier 3=Horaire 4=Atemporel (CTRef::TType) -->
    <MissingValue>-999</MissingValue>
    <OutputVariableArray>
        <OutputVariable><Name>DD</Name><Title>DD</Title><Units/><Description/><TimeMode>4 0</TimeMode><Precision>2</Precision></OutputVariable>
        <OutputVariable><Name>CumulDD</Name><Title>Cumul DD</Title><Units/><Description/><TimeMode>4 0</TimeMode><Precision>2</Precision></OutputVariable>
        <OutputVariable><Name>Emergence</Name><Title>Emergence (%)</Title><Units/><Description/><TimeMode>4 0</TimeMode><Precision>2</Precision></OutputVariable>
    </OutputVariableArray>
    <Copyright/>
    <Credit/>
    <HelpFileName/>
</Model>
```

Types de paramètres : `ModelBase/ModelInputParameter.h` (`kMVBool`, `kMVInt`, `kMVReal`, `kMVString`, `kMVFile`, `kMVListByPos`, `kMVListByString`, `kMVListByCSV`, `kMVTitle`, `kMVLine`, `kMVStaticText`).

**Règles de cohérence DLL ↔ `.mdl`** :

| `.mdl` | Code C++ |
|---|---|
| `<EXE>` | Nom de fichier de la DLL (attention : la cible CMake `YellowheadedSpruceSawfly` ≠ `Yellowheaded Spruce Sawfly.dll` dans le `.mdl` → utiliser `OUTPUT_NAME`) |
| Nombre d'`InputVariable` de type variable (hors Title/Line/StaticText) | `NB_INPUT_PARAMETER` |
| Ordre des `InputVariable` | Ordre de lecture dans `ProcessParameters` (`parameters[c++]`) |
| Type de l'`InputVariable` | `GetBool()` / `GetInt()` / `GetFloat()` / `GetString()` |
| `<OutputTypeMode>` | Méthode `OnExecuteXxx()` implémentée |
| Nombre et ordre des `OutputVariable` | Colonnes de `m_output` (`enum TOutput … NB_OUTPUTS`) |
| `<MissingValue>` | Valeur d'initialisation de `m_output.Init(..., -999)` |
| `<SimulatedCategory>` | Variables météo réellement lues dans `m_weather` |
| `<ThreadSafe>` | `true` uniquement si aucun état `static` mutable dans le modèle |

Placer le fichier dans `bin/Releasex64/Models/` et l'ajouter à Git (`bin/` est dans `.gitignore`, les `.mdl` sont suivis explicitement) :

```powershell
git add -f "bin\Releasex64\Models\MonInsecte.mdl"
```

Documentation éventuelle (`.pdf`) : même dossier, même nom de base que le modèle (ex. `Yellowheaded Spruce Sawfly.pdf`).

### Étape 8 — Compiler et déployer

```powershell
cmake --build cmake-build-debug --target MonInsecte
Copy-Item <dossier de sortie>\MonInsecte.dll bin\Releasex64\Models\
```

(ou build Visual Studio avec la copie post-build de l'étape 6).

### Étape 9 — Tester dans BioSIM

1. Créer un projet BioSIM avec une **génération météo** (`WeatherGeneration`) sur quelques stations.
2. Ajouter une **exécution de modèle** (`ModelExecution`) avec `MonInsecte`.
3. Vérifier : chargement de la DLL, nombre de paramètres accepté, en-têtes/colonnes de sortie, valeurs plausibles, absence de `-999` inattendus.
4. Tester plusieurs pas de temps si plusieurs `OnExecuteXxx` sont implémentés, et plusieurs années (certains modèles exigent `GetNbYears() >= 2`).

### Étape 10 — (Optionnel) Calibration par recuit simulé

Si le modèle doit être ajusté sur des observations (voir `LaricobiusOsakensisModel.cpp`) :

- `NB_INPUT_PARAMETER = -1` et `ProcessParameters` qui accepte aussi la liste complète des paramètres à calibrer ;
- `AddDailyResult(header, data)` : stocke les observations dans `m_SAResult` ;
- `GetFValueDaily(CStatisticXY& stat)` : exécute le modèle et ajoute les paires (obs, sim) ;
- `IsParamValid()` : rejette les combinaisons de paramètres incohérentes.

L'outil BioSIM `ModelParameterization` / `InsectParameterization` utilise ces méthodes.

---

## 4. Checklist

- [ ] Dossier `wbsModels/<Nom>` sans espace, fichiers en UTF‑8.
- [ ] Classe dérivée de `CBioSIMModelBase`, `CreateObject()` statique, `CModelFactory::RegisterModel(...)` dans le `.cpp`.
- [ ] `NB_INPUT_PARAMETER` et `VERSION` définis dans le constructeur.
- [ ] `ProcessParameters` lit les paramètres dans l'ordre du `.mdl`.
- [ ] `OnExecuteXxx` correspondant au `<OutputTypeMode>` ; `m_output` initialisé avec `NB_OUTPUTS` colonnes.
- [ ] `CMakeLists.txt` du modèle (liens `Basic`, `ModelBase`, boost).
- [ ] `add_subdirectory` + `FOLDER "wbsModels"` dans `wbsModels/CMakeLists.txt`.
- [ ] `.mdl` créé **manuellement** (éditeur BioSIM ou copie), `<EXE>` = nom de la DLL, ajouté à Git (`git add -f`).
- [ ] `.mdl` revérifié après **chaque** modification des paramètres ou des sorties dans le code (aucune synchronisation automatique).
- [ ] DLL copiée dans `bin/<Config>x64/Models/`.
- [ ] Testé dans BioSIM (paramètres, sorties, plusieurs années/stations).
- [ ] En-tête de fichier avec historique des versions (`date  version  auteur  description`), comme dans les modèles existants.
