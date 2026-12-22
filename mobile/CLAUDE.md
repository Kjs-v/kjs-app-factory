# Mobile rules

1. Screens in `app/` stay thin. Logic in `src/features/<name>/`.
2. The punch queue is in SQLite and has one owner: `src/features/punch/queue.ts`. Nothing else writes to it.
3. Success is shown only after the SQLite transaction finishes.
4. Never delete a queue row unless the server said `stored` or `duplicate`. Logout, updates and SQLite migrations keep it. Then mark it sent and keep it 30 days, so the server can ask for it again after a disaster.
5. One sender at a time. Opening the app, a new punch and the network returning all call the same function.
6. Don't rely on background work. Phones stop it.
7. Location: ask for "while using the app" only, and only at the first punch. Wait at most 9 seconds, then use the best reading.
8. The phone checks the circle first, to give a fast answer, but the server decides. Every refusal says what to do next, and offers Settings when a permission is missing. A punch refused later, in the background, is shown on the home screen until the person has seen it.
9. Selfie: shrink to about 100 KB, keep it in app storage, delete it after upload.
10. Tokens in `expo-secure-store`. Nothing secret in SQLite, AsyncStorage or logs.
11. Every screen has loading, empty, error, offline and no-permission states.
12. Text 16 px or more, touch targets 44 px or more, works with large system text, never colour alone.
13. All words come from `src/core/words.ts`, English and Hindi side by side.
14. API types come from `packages/api-client`. Never write them by hand.
15. `.web.ts` files are only for looking at the app in a browser and for the click test. Phones never use them.
16. Test on a real cheap Android and a real iPhone before saying a phone feature works.
