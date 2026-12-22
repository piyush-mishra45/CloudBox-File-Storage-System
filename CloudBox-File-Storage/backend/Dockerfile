FROM python:3.12-slim
WORKDIR /srv/backend
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -u 10001 --create-home cloudbox && mkdir .private && chown cloudbox .private
COPY app app
COPY alembic alembic
COPY alembic.ini .
COPY tests tests
USER cloudbox
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]
