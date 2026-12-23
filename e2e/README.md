# Click tests

They use the Chrome on this computer and the demo data. Start the API, the worker and the apps first (see the main README).

    npm install
    npm run web      HR website, http://localhost:3000
    npm run phone    phone app in the browser, http://localhost:8081

The phone test needs the browser build first, in `mobile`:

    set EXPO_PUBLIC_API_URL=http://localhost:8000
    npx expo export -p web --output-dir dist/web

ADMIN1 can ask for five codes in 15 minutes, so the web test can run about once in that time. Restarting the API clears the counter in development.
