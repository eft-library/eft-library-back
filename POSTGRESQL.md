# 운영 PostgreSQL 설정

2026-12-10에 확인한 운영 기준입니다. PostgreSQL 17.7을 Ryzen 5 3600(6코어·12스레드), RAM 31GiB, NVMe 서버에서 운영하며, FastAPI와 Airflow도 같은 서버를 사용합니다. 새 서버의 메모리나 동시 연결 수가 다르면 아래 값을 기준으로 다시 산정합니다.

## 운영 적용값

설정 파일은 `/var/lib/pgsql/17/data/postgresql.conf`, 서비스는 `postgresql-17`입니다. 새 서버에서는 `SHOW config_file;`로 실제 경로를 확인합니다.

```conf
port = 13245
timezone = 'Asia/Seoul'
log_timezone = 'Asia/Seoul'

max_connections = 200
shared_buffers = 8GB
effective_cache_size = 12GB
work_mem = 64MB
maintenance_work_mem = 1GB
max_wal_size = 1GB
min_wal_size = 80MB

logging_collector = on
log_destination = 'stderr'
log_directory = 'log'
log_filename = 'postgresql-%a.log'
log_rotation_age = 1d
log_rotation_size = 0
log_truncate_on_rotation = on
log_line_prefix = '%m [%p] session=%c user=%u db=%d app=%a client=%r '
```

기본값으로 사용하는 주요 설정은 `checkpoint_timeout = 5min`, `autovacuum = on`, `log_min_error_statement = error`, `log_temp_files = -1`입니다. 기존 서버의 `listen_addresses`는 `'*'`입니다. 새 서버의 리스닝 주소, `pg_hba.conf`, 방화벽은 실제 접속 경로에 맞춥니다.

## 새 서버에서 적용과 확인

1. 새 `platform_db`의 스키마는 [platform_db.sql](platform_db.sql)을 기준으로 구성합니다. 기존 DB 복원 및 마이그레이션은 [README.md](README.md)의 DB 안내를 따릅니다.
2. 설정을 반영한 뒤 `pg_file_settings`에서 오류를 확인합니다. `log_line_prefix`만 바꿀 때는 `SELECT pg_reload_conf();`로 반영할 수 있습니다. `port`, `max_connections`, `shared_buffers`, `logging_collector` 변경은 서버 재시작이 필요합니다. 적용 후 `pg_settings`에서 값과 `pending_restart`를 확인합니다.
3. 백엔드 환경의 `POSTGRES_DB`에 기존과 동일한 DB 이름을 설정합니다. 전환 기간에는 `POSTGRES_DB`가 비어 있으면 기존 `V3_DB_NAME`을 읽습니다. [database.py](database.py)의 FastAPI 연결 이름은 `eft-backend`입니다. Airflow의 `platform_db` 연결은 실제 연결 설정에서 기존 Extra 항목을 유지하고 `application_name`에 `eft-airflow`를 지정합니다.
4. 백엔드 배포 후 헬스 체크와 정상 DB 조회를 확인합니다. Airflow 태스크가 DB를 사용할 때 `pg_stat_activity`에서 연결 이름을 확인하고, PostgreSQL 로그에 `session`, `user`, `db`, `app`, `client`가 찍히는지 확인합니다.

## Codex에 전달할 요청

> 이 문서를 기준으로 새 서버의 PostgreSQL 17 설정을 적용하고 백엔드를 다시 배포해 줘. 서버 사양과 접속 경로를 먼저 확인하고, 조정한 값은 이유를 알려줘. 기존 DB를 복원하는 환경이면 적용된 마이그레이션을 확인해 줘. 끝나면 백엔드 헬스 체크, Airflow DB 연결, PostgreSQL 로그의 연결 정보를 검증해 줘.
