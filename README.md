# SimReady Library Advisor 0.3.0

NVIDIA SimReady Central에서 소품을 찾아 선택한 USD 패키지를 캐시하고, Windows UE 5.9의 열린 프로젝트에 정리해 임포트하고 현재 레벨에 배치하는 Codex 플러그인과 독립 CLI입니다. 검색과 캐시는 Python 3.12 표준 라이브러리로 실행합니다. 로그인, 유료 API, MCP 등록, Unreal 설치는 검색에 필요하지 않습니다.

## 바로 검색하기

ZIP을 풀었다면 아래 명령은 `plugins`와 `.agents`가 함께 있는 디렉터리에서 실행합니다. 소스 폴더에서도 같습니다.

```powershell
$skill = "plugins/simready-library-advisor/skills/simready-library-advisor"
$cli = "$skill/scripts/simready.py"
python -B $cli search "cardboard box" --category Warehouse --limit 2
python -B $cli datasets
python -B $cli search dishwasher --dataset LGElectronics/simready-assets --limit 1
python -B $cli search "blue plastic box" --semantic --limit 2
```

- 기본값은 `nvidia/simready-assets`입니다. `datasets`에서 다른 데이터셋을 골라 한 번에 하나씩 검색합니다. 이름·카테고리의 영문 부분 문자열을 AND로 대조합니다. 카테고리 트리가 없는 데이터셋에서는 `--category`를 빼세요. 검색어는 기본적으로 로컬에서 처리합니다. 온라인 조회 시 선택한 데이터셋·후보의 공개 URL을 요청합니다.
- `--semantic`은 입력한 검색어를 [NVIDIA Space](https://huggingface.co/spaces/nvidia/simready-central)로 전송합니다. 공개 가능한 일반 명사만 사용하세요. 상위 32건 중 지정 데이터셋과 **커밋까지** 맞는 후보만 사용합니다. 일치하지 않으면 일반 검색으로 다시 확인하세요.
- 인덱스는 1시간 캐시합니다. `search --refresh`는 최신 GitHub 스냅샷을 확인합니다. `scope.matches`는 라이선스 검사 전 건수입니다. 상위 최대 2 × limit건까지 메타데이터를 확인하며 limit은 1~5입니다. `excluded`에서 제외 이유를 확인하세요. 결과가 비어 있어도 전체 카탈로그에 없다고 단정할 수 없습니다.
- `results`의 pin, package_id, source, publisher, author, license, credit, thumbnail, categories, dependencies를 비교합니다. author가 null이면 별도 저작자가 확인되지 않은 상태입니다.

### 후보별 예상 전송량

추천에는 요청이 없어도 각 후보의 **예상 전송량**을 표시합니다. `search`와 `show`의 `estimated_transfer_bytes`가 기준입니다. 썸네일을 먼저 제외하고 패키지 안에서 동일한 SHA-256은 한 번만 셉니다. 같은 버전의 캐시에서 크기와 SHA-256이 일치하는 파일도 빼므로 모두 재사용하면 0 B입니다. 이 경우 최초 다운로드 크기도 함께 표시합니다.

| 필드 | 의미 |
|---|---|
| `estimated_transfer_bytes` / `estimated_transfer_mib` | 이번에 받을 에셋 본문 예상량. 1 MiB는 1,048,576 B |
| `unique_bytes` | 캐시가 비었을 때 최초 본문 전송량 |
| `payload_bytes` | 중복 경로까지 복원한 디스크상 파일 크기의 합 |
| `payload_received` | fetch에서 실제로 수신하고 검증한 본문 크기 |

파일을 저장하지 않으려면 `python -B $cli search "pallet wood" --no-cache` 또는 `python -B $cli show $pin --no-cache`를 사용합니다. 이 경우 로컬 캐시를 읽거나 쓰지 않고 최초 다운로드를 추정합니다. 메타데이터 조회, 네트워크 헤더, 재시도 비용은 예상량에서 제외합니다. 파일 목록이나 해시를 검증할 수 없으면 예상량을 확인할 수 없다고 안내합니다.

## 한 개 선택 후 다운로드

아래는 검증에 사용한 상자입니다. 다른 에셋은 검색 결과의 전체 pin을 그대로 사용합니다. `show`는 메타데이터 조회, `fetch`는 다운로드 또는 재사용, `verify`는 오프라인 검사입니다.

```powershell
$pin = "nvidia/simready-assets/box_cardboard_a01@653d91e182011f357cf1644013cc94ddf194d349"
python -B $cli show $pin
python -B $cli fetch $pin --max-mib 20
python -B $cli verify $pin
```

`roots` 안의 USD를 사용하고 `receipt`와 `notice`는 출처 기록과 함께 보존합니다. 루트만 복사하면 상대 참조가 끊어집니다. 고정 커밋의 패키지 정의와 BOM의 SHA-256, 모든 본문 파일의 크기·해시를 대조합니다. 루트 목록과 LICENSE.txt는 같은 커밋에서 가져옵니다. 전자서명이나 모든 포맷의 의미 검증은 제공하지 않습니다.

- Windows 기본 경로는 `%LOCALAPPDATA%\SimReadyAdvisor`입니다. 다른 OS는 `~/.cache/SimReadyAdvisor`입니다. `catalog`에 인덱스, `meta`에 정의·BOM·루트·라이선스·영수증, `assets`에 데이터셋/커밋/이름별 원본을 둡니다. 신뢰할 수 있는 로컬 SSD에 두세요. 샌드박스에서 LocalAppData가 가상화되면 일반 터미널에서 사용한 절대 경로를 명시합니다.
- 설정 우선순위는 `python -B $cli --cache "D:\SimReadyCache" search pallet`, 실행 세션의 `$env:SIMREADY_CACHE = "D:\SimReadyCache"`, 기본 경로 순입니다. 캐시를 바꾸면 검색부터 같은 경로를 사용하세요. Git 저장소나 Unreal 프로젝트 안에 두지 마세요.
- 기본 본문 상한 64 MiB, 명시적 범위 1~256 MiB, 잔여 공간 512 MiB를 적용합니다. 한 번에 pin 한 개만 받습니다. .thumbs 미리보기는 제외하고 선택 패키지의 변형과 재질 원본도 보존합니다. 같은 내용은 한 번만 전송하며 디스크에는 경로별 복사합니다. 전체 팩, 임의 URL, 외부 스크립트, 지원하지 않는 형식은 처리하지 않습니다.
- 일시적 HTTP 오류나 해시 불일치는 최대 3회 시도합니다. 실패 후 같은 fetch 명령을 실행하면 검증된 파일을 재사용합니다. 영수증·정의 오류는 캐시를 임의 수정하지 말고 새 경로에서 비교하세요. 공개 접근이 거부되면 중단합니다. 오류 종료값 1, 인자 오류 또는 후보 메타데이터 전부 실패 2입니다.

## Codex에 설치

[Codex 패키지 가이드](https://developers.openai.com/plugins/build/plugins)의 호환 매니페스트와 로컬 마켓플레이스 형식을 사용합니다. 최초 등록 시 ZIP을 푼 폴더에서 첫 명령을 실행하고, 전역 설치와 업데이트에는 이어지는 두 명령을 사용합니다. 폴더를 이동하거나 지우면 로컬 마켓플레이스 경로가 바뀝니다.

```powershell
codex plugin marketplace add .
codex plugin add simready-library-advisor@simready-local
codex plugin list -m simready-local --json
```

로컬 마켓플레이스는 등록한 폴더를 계속 참조합니다. 개발 중 같은 버전으로 여러 번 빌드했다면 최종 빌드 후 `plugin add`를 다시 실행하고 설치 경로의 플러그인 파일을 ZIP의 `plugins/simready-library-advisor`와 비교하세요. 버전 문자열이 같아도 파일 내용이 다를 수 있습니다.

새 대화에서 `$simready-library-advisor 창고 선반 위에 놓을 골판지 상자 두 개를 비교해 줘. 상업용 후보만 보여 주고 아직 받지 마.`처럼 요청합니다. 후보 선택 후 `앞에서 고른 box_cardboard_a01의 해당 버전만 캐시에 받고 무결성을 확인해 줘.`처럼 이어갑니다. 스킬만 쓰려면 같은 이름의 하위 스킬 폴더 전체를 대상 저장소의 `.agents/skills/`에 복사합니다. 플러그인과 중복 설치할 필요는 없습니다.

## 실행 중인 UE 5.9에서 임포트와 배치

예시 요청은 “열린 Warehouse 프로젝트의 `/Game/Maps/Storage`에 방금 고른 SimReady 상자를 관리형으로 가져와. `ShelfBox01`이라는 ID로 월드 좌표 (125, -75, 40) cm, Yaw 35도, 배율 1.25로 하나 배치하고 저장은 하지 마.”입니다. 검색, 다운로드, 프로젝트 추가, 배치, 레벨 저장은 각각 요청한 범위에서 진행합니다.

**준비** · 로컬 Windows UE 5.9 프로젝트에 Python Editor Script Plugin과 Editor Scripting Utilities가 켜져 있고, 프로젝트 파일에 USDImporter 또는 USDCore가 활성화되어 있어야 합니다. 저장한 적이 있는 `/Game/...` 맵을 열고 퍼시스턴트 레벨을 현재 레벨로 선택합니다. 시뮬레이션·PIE 중에는 편집 요청을 거부합니다. Advisor가 에디터를 재시작하거나 프로젝트 설정을 바꾸지 않습니다.

### 1. 열린 에디터에 한 번 연결

앞에서 설정한 `$skill`, `$cli`, `$pin`을 사용합니다. 대상은 정확한 프로젝트 파일과 맵 패키지 경로로 지정합니다.

```powershell
$project = "D:\Unreal\MyProject\MyProject.uproject"
$level = "/Game/Maps/Storage"
$manage = "$skill/scripts/ue_import.py"
$live = "$skill/scripts/ue_live.py"
python -B $live connect --project $project
```

`connect`는 대상 에디터에서 실행할 명령을 출력합니다. Codex가 기존 에디터 연동 수단으로 대상과 권한을 확인할 수 있으면 `editor_console`을 한 번 실행합니다. 직접 연결할 때는 해당 값인 `py "…/ue_bridge.py"`를 [Output Log의 Cmd 모드](https://dev.epicgames.com/documentation/en-us/unreal-engine/scripting-the-unreal-editor-using-python)에 입력합니다. 이미 연결돼 있다면 상태 확인부터 시작합니다.

```powershell
$state = python -B $live status --project $project | ConvertFrom-Json
if ($LASTEXITCODE -or $state.level -ne $level -or $state.pie -or $state.busy -or !$state.persistent -or !$state.has_map_file) { throw "Check the intended editor and level" }
$editor = $state.editor_cmd
```

### 2. 고정 버전 임포트

검색 결과에서 선택하고 캐시에 검증한 버전을 사용합니다. 별도 캐시는 verify 명령의 동사 앞과 plan 및 import 명령에 같은 `--cache` 경로로 지정합니다.

```powershell
python -B $cli verify $pin
if ($LASTEXITCODE) { throw "Check the cached version" }
python -B $manage plan $pin --project $project
if ($LASTEXITCODE) { throw "Review import plan" }
python -B $live import $pin --project $project --level $level --editor $editor
if ($LASTEXITCODE) { throw "Inspect import result" }
python -B $manage resolve ($pin.Split('@')[0]) --project $project
```

첫 임포트는 별도 UE 프로세스에서 USD 변환과 재로드를 검사합니다. 이어 열린 에디터가 프로젝트·맵·PIE 상태와 기존 파일을 다시 확인하고 새 패키지만 등록한 뒤 메시와 재질, 텍스처 연결을 검사합니다. 경로를 바꾸려면 새 버전의 plan과 import에 같은 `--category`를 전달하세요. 기존 버전 복귀는 `python -B $live select $oldPin --project $project --level $level`로 실행합니다. 기존 액터는 원래 메시를 유지합니다.

### 3. 현재 맵에 하나 배치하고 확인

```powershell
python -B $live place $pin --project $project --level $level --id ShelfBox01 --at 125 -75 40 --yaw 35 --scale 1.25
python -B $live inspect --project $project --level $level --id ShelfBox01
python -B $live disconnect --project $project
```

- 좌표는 **메시 피벗의 월드 위치(cm)** 입니다. Yaw는 도, 배율은 양의 균일 배율입니다. 메시가 여러 개면 resolve 결과에서 `--mesh-index 0`처럼 명시적으로 고릅니다. 표면 스냅과 충돌 회피를 자동으로 수행하지 않습니다.
- 같은 ID로 같은 메시와 변환을 재요청하면 기존 액터를 반환합니다. 다른 위치나 메시라면 기존 액터를 그대로 두고 중단합니다. 중복 검사는 로드된 액터 범위입니다. World Partition의 언로드 셀이나 숨겨진 서브레벨까지 확인하지 않으므로 배치 영역을 로드한 뒤 사용하세요.
- 배치는 Undo 한 번으로 취소할 수 있습니다. **임포트한 패키지는 디스크에 저장되며 레벨은 자동 저장하지 않습니다.** 기존 선택을 유지하고 레벨 전환, 플레이 중단, 에디터 종료를 실행하지 않습니다.
- `disconnect`는 해당 세션의 로컬 콜백만 해제합니다. 작업 중에는 신뢰할 수 있는 프로젝트의 `Saved/SimReadyAdvisor`에 임시 요청·결과와 신규 패키지가 놓입니다. 해당 폴더를 공유하거나 버전 관리하지 마세요. 외부 포트, 원격 Python 실행 서비스, 상시 실행 서버가 필요 없습니다.
- 응답 시간이 초과되면 처리 전인 요청은 취소합니다. 이미 처리를 시작했다면 `status`, `list`, `inspect` 순서로 상태부터 확인합니다. 파일 저장 뒤 등록 단계에서만 실패했다면 동일 pin을 재시도해 등록을 확인합니다. 연결 오류를 우회해 열린 프로젝트에 닫힌 프로젝트용 쓰기 명령을 실행하지 마세요.

## 닫힌 UE 5.9 프로젝트의 자동 분류 임포트

`fetch`로 검증한 단일 루트의 정적 소품에 사용합니다. 파일을 드래그하면 이 관리 절차를 거치지 않습니다. Windows의 **닫힌 UE 5.9 프로젝트**를 지정하세요. 대상 .uproject에 USDImporter 또는 USDCore가 이미 명시적으로 활성화돼 있어야 합니다. 기존 프로젝트 설정, 레벨, 다른 에셋을 수정하지 않습니다.

```powershell
$manage = "$skill/scripts/ue_import.py"
$project = "D:\Unreal\MyProject\MyProject.uproject"
$editor = "C:\Program Files\Epic Games\UE_5.9\Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
python -B $manage plan $pin --project $project
python -B $manage import $pin --project $project --editor $editor
python -B $manage list --project $project
python -B $manage resolve ($pin.Split('@')[0]) --project $project
python -B $manage audit --project $project --editor $editor
```

앞에서 사용한 `$skill`과 `$pin`을 그대로 사용합니다. 사용자 지정 캐시는 동일한 `--cache`를 전달합니다. `plan`으로 대상 경로를 먼저 확인하세요. 공식 분류 트리의 고정 버전 일치 여부와 이름 규칙을 이용합니다. 건설·전자·가구 등 명확한 이름을 우선하며, 판단이 어려우면 `Other`를 사용합니다. 새 버전은 기본적으로 기존 선택 버전의 분류를 이어받습니다. 직접 지정하려면 plan과 import에 같은 `--category Warehouse`를 추가합니다.

```text
MyProject/
├── Content/SimReady/
│   ├── Warehouse/Box_Cardboard_A01_dfb3a88e/V_653d91e18201/StaticMeshes/
│   ├── Construction/<이름_식별자>/V_<커밋>/StaticMeshes/
│   └── Shared/
│       ├── Materials/MI_PreviewTwoSided_<식별자>.uasset
│       └── Textures/T_Normal_<식별자>.uasset
└── SimReady/manifest.json
```

- **공유** 가능한 Texture2D와 USD PreviewSurface 재질 인스턴스는 첫 임포트부터 Shared에 저장합니다. 다음 소품에서 재사용할 때 기존 경로를 옮길 필요가 없습니다. 텍스처의 원본 SHA-256, sRGB, 압축·밉·주소 설정 등을 비교하며 재질은 부모, 스칼라·벡터, 텍스처 연결, 정적 스위치와 기본 속성 오버라이드를 비교합니다. 공유 근거가 부족한 리소스는 버전 폴더의 Materials 또는 Textures에 남깁니다. 다른 프로젝트, 기존 수동 임포트 파일은 병합하지 않습니다.
- **버전**은 배포자/데이터셋/이름과 전체 커밋으로 구분합니다. 같은 pin은 변경 없이 재사용하고 새 pin은 별도 경로에 저장한 뒤 선택합니다. 이전 버전을 다시 쓰려면 `python -B $manage select $oldPin --project $project`를 실행합니다. `resolve`가 반환하는 이후 배치용 메시 경로가 바뀌며 기존 레벨과 참조는 유지됩니다. 이전 버전을 삭제하지 않습니다.
- **저장과 검증**은 별도 명령줄 프로젝트에서 수행합니다. 새 프로세스에서 최종 패키지만 복제해 참조를 확인한 뒤 사용자 프로젝트에 동일한 패키지 경로로 새 파일만 복사합니다. 프로젝트별 manifest.json에 출처, 라이선스, 패키지 ID, 해시, 참조와 선택 버전이 기록됩니다. 소스 제어 시 Content/SimReady와 함께 관리하세요. 관리 파일을 직접 편집하면 해시 검사에서 중단되므로 편집은 별도 폴더에 복제한 뒤 진행합니다. 경로 충돌이나 복사 실패 시 이번 작업으로 생성한 파일만 회수합니다. 강제 종료로 import.lock이 남으면 다른 작업과 부분 저장 여부를 먼저 확인하세요.
- **범위**는 단일 파일로 저장되는 StaticMesh, Texture2D, MaterialInstanceConstant입니다. 디스크에 관리 패키지를 복사할 임시 여유 공간이 필요합니다. 감사는 파일 무결성과 참조 그래프를 확인합니다. MDL 직접 변환, 렌더 품질, 동적 물리, 실제 프로젝트의 커스텀 설정과 쿠킹은 별도 검증 대상입니다. [Epic USD 문서](https://dev.epicgames.com/documentation/unreal-engine/universal-scene-description-in-unreal-engine?application_version=5.9)를 참고하세요.

### 원본 USD 단독 검사

검토한 에셋의 루트가 하나라면 Windows 5.9에서 아래 명령으로 **새 테스트 프로젝트**를 생성할 수 있습니다. 에디터 바이너리의 절대 경로를 지정하세요. 실행 중인 작업의 리소스 여유를 먼저 확인합니다.

```powershell
$editor = "C:\Program Files\Epic Games\UE_5.9\Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
python -B "$skill/scripts/ue_lab.py" $pin --editor $editor
```

기본 캐시 아래 매번 새 SimReadyLab_* 폴더가 생깁니다. 사용자 지정 경로는 같은 환경 변수 또는 `--cache`를 전달합니다. 이 프로젝트에서만 USDImporter 및 Python 에디터 도구를 사용합니다. USD 레이어의 패키지 외부 참조를 검사하고, 에셋만 가져와 source.json, result.json, Content/SimReady를 남깁니다. 별도 프로세스는 보안 격리용 가상 머신이 아닙니다. 신뢰할 수 없는 콘텐츠는 열지 마세요. 화면, PIE, 동적 물리 검증은 별도입니다.

## 라이선스와 개발

이 저장소의 독자적인 도구 소스 코드는 [MIT 라이선스](LICENSE)로 배포됩니다. NVIDIA와 제3자의 공개 인덱스, USD, MDL, 텍스처, 미리보기 등 에셋은 포함하지 않으며, 각 자료와 별도 고지의 기존 라이선스가 적용됩니다. SimReady Central 검색 결과 전체가 CC BY 4.0인 것은 아닙니다. 이 프로젝트는 NVIDIA 또는 Epic의 공식 제품이 아닙니다.

[공개 인덱스](https://github.com/NVIDIA-Omniverse/simready-central)의 패키지별 라이선스가 기준입니다. 이 MVP는 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)과 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)만 후보로 허용합니다. `search --research`는 제외 항목을 조사용으로만 보여 줍니다. CC BY는 제공된 저작자·표시 정보, 출처·라이선스 링크와 변경 사항을 기록합니다. 상표나 제3자 권리 등은 별도 검토합니다. [기존 ZIP 목록](https://docs.omniverse.nvidia.com/usd/latest/usd_content_samples/downloadable_packs.html)과 중앙 검색 등록 여부는 별개입니다.

소스에서 `python -B -m unittest discover -s tests -v`로 오프라인 테스트를, `python -B tools/package.py`로 허용 목록 기반 ZIP 생성을 실행합니다. 설치 ZIP에는 플러그인, 로컬 마켓플레이스 정의, 이 README 및 LICENSE만 포함합니다.

소스 저장소의 `reports/ue59-live.ko.md`에서 열린 에디터 검증 결과와 범위를 확인할 수 있습니다. `tools/validate_ue_live.py`는 검증한 원본 캐시를 사용해 별도의 테스트 에디터를 열고 검색, 임포트, 배치, Undo, 저장 후 재로드 및 시뮬레이션 중 거부를 검사합니다. 테스트가 직접 만든 맵에서만 저장과 레벨 전환을 실행합니다.

```powershell
python -B tools/validate_ue_live.py --editor "C:\Program Files\Epic Games\UE_5.9\Engine\Binaries\Win64\UnrealEditor.exe"
```
