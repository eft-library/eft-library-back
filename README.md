# 타르코프 도서관 · Backend

[타르코프 도서관](https://eftlibrary.com)의 API 서버입니다. **FastAPI**를 사용해 게임 정보와 사용자 데이터를 조회·저장하고, 실시간 지도·파티·채팅·알림을 웹과 데스크톱 프로그램에 전달합니다.

게임 데이터를 주기적으로 수집하는 일은 Airflow가 담당합니다. 백엔드는 수집된 PostgreSQL 데이터를 서비스에 맞게 조회하고, 사용자 요청과 실시간 연결을 처리합니다.

## 전체 서비스에서 맡은 역할

<img width="1344" height="1178" alt="261029_detail_arch" src="https://github.com/user-attachments/assets/b995e80f-8827-49a1-9d35-13d3db581014" />

```mermaid
flowchart LR
    Browser[웹 브라우저] -->|HTTPS / WSS| Proxy[Nginx Proxy Manager]
    Proxy --> Front[Next.js · React]
    Proxy --> API[FastAPI]
    Desktop[WPF 데스크톱] -->|HTTPS| Proxy
    API --> DB[(PostgreSQL)]
    API <-->|최신 상태 · Pub/Sub| Redis[(Redis)]
    API -->|이미지 업로드| ObjectStorage[RustFS / S3]
    API -->|접근 기록 · 알림 이벤트| Kafka[Kafka]
    Kafka --> Consumer[Python Consumers]
    Consumer --> DB
    Consumer -->|사용자 알림| Redis
```

## 제공하는 기능

| 영역          | 하는 일                                                          | 주요 코드                                                                                         |
| ------------- | ---------------------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| 게임 정보     | 아이템·퀘스트·보스·지도·은신처·상인 관련 데이터 조회             | `api/item`, `api/quest`, `api/boss`, `api/map`, `api/hideout`                                     |
| 가격          | PVP·PVE·시즌 가격과 지난 시즌 조회                               | `api/price`                                                                                       |
| 사용자 데이터 | 사용자 정보·진행도·로드맵 등 저장 및 조회                        | `api/user`, `api/progress`, `api/roadmap`                                                         |
| 커뮤니티      | 게시글·댓글·반응·이미지 업로드                                   | `api/community`, `api/comment`                                                                    |
| 실시간 지도   | 지도 층·지점·경로 등 지도 데이터 조회                            | `api/live_map`                                                                                    |
| 파티          | 방·멤버·마커 관리, 위치·핑·접속 상태 공유                        | `api/live_map/party`                                                                           |
| 채팅          | 메시지·접속자·초대·차단·신고·제재 관리                           | `api/live_map/chat`                                                                            |
| 내 위치 찾기  | 데스크톱 위치·레이드 상태 수신, 버전·맵 별칭·경로 보고·분석 이력 | `api/where_am_i`                                                                                  |
| 콘텐츠·운영   | 홈·검색·스토리·배틀패스·프레스티지·배포 공지 등                  | `api/home`, `api/search`, `api/story`, `api/battle_pass`, `api/prestige`, `api/deployment_notice` |

등록된 API 목록은 [api/router.py](api/router.py)와 실행 중인 서버의 `/docs`에서 확인합니다. 일부 내부 경로는 Swagger에 표시하지 않습니다.

## 실행 환경과 설정

주요 패키지는 FastAPI·Uvicorn, SQLAlchemy·psycopg2-binary, Redis, confluent-kafka, python-dotenv, requests·httpx입니다. 커뮤니티 이미지 처리에는 MinIO S3 SDK·Pillow, 식별자·문자열 처리에는 nanoid·python-slugify 등을 사용합니다.

현재 저장소에는 의존성 버전을 고정한 requirements 또는 lock 파일이 없습니다. 아래는 개발 환경 구성 예시이며 운영 환경과 동일한 버전을 보장하지 않습니다.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install 'fastapi[all]' sqlalchemy psycopg2-binary python-dotenv \
  redis confluent-kafka requests httpx pytz tzdata minio pillow nanoid python-slugify setuptools
```

개발 및 배포 환경의 연결·인증 설정은 별도로 관리합니다. DB 스키마와 PostgreSQL·Redis·Kafka·이미지 저장소를 준비합니다.

설정 후 개발 서버를 실행합니다.

```bash
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

- API 문서: `http://127.0.0.1:8000/docs`
- OpenAPI: `http://127.0.0.1:8000/openapi.json`
- 상태 확인: `http://127.0.0.1:8000/health`

## 코드 위치

- [API 라우터](api/router.py)
- [PostgreSQL 스키마](platform_db.sql)와 [마이그레이션](sql/migrations)
- [테스트](tests)

[개발 기록 · Velog](https://velog.io/@poeynus/series/%EB%B0%B1%EC%97%94%EB%93%9C-%EA%B0%9C%EB%B0%9C)
