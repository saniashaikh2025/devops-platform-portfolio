FROM python:3.13-slim AS build
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/deps -r requirements.txt

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
# pip is not needed at run time and brings its own bundled libraries to patch.
RUN python -m pip uninstall --yes --root-user-action=ignore pip
COPY --from=build /deps /usr/local
WORKDIR /srv
COPY gateway ./gateway
COPY demo ./demo
USER 10001:10001
EXPOSE 8080
CMD ["uvicorn", "--factory", "gateway.main:app", "--host", "0.0.0.0", "--port", "8080", "--no-access-log"]
