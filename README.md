# Attendance Monitoring Automation

    py -3.13 -m venv venv
    .\venv\Scripts\activate
    pip install -r requirements.txt
    playwright install chromium
    copy .env.example .env   # then fill in values
    pytest --headed

## Local LLM inference (optional)

`inference/` runs an open-weight LLM with vLLM on your own GPU, with Prometheus + Grafana
monitoring, and a client that answers questions about the downloaded attendance sheets.
See [inference/README.md](inference/README.md).
