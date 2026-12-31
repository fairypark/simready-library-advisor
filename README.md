# SimReady Library Advisor 0.1.1

NVIDIA SimReady Central의 공개 목록에서 소품과 환경을 찾고, 선택한 USD 패키지를 여러 프로젝트가 같은 디스크에서 재사용하는 Codex 플러그인과 독립 CLI입니다. 검색과 캐시는 Python 3.12 표준 라이브러리로 실행합니다. 로그인, 유료 API, MCP 등록, Unreal 설치는 필요하지 않습니다. 실제 임포트 실험은 Windows UE 5.9용입니다.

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

[Codex 패키지 가이드](https://developers.openai.com/plugins/build/plugins)의 호환 매니페스트와 로컬 마켓플레이스 형식을 사용합니다. 아래 명령은 설치를 원할 때만 실행합니다. 폴더를 이동하거나 지우면 로컬 마켓플레이스 경로가 바뀝니다.

```powershell
codex plugin marketplace add .
codex plugin add simready-library-advisor@simready-local
codex plugin list -m simready-local --json
```

새 대화에서 `$simready-library-advisor 창고 선반 위에 놓을 골판지 상자 두 개를 비교해 줘. 상업용 후보만 보여 주고 아직 받지 마.`처럼 요청합니다. 후보 선택 후 `앞에서 고른 box_cardboard_a01의 해당 버전만 캐시에 받고 무결성을 확인해 줘.`처럼 이어갑니다. 스킬만 쓰려면 같은 이름의 하위 스킬 폴더 전체를 대상 저장소의 `.agents/skills/`에 복사합니다. 플러그인과 중복 설치할 필요는 없습니다.

## Unreal Engine

`fetch`는 Unreal 프로젝트를 수정하지 않습니다. 승인된 프로젝트의 기존 USD 연동이나 Content Browser에서 `roots`의 파일을 새 `Content/SimReady/<고유 이름>` 경로로 가져옵니다. 대상 버전과 플러그인 상태를 확인하고 기존 에셋과 레벨은 덮어쓰지 않습니다. MDL 원본이 있어도 실제 변환은 선택한 렌더 컨텍스트에 따라 다릅니다. [Epic USD 문서](https://dev.epicgames.com/documentation/unreal-engine/universal-scene-description-in-unreal-engine?application_version=5.9)를 참고하세요.

검토한 에셋의 루트가 하나라면 Windows 5.9에서 아래 명령으로 **새 테스트 프로젝트**를 생성할 수 있습니다. 에디터 바이너리의 절대 경로를 지정하세요. 실행 중인 작업의 리소스 여유를 먼저 확인합니다.

```powershell
$editor = "C:\Program Files\Epic Games\UE_5.9\Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
python -B "$skill/scripts/ue_lab.py" $pin --editor $editor
```

기본 캐시 아래 매번 새 SimReadyLab_* 폴더가 생깁니다. 사용자 지정 경로는 같은 환경 변수 또는 `--cache`를 전달합니다. 이 프로젝트에서만 USDImporter 및 Python 에디터 도구를 사용합니다. USD 레이어의 패키지 외부 참조를 검사하고, 에셋만 가져와 source.json, result.json, Content/SimReady를 남깁니다. 별도 프로세스는 보안 격리용 가상 머신이 아닙니다. 신뢰할 수 없는 콘텐츠는 열지 마세요. 화면, PIE, 동적 물리 검증은 별도입니다.

## 라이선스와 개발

이 저장소의 독자적인 도구 소스 코드는 [MIT 라이선스](LICENSE)로 배포됩니다. NVIDIA와 제3자의 공개 인덱스, USD, MDL, 텍스처, 미리보기 등 에셋은 포함하지 않으며, 각 자료와 별도 고지의 기존 라이선스가 적용됩니다. SimReady Central 검색 결과 전체가 CC BY 4.0인 것은 아닙니다. 이 프로젝트는 NVIDIA 또는 Epic의 공식 제품이 아닙니다.

[공개 인덱스](https://github.com/NVIDIA-Omniverse/simready-central)의 패키지별 라이선스가 기준입니다. 이 MVP는 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)과 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)만 후보로 허용합니다. `search --research`는 제외 항목을 조사용으로만 보여 줍니다. CC BY는 제공된 저작자·표시 정보, 출처·라이선스 링크와 변경 사항을 기록합니다. 상표나 제3자 권리 등은 별도 검토합니다. [기존 ZIP 목록](https://docs.omniverse.nvidia.com/usd/latest/usd_content_samples/downloadable_packs.html)과 중앙 검색 등록 여부는 별개입니다.

소스에서 `python -B -m unittest discover -s tests -v`로 오프라인 테스트를, `python -B tools/package.py`로 허용 목록 기반 ZIP 생성을 실행합니다. 소스의 `reports/verification.ko.md`에 실측값과 제약을 기록했습니다. 설치 ZIP에는 실행에 필요한 파일, 이 README 및 LICENSE만 포함합니다.
