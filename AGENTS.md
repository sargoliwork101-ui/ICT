# Repository agent instructions

- After each requested code, behavior, test, or documentation change, run the relevant checks, commit the completed changes, and push the commit to the current Arena branch in the same turn. Do not leave a completed change only in the local working tree.
- Never switch or rename branches. Push only to the branch that is active for the current Arena session.
- If a change cannot be pushed, explain the failure clearly and leave the exact commit/working-tree status visible to the user.
- Every change — even a comment or a help-text word — must end with running **both** test suites (`python آنالایزر/Tester/run_all_tests.py` and `python Printer/Tester/run_all_tests.py`) on the final tree, then committing and pushing. Unpushed work counts as unfinished (WORK_RULES §۱۴).
- Never change previously approved behavior, or rewrite/delete existing tests, on your own initiative. When a requested change conflicts with an existing test or a decision recorded in `HISTORY.md`, report the conflict and get approval first (WORK_RULES §۱۵).
- Before proposing anything, read `Printer/NOT_NEEDED.md`: the decisions listed there are closed — do not re-raise, re-ask or implement them unless the project owner explicitly reopens them (WORK_RULES §۱۶).
- Install whatever the tests need (node + jsdom for real DOM tests, tinycss2/html5lib for
  CSS/HTML validation, and so on) from the allowed registries, and record it in the repo
  (`Printer/Tester/ui_tests/package.json`). A test whose tool is missing must `skipTest`, never
  be deleted. Prefer real behaviour tests (jsdom, parsers) over string greps (WORK_RULES §۱۷).
