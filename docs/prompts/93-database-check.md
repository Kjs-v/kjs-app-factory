# 93. Check a database change

Use for every pull request that touches models or migrations.

    Check this database change as a strict senior database engineer. Read docs/DATABASE-RULES.md,
    database/schema.sql and the whole migration. Never connect to production.

    1. Print the SQL it will run. For each statement: which table is locked, how strongly, for how long
       at 5 million punches.
    2. Can it lose or change data? Can it fail halfway, and what is left then?
    3. Does the app version before this change still work with the new schema? And the new app if we go back?
    4. Which rules are only in Python but should be in the database?
    5. Does kjs_app have exactly the rights it needs?
    6. New personal data: who sees it, and which job deletes it?
    7. Add the new rules to database/schema.sql and a refused case for each to database/check_schema.py.
       Run it on a throwaway server and paste the output.
    8. Compare the Alembic result with schema.sql: tables, columns, constraints, indexes, triggers, rights.

    Give me: safe, safe with changes, or not safe, and why. Don't fix before I answer.
