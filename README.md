# DevConnect — Backend API

Django REST Framework API for the DevConnect developer-community application. The React client is maintained in the companion repository: [devconnect-frontend](https://github.com/Ugo2001/devconnect-frontend).

## Application modules

The repository contains API modules for user accounts and profiles, posts and comments, code snippets, and persistent notifications. It also contains Channels/WebSocket and Celery integrations; those optional runtime paths have not yet been validated end to end for the public portfolio demo.

## Technology

- Python 3.11
- Django and Django REST Framework
- PostgreSQL
- Django Channels and Daphne
- Redis and Celery integrations

## Local setup

1. Create and activate a Python virtual environment.
2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Copy `.env.example` to `.env`. Set a unique `SECRET_KEY` and a PostgreSQL `DATABASE_URL`.
4. Apply migrations and start the development server:

   ```bash
   python manage.py migrate
   python manage.py runserver
   ```

For local WebSocket development, configure Redis and set `REDIS_URL`. The in-memory Channels fallback is intended only for a single-process demo or development environment.

## Portfolio deployment on Render

Create a Docker web service from this repository, using the repository root as the Docker build context. The Dockerfile installs dependencies, applies migrations, collects static assets, and starts the ASGI application with Daphne on the platform-provided `PORT`.

Configure these environment variables in the hosting provider:

| Variable | Description |
|---|---|
| `SECRET_KEY` | A newly generated private Django secret |
| `DEBUG` | Set to `False` |
| `DATABASE_URL` | PostgreSQL connection URL from the database provider |
| `ALLOWED_HOSTS` | Backend hostname, without scheme |
| `FRONTEND_URL` | Deployed frontend origin, including `https://` |
| `CORS_ALLOWED_ORIGINS` | Deployed frontend origin, including `https://` |
| `CSRF_TRUSTED_ORIGINS` | Deployed frontend origin, including `https://` |
| `REDIS_URL` | Optional; omit for process-local cache and Channels fallback |

Do not commit production environment values. Configure them only in the hosting provider's environment-variable interface.

## API routes

The URL configuration includes the API root, admin, JWT token and refresh routes, and the users, posts, snippets, and notifications endpoints. Consult `DevConnect/urls.py` and the individual app URL modules for exact route definitions.

## Demo limitations to disclose

- Use synthetic or non-sensitive data only.
- Without separately configured object storage, uploaded avatars and post images are stored on the application filesystem. Such files may not survive redeployments or instance replacement.
- The web container does not start Celery workers or Celery Beat; scheduled digest and cleanup tasks therefore do not run in this setup.
- Real-time WebSocket notification delivery has not been verified end to end with the React JWT authentication flow.
- A free hosting instance may sleep when idle, so its first request after inactivity may be delayed.
- This portfolio deployment configuration is not a production-readiness or security audit.

## Tests

Run the configured backend tests with:

```bash
pytest
```

A successful image build is not a substitute for testing the live registration, login, profile, post, snippet, and notification flows.
