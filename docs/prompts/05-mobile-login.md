# 05. Mobile: app shell and login

    Task: PRD 5.1. Look at prototype/index.html for the screens and the look Vineet chose. Plan first, then wait.

    Build
    1. Expo app with Expo Router. Tabs: Home, My days, Alerts, Me. A supervisor also gets Team.
    2. Employee ID, code, activation code, privacy notice.
    3. Tokens in secure storage. Fingerprint, face or PIN to open.
    4. GET /me decides the tabs. The last good answer is kept, so the app opens with no network.
    5. Sentry with personal data removed. Development, preview and production builds.
    6. English and Hindi.

    Prove it
    - Opens in aeroplane mode after the first login.
    - Two refresh calls at the same moment send only one.
    - Large system text doesn't cut off a button.
    - Builds install on a real Android phone and a real iPhone.
