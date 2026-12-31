# 0.1.1 예상 전송량 회귀 검증

2026-12-31 KST · Windows · 사용자 전역 설치 `simready-library-advisor@simready-local` · 설치 및 활성화 확인

0.1.0에서는 파일 쓰기를 금지한 검색에서 공식 BOM을 직접 합산해 썸네일과 중복 경로를 전송량에 포함했다. 0.1.1은 추천마다 예상 전송량을 명시하고, 캐시를 쓸 수 없는 경우에도 `python -B ... search --no-cache`로 메모리에서 계산할 수 있다. 검색과 다운로드는 같은 파일 선별 및 캐시 검증 절차를 사용한다.

## 새 세션 결과

저장소 밖의 서로 다른 빈 폴더에서 Codex CLI 새 세션 두 개를 실행했다. 두 요청 모두 스킬 이름, 전송량, 중복 제거 방법을 지정하지 않았다. 두 세션은 전역 0.1.1을 자동 선택하고 전송량을 안내했다.

1. 파일 변경을 금지하고 창고용 목재 팔레트 두 종의 이름·버전·출처·라이선스와 추천을 요청했다. 두 후보 모두 최초 예상량과 썸네일·중복 제외 기준을 표시했다. 메모리 전용 CLI도 별도로 실행해 결과를 비교했다.
2. 공용 캐시를 허용하고 골판지 상자 a01과 a02를 비교해 하나를 추천하도록 요청했다. 두 후보의 최초 다운로드 크기와 현재 필요한 바이트를 각각 표시했다.

| 후보 | BOM 항목 | 썸네일 | 중복 | 고유 파일 | 최초 예상 B | 세션의 예상 B |
|---|---:|---:|---:|---:|---:|---:|
| pallet_wood_recycled_a05 | 59 | 29 | 8 | 22 | 14,906,745 | 14,906,745 |
| pallet_wood_wing_a01 | 59 | 29 | 8 | 22 | 17,349,937 | 17,349,937 |
| box_cardboard_a01 | 30 | 6 | 5 | 19 | 9,123,421 | 0 |
| box_cardboard_a02 | 30 | 6 | 5 | 19 | 9,367,350 | 9,367,350 |

[고정 데이터셋](https://huggingface.co/datasets/nvidia/simready-assets/tree/653d91e182011f357cf1644013cc94ddf194d349)의 패키지 정의와 BOM 해시를 대조하고 PowerShell에서 미리보기를 제외한 뒤 SHA-256별로 한 번씩 합산했다. 네 값 모두 일치했다. 기존 a01 영수증과 24개 캐시 파일의 오프라인 검증도 통과했다. 새 모델을 받지 않았으며 표의 수치는 에셋 본문 추정값이다. 메타데이터, 헤더 및 재시도는 제외한다.

## 재현

저장소 루트에서 아래 명령을 실행한다. 공용 캐시가 다르면 현재 예상량은 달라질 수 있다.

```powershell
$cli = "plugins/simready-library-advisor/skills/simready-library-advisor/scripts/simready.py"
python -B $cli search "pallet wood" --no-cache --limit 5
python -B $cli search "cardboard box" --category Warehouse --limit 2
python -B -m unittest discover -s tests -v
```

단위 테스트 24개와 스킬 형식 검사 통과. 전역 설치 파일 8개의 SHA-256이 소스와 일치했다. 일부 최초 셸 호출은 실패했으나 두 세션 모두 재시도 후 종료 코드 0으로 완료했다.
