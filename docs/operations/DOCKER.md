# Docker Compose (Development / Evaluation)

1. Copy .env.example to .env.
2. Set a strong POSTGRES_PASSWORD, CFI_TENANT_API_KEYS, and externally reachable API/dashboard/portal URLs.
3. Run: `docker compose -f deployment/docker/docker-compose.yml --env-file .env up --build`.
4. Dashboard: http://localhost:8080; customer portal: http://localhost:8081; API: http://localhost:8000/docs.

The API uses PostgreSQL. Redis is provisioned for the planned worker system but no durable queue/worker is shipped yet. Do not expose these ports directly to the public internet without TLS termination, firewall rules, production auth hardening, rate limiting, backups, and monitoring. Current SQLAlchemy create_all bootstrap is a foundation, not a replacement for versioned Alembic migrations. Review environment variables and generated QR base URLs before printing QR codes.
