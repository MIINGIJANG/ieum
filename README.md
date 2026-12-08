# 이음 (ieum)

[![Live Demo](https://img.shields.io/badge/Live_Demo-Hugging_Face-FFD21E?style=flat-square&logo=huggingface&logoColor=black)](https://miingi-ieum.hf.space)
[![Tests](https://img.shields.io/github/actions/workflow/status/MIINGIJANG/ieum/test.yml?style=flat-square&label=tests)](https://github.com/MIINGIJANG/ieum/actions/workflows/test.yml)

이음은 청각장애인을 위한 한국수어 안내·번역 서비스예요. 질문하면 안전 규정과 병원 이용 안내 문서에서 근거를 찾아 답하고, 그 답을 3D 아바타가 한국수어로 보여줘요. 한글과 수어를 서로 번역할 수 있고, 응급 상황에는 통화 없이 가장 가까운 응급실과 가는 길을 바로 보여줘요. 브라우저에서 쓰거나 내 컴퓨터에서 직접 실행할 수 있어요.

**자세한 내용은 [프로젝트 개요 문서](docs/overview.md)를 참고하세요.**

## 시작하기

> [!NOTE]
> 설치 없이 바로 써보려면 **[miingi-ieum.hf.space](https://miingi-ieum.hf.space)** 에 접속하세요. 한 번 접속한 기기는 인터넷이 없어도 동작해요.

1. 서버를 실행하세요:

**MacOS (권장):**

`scripts/run/start_local.command` 를 더블클릭하면 서버가 켜지고 브라우저가 열려요.

**직접 실행 (MacOS/Linux/Windows):**

```bash
pip install -r requirements.txt
uvicorn api:app --port 8000
```

2. 브라우저에서 `http://localhost:8000` 을 열고 질문을 입력하거나 카메라 버튼을 눌러 수어로 질문하세요.

`ANTHROPIC_API_KEY` 를 설정하면 Claude 답변 모드로, 없으면 문서 문장을 그대로 뽑아 답해요.

## 문서

엔드포인트, 수어 변환 과정, 3D 아바타, 문서 검색, 환각 방지, 배포 방법은 [docs](docs/) 폴더에 정리돼 있어요. 전체 목록은 [프로젝트 개요](docs/overview.md#문서)에서 볼 수 있어요.

## 버그 제보

문제를 발견하면 [GitHub 이슈](https://github.com/MIINGIJANG/ieum/issues)로 알려주세요. 어떤 화면에서 무엇을 했는지 함께 적어주시면 빨리 고칠 수 있어요.

## 데이터 수집, 사용, 보관

이음은 서비스 개선에 필요한 최소한의 정보만 다뤄요.

### 데이터를 쓰는 방식

동작이 없는 단어와 화면 오류, 첫 로딩 시간을 기록해 수어 동작을 추가하고 오류를 고치는 데 써요. 기록에는 개인 정보가 들어가지 않아요.

### 개인정보 보호

카메라로 한 수어 영상은 기기 안에서만 처리되고 밖으로 나가지 않아요. SOS 기능에서 쓰는 위치는 응급실을 찾는 데만 쓰고 저장하지 않아요. 자세한 기준은 [SOS 문서](docs/sos.md)와 [카메라 수어 입력 문서](docs/sign_input.md)에 있어요.

## 소개

청각장애인을 위한 한국수어 안내·번역 서비스. 규정 문서에 근거한 답변을 3D 아바타가 수어로 보여주고, 한글 ⇄ 수어 번역과 통화 없는 SOS를 제공해요. 영남대학교 컴퓨터공학과 팀 프로젝트.

- 서비스: [miingi-ieum.hf.space](https://miingi-ieum.hf.space)
- 라이선스: 코드는 [MIT](LICENSE), 함께 들어 있는 외부 자료는 각자의 조건을 따라요 ([자세히](docs/overview.md#라이선스))
