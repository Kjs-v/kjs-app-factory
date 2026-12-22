# KJS People

Attendance for about 2,000 people: a phone app for Android and iPhone, a website for HR and supervisors, and one backend.

People can punch only inside the circle that the admin draws for their site, and only with their own face. Without network, the punch waits on the phone. People ask for leave in the app; the supervisor and then HR decide. The phone app speaks English, Hindi and Telugu.

## Try it on this computer

    .\start.ps1            HR website and backend
    .\start.ps1 -Phone     the same, plus the app on a real phone in the same Wi-Fi

If Windows says scripts are not allowed: `powershell -ExecutionPolicy Bypass -File .\start.ps1`

| Sign in as | Who | Where |
|---|---|---|
| `ADMIN1` | administrator | http://localhost:3000 |
| `HR1` | HR | http://localhost:3000 |
| `SUP1` | supervisor | website and phone |
| `E1001` | employee | phone |

The code is `000000` for everybody. All people are made up. This code works only in development; the server refuses to start with it in production.

**On a phone:** install Expo Go, start with `-Phone`, scan the code. First, as `ADMIN1`, open Sites, Head Office, and press "I am at the site now": the demo circle is in Lucknow, so you are probably outside it. If the phone can't reach the computer, allow Python and Node in the Windows firewall for private networks.

You need Python 3.12 with [uv](https://docs.astral.sh/uv/), and Node 24.

### Database
`start.ps1` uses a PostgreSQL 17 in `.local/` if it is there (it is not in git). On another computer, use your own PostgreSQL 17 on port 55432: run `docker/init-roles.sh` with both passwords set to `dev`, or start it with Docker as below.

## Everything in Docker

    copy docker\.env.example docker\.env      then fill it in
    docker compose -f docker/compose.yml --env-file docker/.env up -d --build
    docker compose -f docker/compose.yml --env-file docker/.env exec api python scripts/bootstrap.py --code ADMIN1 --name "Your Name" --email you@example.com

Then open http://localhost:8080.

## Folders

| Folder | What |
|---|---|
| `backend/` | FastAPI, PostgreSQL, Celery. One folder per topic in `app/modules/` |
| `web/` | Next.js website |
| `mobile/` | Expo app |
| `packages/api-client/` | types made from the API. Never edited by hand |
| `e2e/` | click tests for both apps |
| `docs/` | plan, decisions, rules. Start with `docs/PRD.md` and `docs/DECISIONS.md` |

## Change something
1. **A new permission or role:** permissions are in `backend/app/core/permissions.py`. Roles are made on the website.
2. **A company rule:** `backend/app/modules/company/settings.py`. It appears on the Settings page by itself.
3. **The API:** after a change run `python scripts/export_openapi.py` in `backend`, and `npm run build` in `packages/api-client`. Then both apps show type errors where they need work.
4. **The look:** colours are in `web/src/app/globals.css` and `mobile/src/core/theme.ts`.
5. **The database:** read `docs/DATABASE-RULES.md` first.

## Checks

    backend:  uv run ruff check .    uv run mypy app    uv run pytest
    web:      npm run lint           npm run build
    mobile:   npm run lint           npm run types      npm test      npx expo-doctor
    e2e:      see e2e/README.md

## Before real people use it
See `docs/TESTING-RELEASE.md`, `docs/SECURITY-PRIVACY.md` and `docs/FACE-CHECK.md`. The most important: test on real phones, HTTPS, new secrets, a tested backup, and a lawyer's yes for face data.
