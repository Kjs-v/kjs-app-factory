# Web rules

1. Pages in `app/` stay thin. Features in `src/features/<name>/`.
2. TanStack Query holds server data. Don't copy it into other state.
3. Filters, search and paging live in the URL, so a view can be shared and Back works.
4. The server does paging, sorting and filtering. Never load 2,000 rows to filter in the browser.
5. Hiding a button is not security. The API checks again.
6. Every table has loading, empty, error and no-result states, and works by keyboard.
7. A sensitive action says exactly what will change ("Lock November for 2 sites?") and asks for a reason where the PRD says so.
8. Long reports: start, show progress, send a bell. Never hold the page.
9. Use shadcn/ui parts from `src/shared/ui`. Colours only from the tokens file.
10. Tokens never in localStorage.
11. API types come from `packages/api-client`.
12. Warn before leaving a half-filled form.
