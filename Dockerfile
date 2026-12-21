# Read-only demo image: only the snapshot CSVs and the app. No database, no credentials.
FROM python:3.13-slim
WORKDIR /srv
RUN pip install --no-cache-dir "pandas==3.1.2" "streamlit==1.68.0" "altair==6.4.0"
COPY app ./app
COPY demo_snapshot ./demo_snapshot
EXPOSE 8501
CMD ["streamlit", "run", "app/streamlit_app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
