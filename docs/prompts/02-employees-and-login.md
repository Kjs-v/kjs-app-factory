# 02. Employees and login

    Task: employee records, CSV import and login. PRD items EMP-1 to EMP-4 and AUTH-1 to AUTH-4.
    Read docs/DATA-MODEL.md (People, Login, Access) and docs/SECURITY-PRIVACY.md. Plan first, then wait.
    Check decision D3.

    Build
    1. Tables, services and routes for employees, assignments with dates, roles and scopes.
    2. CSV import: upload, preview (new, changed, rejected with reason), confirm. Running it twice
       changes nothing. Handle Excel's lost leading zeros in IDs and phones: warn, don't guess.
    3. Email code, activation code, token refresh with rotation, one active phone, logout everywhere.
    4. Limits in Redis by employee ID and device. The address limit is high and counts failures only.
    5. A command that creates the first admin. No default password anywhere.

    Prove it
    - Import 2,000 rows, then again: 0 changes.
    - An unknown ID and a known ID get the same answer.
    - 300 people log in from one address within 10 minutes: nobody is blocked.
    - The 6th wrong try fails even with the right code. An old code fails after a new one is sent.
    - Refresh with a lost reply works inside the grace time. Real reuse ends the session.
    - A supervisor can't make an activation code for another team.
    - Someone who left is signed out on every device.
