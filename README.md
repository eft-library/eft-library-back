# 타르코프 도서관 · Backend

**갱신일: 2026.10.20**

[타르코프 도서관](https://eftlibrary.com)의 API 서버입니다. **FastAPI**를 사용해 게임 정보와 사용자 데이터를 조회·저장하고, 실시간 지도·파티·채팅·알림을 웹과 데스크톱 프로그램에 전달합니다.

게임 데이터를 주기적으로 수집하는 일은 Airflow가 담당합니다. 백엔드는 수집된 PostgreSQL 데이터를 서비스에 맞게 조회하고, 사용자 요청과 실시간 연결을 처리합니다.

## 전체 서비스에서 맡은 역할

<img width="1344" height="1178" alt="261029_detail_arch" src="https://github.com/user-attachments/assets/b995e80f-8827-49a1-9d35-13d3db581014" />

Cloudflare는 **DNS Only**로 사용합니다. 도메인 해석 이후 HTTPS·WSS 트래픽은 원본 서버의 Nginx Proxy Manager로 직접 연결됩니다. 웹 화면은 Next.js·React가 제공하며, 동적 데이터와 WebSocket 연결은 이 백엔드에서 처리합니다.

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

DNS 조회는 위 요청 흐름에서 생략했습니다. 접근 기록·알림 consumer는 별도 Kafka 프로젝트에서 실행합니다.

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

## Airflow와 데이터가 연결되는 방식

```mermaid
flowchart LR
    External[외부 게임 데이터] --> Airflow[Airflow V3 수집 작업]
    Airflow --> DB[(PostgreSQL)]
    DB --> API[백엔드 조회 API]
    API --> JSON[Airflow 화면용 JSON 생성]
    DB --> JSON
    JSON --> Static[Next.js public/static]
    Static --> Web[웹 화면]
    API -->|사용자별 · 동적 요청| Web
```

Airflow는 게임 정보를 갱신하고, 백엔드 API 또는 DB에서 읽은 데이터로 화면용 JSON을 생성합니다. 출력 경로는 Airflow 환경의 `/opt/airflow/next-public`입니다. 이 파일을 웹에서 제공하려면 프런트엔드의 public 경로와 연결되어 있어야 합니다. 이미지·업로드 저장소인 RustFS와는 역할이 다릅니다.

시즌 가격은 수집·검증·DB 커밋 이후 정적 JSON을 생성합니다. 현재 시즌 외의 가격은 백엔드에서 시즌을 선택해 조회할 수 있습니다.

## WebSocket과 Redis

위치·알림, 파티, 채팅은 각각 별도 소켓을 사용합니다. 아래 `{API_PREFIX}`는 환경 변수 값이며, 예를 들어 `/api`로 설정합니다.

| 연결           | 경로                                                | 인증·초기 상태                                                   |
| -------------- | --------------------------------------------------- | ---------------------------------------------------------------- |
| 개인 위치·알림 | `/ws?token=…`                                       | Google 토큰 검증 후 연결, 대기 알림과 최신 위치·레이드 상태 복원 |
| 파티           | `{API_PREFIX}/live-map/v3/party/rooms/{room_id}/ws` | 첫 auth 메시지와 방 접근 권한 확인, Redis 구독 후 snapshot 전달  |
| 채팅           | `{API_PREFIX}/live-map/v3/chat/ws`                  | 첫 auth 또는 guest 메시지 처리, Redis 구독 후 snapshot 전달      |

루트의 `/ws`에는 `API_PREFIX`가 붙지 않습니다. 외부에서는 WSS를 사용하며 Reverse Proxy가 WebSocket Upgrade를 전달하도록 설정합니다.

```mermaid
sequenceDiagram
    participant Desktop as WPF 데스크톱
    participant API as FastAPI
    participant Redis as Redis
    participant Web as 웹 지도
    Web->>API: /ws 연결 · 토큰 검증
    API->>Redis: 개인 채널 구독 · 구독 완료 확인
    API->>Redis: 최신 위치·레이드 상태 읽기
    API->>Web: init · 캐시 상태 · ready
    Desktop->>API: HTTP로 위치·레이드 상태 전송
    API->>Redis: 최신 상태 저장 + 이벤트 발행
    Redis-->>API: 구독 이벤트 전달
    API-->>Web: WebSocket으로 지도 갱신
```

최신 위치는 Redis에 TTL 60초로 보관합니다. 위치 소켓은 탭별로 독립 구독을 가지며, Redis 재연결 후 최신 상태를 다시 읽습니다. 이 과정은 전체 이벤트 이력 재생이 아닙니다. 브라우저 소켓 자체가 끊어지면 클라이언트가 재접속하고 인증·초기 동기화를 다시 수행합니다.

파티·채팅의 영속 데이터는 PostgreSQL에, 접속 상태와 실시간 위치·핑 등 일시 상태는 Redis에 저장합니다. 사용자 알림은 Kafka consumer가 DB 저장 후 Redis에 발행하며, 지도 실시간 이벤트 경로와 구분합니다.

## DB 구조와 개발 규칙

현재 스키마의 기준은 **[platform_db.sql](platform_db.sql)**입니다. 아이템·퀘스트·지도 등의 관계를 정규화한 구조를 사용합니다.

- 신규 DB 접근은 [database.py](database.py)의 `Database`를 사용합니다.
- 코드 식별자와 파일·테이블·인덱스 이름에는 버전 접미사를 붙이지 않습니다.
- 기존 API 주소(`/v3/...` 포함)는 유지합니다. 환경변수·Redis 키·쿠키와 기존 마이그레이션 파일명도 유지합니다. 레거시 구현은 정규화 스키마 구현과 분리합니다.
- `DB.sql`과 `DataBaseConnector`는 레거시 영역입니다. `Vector.sql`은 과거 RAG 관련 정의이며 현재 플랫폼 스키마의 기준이 아닙니다.

기존 DB에는 [sql/migrations](sql/migrations)에서 해당 환경에 아직 적용되지 않은 변경 SQL을 순서대로 실행합니다. 새 DB의 현재 구조는 [platform_db.sql](platform_db.sql)을 기준으로 합니다. 이전 스키마와 전환 전 조회는 [sql/history](sql/history)에서 찾을 수 있습니다.

### 퀘스트 저장 구조 전환

| 순서 | SQL | 변경 내용 |
| --- | --- | --- |
| 1 | [태스크 테이블 추가](sql/migrations/20261130_task_tables.sql) | 자동·수동 저장 테이블 생성 |
| 2 | [스킬 보상 번역 제약 수정](sql/migrations/20261130_task_tables_allow_missing_skill_translations.sql) | 한·일 이름에 `NULL` 허용 |
| 3 | [기존 데이터 복사](sql/migrations/20261130_task_tables_backfill.sql) | 퀘스트·목표·관계·보상과 기획자 편집값 이관 |
| 4 | [서비스 조회 뷰 생성](sql/migrations/20261208_task_effective_views.sql) | 자동 행과 수동 행을 합쳐 조회 |
| 5 | [수동 목표 맵 우선 적용](sql/migrations/20261208_task_objective_maps_manual_precedence.sql) | 수동 맵이 있는 목표의 맵 목록 교체 |
| 6 | [기존 퀘스트 테이블 정리](sql/migrations/20261208_task_retire_legacy_quests.sql) | 이관 검사 후 기존 테이블 삭제. 이미지 작업 뷰와 커스터마이징 보상 유지 |
| 7 | [수동 커스터마이징 보상 테이블 이름 변경](sql/migrations/20261208_task_reward_customizations_rename.sql) | 백엔드 배포와 같은 작업으로 이름 전환. 다음 Airflow 덤프 전에 목록 갱신 |

[퀘스트 분리 미리보기](sql/history/quest_split_preview.sql)는 기존 `quests` 계열이 있는 DB에서 사용했던 조회용 SQL입니다.

상세 개발 규칙은 [AGENTS.md](AGENTS.md)를 따릅니다.

## 디렉토리 구조

```text
.
├── main.py                 # FastAPI 앱, 미들웨어, 루트 WebSocket·상태 확인
├── database.py             # Database와 레거시 DB 연결
├── api/
│   ├── router.py           # 기능별 라우터 등록
│   ├── live_map/
│   │   ├── party/       # 파티 REST·WebSocket·상태 저장
│   │   └── chat/        # 채팅 REST·WebSocket·운영 기능
│   └── where_am_i/         # 데스크톱 연동·메타데이터·분석
├── util/                   # Kafka, 미들웨어, 위치 소켓·인증, 로그
├── docs/                   # API 계약·프런트엔드 연동·운영 문서
├── sql/migrations/         # 기존 DB 변경용 SQL
├── sql/history/            # 이전 스키마와 전환 전 조회
├── tests/                  # V3 회귀·통합 테스트
├── platform_db.sql         # 현재 스키마
└── restart.sh              # 기존 운영 실행·중지 스크립트
```

`api/chat`에는 과거 외부 Agent 스트림 연동 코드가 남아 있습니다. 현재 실시간 채팅은 `api/live_map/chat`이며, 두 기능은 별개입니다.

> 지워야 하는데, 시기를 못잡고 있습니다...

## 실행 환경과 설정

주요 패키지는 FastAPI·Uvicorn, SQLAlchemy·psycopg2-binary, Redis, confluent-kafka, python-dotenv, requests·httpx입니다. 커뮤니티 이미지 처리에는 MinIO S3 SDK·Pillow, 식별자·문자열 처리에는 nanoid·python-slugify 등을 사용합니다.

현재 저장소에는 의존성 버전을 고정한 requirements 또는 lock 파일이 없습니다. 아래는 개발 환경 구성 예시이며 운영 환경과 동일한 버전을 보장하지 않습니다.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install 'fastapi[all]' sqlalchemy psycopg2-binary python-dotenv \
  redis confluent-kafka requests httpx pytz tzdata minio pillow nanoid python-slugify setuptools
```

프로젝트 루트의 `.env`에 다음 설정을 준비합니다. DB 스키마와 연결할 PostgreSQL·Redis·Kafka·RustFS도 별도로 준비해야 합니다. `.env`의 실제 접속 정보와 인증키는 저장소에 커밋하지 않습니다.

| 설정                                                        | 용도                                                                          |
| ----------------------------------------------------------- | ----------------------------------------------------------------------------- |
| `API_PREFIX`                                                | 기능 API 접두사. 예: `/api`                                                   |
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`              | PostgreSQL 접속 정보                                                          |
| `V3_DB_NAME`                                                | 정규화된 V3 데이터베이스 이름                                                 |
| `DB_NAME`                                                   | 남아 있는 레거시 경로용 데이터베이스 이름                                     |
| `GOOGLE_TOKEN_INFO_URL`                                     | Google access token 검증 URL                                                  |
| `GOOGLE_CLIENT_IDS`                                         | 필수. 프런트 Google OAuth Client ID 목록(쉼표 구분)                            |
| `CLIENT_IP_HEADER`, `CLIENT_IP_TRUSTED_PROXIES`                | 프록시가 덮어쓰는 IP 헤더와 신뢰할 직접 연결 IP 목록. 기본값 `x-real-ip`, `127.0.0.1,::1` |
| `CHAT_SESSION_PER_MINUTE`, `CHAT_TOTAL_PER_MINUTE`             | 챗봇 분당 대화별·전체 요청 제한. 기본값 각각 10, 60                              |
| `REDIS_HOST`                                                | 위치·알림 연결에 사용. `host:port` 형식으로 설정하면 코드가 `redis://`를 붙임 |
| `REDIS_URL`                                                 | 파티·채팅 Redis URL. 미설정 시 해당 기능은 `REDIS_HOST`를 사용                |
| `BOOTSTRAP_SERVER`                                          | Kafka broker 주소                                                             |
| `LOG_TOPIC`, `NOTIFICATION_TOPIC`                           | 접근 기록·사용자 알림 topic                                                   |
| `RUSTFS_ENDPOINT`, `RUSTFS_ACCESS_KEY`, `RUSTFS_SECRET_KEY` | RustFS 이미지 업로드 저장소 연결                                              |
| `API_RATE_LIMIT_PER_MINUTE`                                 | 요청 제한 기준. 기본값 `1000`, 현재 프로세스 메모리에서 집계                  |

파티·채팅 정책에는 `PARTY_CLEANUP_ENABLED`와 `V3_PARTY_INVITE_*` 등의 추가 설정이 있습니다. 사용 범위와 정책은 아래 기능별 문서를 참고합니다. `REDIS_URL`만으로는 위치·알림의 `REDIS_HOST` 설정을 대체하지 못합니다.

설정 후 개발 서버를 실행합니다.

```bash
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

- API 문서: `http://127.0.0.1:8000/docs`
- OpenAPI: `http://127.0.0.1:8000/openapi.json`
- 상태 확인: `http://127.0.0.1:8000/health`

`/health`는 서버 응답 여부만 확인하며 DB·Redis·Kafka 상태를 검사하지 않습니다. 로그인은 프런트엔드의 Google OAuth·NextAuth와 연동하고 백엔드에서 Google 토큰을 검증합니다. 비밀번호 로그인은 사용하지 않습니다.

[restart.sh](restart.sh)는 `venv/bin/activate`, 기본 포트 `9022`, Uvicorn worker 9개를 사용하는 기존 운영 스크립트입니다. 위 개발 예시의 `.venv`와 경로가 다르므로 실행 환경에 맞는지 확인합니다.|

## 개발 기록

구현 과정과 시행착오는 [백엔드 개발 기록](https://velog.io/@poeynus/series/%EB%B0%B1%EC%97%94%EB%93%9C-%EA%B0%9C%EB%B0%9C)에 정리하고 있습니다.

많이 놀러 와주세용!

### RustFS 이미지 저장소 전환

RustFS의 S3 호환 API에 기존 `minio` Python SDK로 연결합니다. 추가 패키지는 필요하지 않습니다.
다음 세 환경변수를 모두 지정합니다. 기존 API 주소와 포트는 그대로 사용할 수 있습니다.

```dotenv
RUSTFS_ENDPOINT=http://rustfs:9000
RUSTFS_ACCESS_KEY=<RustFS access key>
RUSTFS_SECRET_KEY=<RustFS secret key>
```

예시 주소는 실제 S3 API 주소와 기존 사용 포트로 바꿉니다. 콘솔 포트는 사용하지 않습니다.
`https://`이면 TLS를 사용하며 스킴이 없으면 기존처럼 HTTP로 연결합니다.
설정 변경 후 백엔드를 재시작합니다.

백엔드는 `eftlibrary` 버킷의 `tkl_community/posts_image/`에 업로드하고
`https://image.eftlibrary.com/eftlibrary/...` URL을 반환합니다.
운영 전환 시 기존 객체를 같은 버킷·경로로 이전하고, 업로드 계정의 쓰기 권한 및
이미지 도메인의 RustFS 연결·읽기 정책을 확인해야 합니다.
이 코드 변경은 객체 이전, 버킷 생성, 프록시 변경을 수행하지 않습니다.

## HTTP 인증 오류

HTTP API는 `util/auth.py`의 `BearerToken`과 `verify_google_access_token`을 사용합니다.
기존 `UserUtil.verify_google_token`도 이 검증 함수를 호출합니다.
공통 예외 정의는 `util/http_exceptions.py`에 있습니다.

- 토큰이 필요한 요청에 토큰이 없거나, 전송한 토큰이 만료·무효이면 HTTP **401**과 `WWW-Authenticate: Bearer`를 반환합니다.
- 인증 서버 장애·요청 제한·5초 타임아웃·잘못된 응답·설정 누락은 HTTP **503**(`AUTH_SERVICE_UNAVAILABLE`)입니다. 프런트는 이를 확정된 로그아웃으로 해석하지 않습니다.
- 비로그인 조회를 허용하는 API는 `Authorization` 헤더가 없을 때만 익명으로 처리합니다. 잘못된 헤더나 무효한 토큰을 보내면 익명 데이터로 대체하지 않습니다.
- `/api/user/v3/user-info`의 사용자 미등록은 **404**(`USER_NOT_FOUND`), 사용자 조회 장애는 **503**(`USER_LOOKUP_UNAVAILABLE`)입니다.
- 인증 성공 시의 응답 형식과 기존 API 주소는 유지합니다. 업무 처리의 기존 `200 / FAIL`을 인증 만료로 해석하지 않습니다.
- 인증 오류 후 저장 요청을 서버에서 자동 재실행하지 않습니다.

검증: `.venv/bin/python -m unittest tests.test_http_auth -v`


## 보안·최적화 패치 배포 (2026-12-23)

### 배포 준비

- 프런트에서 실제 발급에 사용하는 Google OAuth Client ID를 모든 백엔드 worker의 `GOOGLE_CLIENT_IDS`에 설정합니다. 여러 Client ID가 필요하면 쉼표로 구분합니다. 미설정 시 HTTP·위치·파티 인증은 503으로 실패하고, 다른 Client ID의 토큰은 401로 거부합니다.
- Redis는 이미지 업로드와 챗봇 횟수 제한에도 사용됩니다. 장애 시 해당 기능은 503으로 응답합니다.
- Uvicorn이 신뢰하는 프록시의 forwarded IP를 우선 사용합니다. 직접 연결 상대가 `CLIENT_IP_TRUSTED_PROXIES`에 있을 때만 `CLIENT_IP_HEADER`의 유효한 IP를 추가로 신뢰합니다. 실제 운영 프록시가 해당 헤더를 덮어쓰는지, IP가 여러 사용자에게서 정상적으로 구분되는지 확인합니다.
- DB 접속 설정, SSL, Swagger, CORS 및 Kafka Producer는 기존 설정을 사용합니다. Kafka topic과 알림 payload 키는 유지합니다.

### 배포 순서

1. 프런트 이미지 업로드 요청에 Bearer 토큰을 포함하도록 먼저 배포합니다(03).
2. 정규화 DB에 [공개 회원 ID 마이그레이션](sql/migrations/20261223_user_public_id.sql)을 적용합니다. 기존 회원에는 임의 UUID가 부여되고 신규 회원에는 기본값이 생성됩니다. 기존 데이터 건수 및 유일성을 확인합니다.
3. 백엔드와 02·07b 대응 프런트를 같은 배포 구간에 반영합니다. 03 대응 프런트가 먼저 준비되어야 합니다. 08·15 대응 프런트는 백엔드 배포 후 반영할 수 있습니다.
4. 이전 HTML·페이지 캐시를 비우고 일반 사용자 및 관리자의 로그인, 글·댓글 작성/삭제, 신고·팔로우·차단, 이미지 업로드, 대시보드, 위치 연결을 확인합니다.

### 프런트 API 연동 사항

| 기능 | 변경 사항 |
| --- | --- |
| 글·댓글·팔로우·알림·마이페이지 | 공개 응답의 회원 이메일 필드를 공개 UUID 필드로 전환(예: `user_email` → `user_id`, `author_email` → `author_id`). 본인 이메일은 유지 |
| 팔로우 및 팔로우 확인 | 요청에 `following_id`, Bearer 인증 사용. 기존 회원 이메일 요청 필드 제거 |
| 회원 신고·차단·차단 해제·제재 | 각각 `reported_id`, `blocked_id`, `user_id` 사용 |
| 글 상세·댓글 조회·글 메타데이터 | 요청 본문의 조회자 이메일 제거. 로그인 사용자 정보는 Bearer 토큰에서 확인 |
| 글/댓글 신고 및 새 댓글 | 대상 작성자 이메일 필드 제거. 서버에서 게시글·댓글 ID로 확인 |
| 이미지 업로드 | Bearer 인증 필수. 한 장 최대 10 MiB / 5천만 화소, 회원당 하루 100회 |
| 대시보드 | 관리자 Bearer 인증 필수, 최대 31일 조회 |
| 회원 탈퇴 | `POST /api/user/v3/delete` 사용. 전환 기간 동안 이전 GET도 지원 |
| 글 목록·검색·마이페이지 | `contents`는 미리보기로 제공. 원문은 상세 API 사용 |
| 챗봇 | 질문 500자, 대화당 분당 10회, 전체 분당 60회 기본 제한. HTTP 429 대응 |
| 위치 WebSocket | 연결 후 첫 메시지로 `{"type":"auth","token":"..."}` 전달. 전환 기간 기존 query token도 지원 |

### 별도 검토

- [탈퇴 잔여 자료 정리 SQL](sql/maintenance/delete_withdrawn_leftovers.sql)은 기존 데이터 삭제를 포함하므로 백업 및 삭제 건수 확인 후 별도로 실행합니다.
- [인라인 이미지 이전 스크립트](scripts/move_inline_images.py)는 기존 글의 이미지 변환 및 저장소 업로드를 포함하므로 별도 검토 후 실행합니다. 기본 모드는 확인용이며 `--apply`가 실제 반영입니다. 신규·수정 글에 포함된 이미지는 용량과 화소 제한을 검사한 후 저장소로 변환합니다.
- Kafka producer 이벤트 중복 발행 방지를 위한 고유 `event_id`는 별도 개선 사항입니다.

검증: `.venv/bin/python -m unittest discover -s tests` (DB 통합 시험에는 `pgserver`, Redis 시험에는 `fakeredis`가 필요합니다).
