FROM python:3.13-slim AS build
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/deps -r requirements.txt

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
# pip is not needed at run time and brings its own bundled libraries to patch.
RUN python -m pip uninstall --yes --root-user-action=ignore pip
COPY --from=build /deps /usr/local
WORKDIR /srv
COPY evalgate ./evalgate
COPY cases ./cases
USER 10001:10001
ENTRYPOINT ["python", "-m", "evalgate"]
