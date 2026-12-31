# SimReady Library Advisor 0.1.0 검증 보고서

2026-12-31 KST · Windows · Python 3.12.10 · codex-cli 0.177.3 · UE 5.9.0 CL 61469031

**결론**  창고 소품을 찾아 버전을 고정하고 하나만 받아 UE에서 정적 소품으로 변환하는 경로를 검증했다. 선택한 상자의 원본 파일 24개를 다시 받을 때 전송량은 0이었다. 동적 물리와 최종 화면 품질은 판단을 보류한다.

[설치와 명령](../README.md) · [상자 영수증](box-receipt.json) · [UE 원시 결과](ue59-result.json) · [로컬 ZIP](../dist/simready-library-advisor-0.1.0.zip)

## 사용할 때의 판단

창고 선반에 놓을 골판지 상자를 가정했다. 두 후보는 같은 Industrial/Warehouse/Containers 분류이고 NVIDIA 배포, CC-BY-4.0이다. 두 번째 후보는 메타데이터만 조회했다. 아래 용량은 BOM 계산값이다.

| 후보 | 패키지 버전 | 본문 합계 B | 중복 제외 B | 선택 근거 |
|---|---|---:|---:|---|
| [box_cardboard_a01](https://huggingface.co/datasets/nvidia/simready-assets/resolve/653d91e182011f357cf1644013cc94ddf194d349/box_cardboard_a01/com.nvidia.simready.packaging.json) | 2026.10.08_223649139513 | 18,048,644 | 9,123,421 | 전송량이 더 작아 임포트 검증용으로 선택 |
| [box_cardboard_a02](https://huggingface.co/datasets/nvidia/simready-assets/resolve/653d91e182011f357cf1644013cc94ddf194d349/box_cardboard_a02/com.nvidia.simready.packaging.json) | 2026.10.09_200332601091 | 18,524,537 | 9,367,350 | 대안으로 보류. 외형·크기·UE 호환성 미확인 |

두 후보의 데이터셋 커밋은 `653d91e182011f357cf1644013cc94ddf194d349`다. 검색 결과의 thumbnail은 고정 URL이다. 미리보기 이미지는 받아 보지 않았으며 시각적 우열은 평가하지 않았다. a01을 배치할 때는 실측한 폭 약 70cm, 깊이 52cm, 높이 51cm와 선반 내부 여유를 비교한다.

## 조회 범위와 출처

- [NVIDIA 공식 안내](https://docs.omniverse.nvidia.com/simready/latest/simready-central.html)와 [공개 읽기 전용 목록](https://github.com/NVIDIA-Omniverse/simready-central/tree/072f4dcd7fd66598b41428f5b6859e864c3a1b81)을 확인했다. GitHub Trees와 raw의 동일 커밋으로 submissions 목록 36개를 발견했다. 기본 nvidia/simready-assets에서 고정 URL 2,748개를 인식했다. 전체 에셋 본문이나 전체 라이선스를 조사한 수치가 아니다.
- `search "cardboard box" --category Warehouse --limit 2`는 새 캐시에서 36건 일치, 2건 상세 조회, 요청 7회, 683,180 B, 1.343초였다. 설치본의 동일 검색은 캐시에서 0.020초였다. 이름과 등록 카테고리 검색은 로컬 대조이며 카테고리 트리는 이 스냅샷에서 nvidia에만 있었다.
- [공개 Space](https://huggingface.co/spaces/nvidia/simready-central)의 [OpenAPI](https://nvidia-simready-central.hf.space/openapi.json) 및 GET /search에서 인증 없이 description, limit, return_metadata를 확인했다. 설치본의 `cardboard box` 의미 검색은 상위 32건 중 정확한 데이터셋·이름·커밋 17건이 맞았다. 1순위는 warehouse_cardboardBox_sealed_b01, 응답 본문 6,170 B, 0.797초였다. `blue plastic box`도 14건이 일치했다. file_name과 search_path 탐색 예시는 빈 목록이라 이 필터에 의존하지 않는다. 이미지·의존 그래프·Space 다운로드·하이브리드 API, 한국어 검색 정확도는 미검증이다.
- UCLA-VAIL/UrbanVerse-SimReady-Validated에서 parcels 4건 일치 및 1건의 CC-BY-4.0을 확인했다. LG 식기세척기에서 소문자 cc-by-4.0 표기를 확인하고 원문을 보존하며 대소문자만 정규화했다. Style3D-AI/Style3D_Household의 armchair_0007은 CC-BY-NC-2.0으로 조사 모드에서만 노출되고 기본 검색 0건, fetch 종료 1이었다. 이들 모델은 받지 않았다. 미확인 조건은 합성 테스트로 검증했다.
- [PyPI simready-search](https://pypi.org/project/simready-search/)의 조회 버전은 2026.10.0이다. 홈페이지로 NVIDIA를 표시하며 requests>=2.33.0, boto3>=1.40.46, urllib3>=2.8.0,<3을 선언한다. 서비스 인증 경로가 있는 패키지이며 이번 공개 경로에 필요하지 않아 설치·실행하지 않았다. 원격 예제 코드도 실행하지 않았다.
- [기존 ZIP 팩](https://docs.omniverse.nvidia.com/usd/latest/usd_content_samples/downloadable_packs.html)의 Warehouse 01 13.9GB, Warehouse 02 20.5GB는 문서 표기다. Central과 이름이 비슷해도 일대일 대응과 수록 에셋 동일성은 확인하지 않았다. ZIP 다운로드나 절감률 추산은 하지 않았다.

## 전송과 검증

[선택한 BOM](https://huggingface.co/datasets/nvidia/simready-assets/resolve/653d91e182011f357cf1644013cc94ddf194d349/box_cardboard_a01/.metadata/com.nvidia.simready.packaging.bom.json)의 30개 항목 중 미리보기 6개를 제외했다. 루트 1개, 추가 USD 레이어 14개, MDL 3개, PNG 6개를 원래 상대 경로에 복원했다. 동일 내용 5개는 로컬 복사했다. MB와 MiB 혼동을 피하기 위해 바이트로 표시했다.

| 실측 단계 | 초 | HTTP 요청 | 응답 본문 B | 세부 결과 |
|---|---:|---:|---:|---|
| 검색 뒤 첫 fetch | 12.563 | 21 | 9,142,175 | 고유 파일 19개 9,123,421 B + roots 및 라이선스 18,754 B |
| 같은 pin 재실행 | 0.015 | 0 | 0 | 24개 해시 일치 |
| 오프라인 verify | 0.031 | 0 | 0 | 영수증과 파일 검증 통과 |
| ZIP 설치본 fetch | 0.015 | 0 | 0 | 24개 모두 재사용 |

응답 본문과 요청은 CLI 계측값이다. TLS·헤더·리디렉션 내부 통신이나 인터프리터 시작 시간은 제외한다. 첫 fetch는 탐색 과정에서 메타데이터가 준비된 상태였다. 검색 실측은 별도 새 캐시로 진행했다. 캐시 SSD는 C 드라이브 NVMe, 최초 파일 저장 직전 여유 123,603,607,552 B였다. 실제 전송 재시도는 0회였고 일시 오류와 체크섬 오류 재시도는 모의 응답으로 시험했다.

패키지 정의 안의 BOM 해시와 각 파일의 SHA-256을 검증한다. 신뢰의 출발점은 공개 목록과 HTTPS 고정 커밋이다. publisher의 암호학적 서명이나 package_hash 자체를 재구성해 확인하지 않았다. 별도 root_usds.json과 LICENSE.txt는 같은 커밋에서 받았다. 영수증은 로컬 변경 탐지용이며 사용자가 쓰기 가능한 캐시 전체의 악의적 위조를 방어하지 않는다.

**표시 기록 예시**  box_cardboard_a01 · NVIDIA 배포, 개별 저작자 미기재 · [고정 원본](https://huggingface.co/datasets/nvidia/simready-assets/tree/653d91e182011f357cf1644013cc94ddf194d349/box_cardboard_a01) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · 원본 본문 변경 없음, UE 5.9용 StaticMesh와 PreviewSurface 재질·텍스처로 변환. 배포 시 제공된 고지·저작자·변경 이력도 유지한다. [원본 LICENSE.txt](https://huggingface.co/datasets/nvidia/simready-assets/resolve/653d91e182011f357cf1644013cc94ddf194d349/box_cardboard_a01/.metadata/LICENSE.txt)를 캐시에 보관했다. 라이선스 필터만으로 상표·기타 권리까지 승인되는 것은 아니다.

## UE 5.9 실험

기존 에디터가 실행 중이어서 해당 프로세스에 연결하지 않았다. 별도 신규 프로젝트에서 PythonScriptPlugin과 USDImporter를 사용해 저우선순위, NullRHI, 무인 commandlet으로 실행했다. [Epic의 USD 임포트 경로](https://dev.epicgames.com/documentation/unreal-engine/universal-scene-description-in-unreal-engine?application_version=5.9)와 설치 엔진의 USDStageAssetImportFactory 소스를 확인했다. 에디터용 도구나 Content Browser UI 플러그인은 생성하지 않았다. 임포트 결과만 새 프로젝트의 Content/SimReady에 저장했다.

| 검사 | 원본 | UE 결과와 판단 |
|---|---|---|
| 참조 | 15층, 참조 에셋 4개, 미해결 0 | 외부 경로 검사 통과. MDL 내부 모듈 전체의 컴파일은 미검증 |
| 형상 | USD Mesh 1개, Z-up, 1단위 100cm | StaticMesh 1개, LOD0 정점 422개 |
| 전체 크기 | 약 69.94352 × 52.11518 × 50.99271 cm | UE half extent를 2배 한 69.94352 × 52.11518 × 50.99272 cm |
| 피벗 | 루트 이동 0, 경계 최저 Z 0 | 로컬 바운드 중심 (0, 0.00011, 25.49636)cm. 바닥 중앙에 일치하는 것으로 추론. 액터 배치·회전 미시험 |
| 셰이딩 | UsdPreviewSurface와 mdl:OmniPBR | USDCore의 UsdPreviewSurface, UsdPreviewSurfaceTwoSided 부모 2종. 메시 슬롯은 TwoSided. MDL 직접 변환 미시험 |
| 텍스처 | Albedo, Normal, ORM | Texture2D 3개. 두 인스턴스 모두 세 텍스처 참조. ORM이 각 2회 연결됨. 색·채널의 렌더 일치 미검증 |
| 물리 | RigidBodyAPI, MassAPI, CollisionAPI 각 1개, 질량 원시값 0.9999663 | CTF_USE_COMPLEX_AS_SIMPLE. box·convex·sphere·sphyl 각 0개. 액터를 가져오지 않아 질량 전달과 움직이는 강체 충돌은 입증되지 않음 |

저장된 .uasset 6개 합계 9,760,756 B. 소스와 설치본의 result.json SHA-256은 모두 `5f955b22771691caeedb5ccfb07fc17291019970240944fcf71e5ab50bc06925`다. 설치본의 엔진 임포트 로그는 0.194초, 최종 요약 오류 0·경고 0이었다. 시작 시 UnrealUSDWrapper 지연 로드 안내가 있었다. 이 시간은 엔진 시작·종료를 포함하지 않는다. 초기 실행에서 역슬래시 이스케이프, UE Vector 인덱싱, commandlet의 StaticMeshEditorSubsystem 부재를 확인해 경로 표기와 BodySetup 검사로 수정했다.

재현하려면 README의 캐시 명령 후 ue_lab.py를 실행한다. 마지막 실험은 `%LOCALAPPDATA%\SimReadyAdvisor\SimReadyLab_<temporary-id>\SimReadyLab.uproject`에 남겼다. 원본 캐시·프로젝트·개인 로그는 소스와 ZIP에 포함하지 않았다.

## 설치 결과와 다음 단계

Fab Library Advisor의 소스 및 설치본에서 .agents/plugins/marketplace.json, .codex-plugin/plugin.json, skills와 배포 구조만 참고했다. Fab, Unreal Editor Skills, Handbook의 파일 변경은 없다. [Codex 지원 형식](https://developers.openai.com/plugins/build/plugins)에 맞춰 별도 마켓플레이스를 만들었다.

- 단위 테스트 19개와 skill-creator의 quick_validate 통과. ZIP 10개 파일의 목록과 로컬 자격 증명 검사 패턴을 확인했다. ZIP 20,348 B, SHA-256 `03fe94a4e975c19eac890040b9aee7bbb7c832315864b43325f339da4ee83857`.
- ZIP을 풀고 격리 CODEX_HOME에서 marketplace add, plugin add, plugin list를 실행해 0.1.0 installed와 enabled를 확인했다. 설치 경로에서 실제 검색·캐시·라이선스 거절·UE 검증을 실행했다. 임시 설치와 중간 프로젝트는 정리했다. 전역 설치, GitHub 공개, MCP 등록, 새 대화의 자연어 자동 호출 검증은 하지 않았다.
- 다음 검증은 ① 새 세션에서 한국어 추천·선택 흐름 평가 ② PreviewSurface 화면 비교와 MDL 전용 샘플 검증 ③ 단순 충돌·질량·PIE 낙하 실험 ④ 여러 루트 및 대형 환경의 의존성 정책 확장 순이다. UE 드래그 UI는 후속 단계에 둔다.


## 공개 릴리즈 패키지

검증 당시의 10개 파일 ZIP 기록은 위에 보존했다. MIT 코드 라이선스와 README의 에셋 라이선스 구분을 추가한 공개 v0.1.0 ZIP은 21,272 B, 11개 파일이며 SHA-256은 `825cb60675dbd3aeb4ed045587bc307f53053d78ca9bdf75f08fd5530d682ed6`이다. 원본 USD/MDL/텍스처, 다운로드 캐시, 생성된 Unreal 에셋은 포함하지 않는다. 단위 테스트 19개를 다시 통과했다.
