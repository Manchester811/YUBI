FROM python:3.13.3-slim-bookworm@sha256:56a11364ffe0fee3bd60af6d6d5209eba8a99c2c16dc4c7c5861dc06261503cc
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1
COPY src ./src
COPY tests ./tests
COPY run_demo.py .
RUN python -m unittest discover -s tests
USER 65534:65534
CMD ["python", "run_demo.py"]
