# 92. Fix a bug

    This is wrong: <what I did>, <what I expected>, <what happened>. Request id: <if any>.

    1. Read the code involved. Tell me the cause with file and line, and how sure you are. No changes yet.
    2. Say whether saved data is already wrong, and how many people it touches.
    3. After my go-ahead: write a test that fails because of the bug. Show it failing in CI.
    4. Fix it. Show the test passing.
    5. Look for the same mistake elsewhere and list the places.
    6. If data needs repair: a separate script with a preview. Never by hand on production.
