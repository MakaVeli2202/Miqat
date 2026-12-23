# Contributing to Miqat

## Before opening a pull request

1. Create a focused branch from `main`.
2. Keep user preferences and release credentials out of commits.
3. Run the test suite and syntax checks locally.
4. Describe the user-facing change and validation performed.

```powershell
.\.venv\Scripts\python.exe -m py_compile main.py home_view.py
.\.venv\Scripts\python.exe -m unittest discover -v
git diff --check
```

## Pull requests

Use a clear title, include screenshots only when they materially explain a UI change, and do not commit generated `dist/` output or local settings. UI changes should preserve keyboard access, readable contrast, and the existing Arabic/English paths.
