$ErrorActionPreference = "Stop"
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\python.exe -m eval.run_eval
