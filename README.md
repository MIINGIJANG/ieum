# 이음 (ieum)

[![Live Demo](https://img.shields.io/badge/Live_Demo-Hugging_Face-FFD21E?style=flat-square&logo=huggingface&logoColor=black)](https://miingi-ieum.hf.space)
[![Tests](https://img.shields.io/github/actions/workflow/status/MIINGIJANG/ieum/test.yml?style=flat-square&label=tests)](https://github.com/MIINGIJANG/ieum/actions/workflows/test.yml)

이음은 청각장애인을 위한 한국수어 안내·번역 웹 서비스예요. 질문하면 안전 규정과 병원 이용 안내 문서에서 근거를 찾아 답하고, 그 답을 3D 아바타가 한국수어로 보여줘요. 한글과 수어를 서로 번역하고, 응급 상황에는 통화 없이 가장 가까운 응급실과 가는 길을 바로 확인할 수 있어요.

**자세한 내용은 [프로젝트 개요 문서](docs/overview.md)를 참고하세요.**

<img src="docs/assets/demo-iphone.webp" width="320">

## 최신 개발 기록 (2026-12-03)

채팅 답변의 근거에 병원 이용 안내 문서 4개를 연결하고, 수어를 한글로 옮기는 카메라 번역 화면을 다듬었어요. 카메라가 코처럼 손이 아닌 것을 손으로 잡던 문제와 휴대폰에서 번역 화면이 맨 위로 튕기던 문제도 고쳤어요.

## 시작하기

> [!NOTE]
> 설치 없이 바로 써보려면 [miingi-ieum.hf.space](https://miingi-ieum.hf.space)에 접속하세요. 직접 실행하려면 Python 3.11 이상이 필요해요.

1. 서버를 실행하세요:

**MacOS (권장):**

```bash
open scripts/run/start_local.command
```

**직접 실행:**

```bash
pip install -r requirements.txt
uvicorn api:app --port 8000
```

2. 브라우저에서 `http://localhost:8000` 을 열고 질문을 입력하거나 **카메라** 버튼을 눌러 수어로 질문하세요.

Claude 답변 모드를 쓰는 방법은 [빠른 시작](docs/overview.md#빠른-시작)을 참고하세요.

## 문서

엔드포인트, 수어 변환, 3D 아바타, 문서 검색, 배포 방법은 [docs](docs/) 폴더에 정리돼 있어요. 전체 문서 목록과 폴더 구조는 [프로젝트 개요](docs/overview.md)에서 볼 수 있어요.

## 버그 제보

문제를 발견하면 [GitHub 이슈](https://github.com/MIINGIJANG/ieum/issues)로 알려주세요. 어떤 화면에서 무엇을 했는지와 사용한 기기를 함께 적어주시면 빨리 고칠 수 있어요.

## 데이터 수집, 사용, 보관

이음은 서비스에 필요한 최소한의 정보만 다뤄요.

### 데이터를 쓰는 방식

동작이 없는 단어, 화면 오류, 첫 로딩 시간을 기록해 수어 동작을 추가하고 오류를 고치는 데만 써요.

### 개인정보 보호

카메라로 한 수어 영상은 기기 안에서만 처리되고 밖으로 나가지 않아요. 기록에는 개인 정보가 들어가지 않고, SOS 기능에서 쓰는 위치는 저장하지 않아요. 응급실을 찾거나 가는 길을 보여줄 때만 공공데이터·지도 서비스에 접속해요.

## 수어 검수 상태

팀원이 한국수어를 사용하는 농인을 직접 만나 피드백을 받았고, 저희가 만든 수어와 실제로 쓰는 수어의 차이를 줄이는 데 반영했어요.

다만 모든 동작을 검수받은 것은 아니에요. 일부 교체 동작은 아직 뜻 확인이 끝나지 않았어요. 자세한 내용은 [동작 데이터 문서](docs/motion_data.md)에 있어요.

## 소개

청각장애인을 위한 한국수어 안내·번역 서비스. Python, FastAPI, React, Three.js로 만들었어요.

- 문서: [프로젝트 개요](docs/overview.md)
- 개발: 영남대학교 컴퓨터공학과 팀 프로젝트 (min030415y11@icloud.com)
