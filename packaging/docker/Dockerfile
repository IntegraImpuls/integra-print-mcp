# File-transport image. It does not mount USB devices and does not call a printer.
FROM python:3.12-slim-bookworm
RUN apt-get update \
    && apt-get install -y --no-install-recommends qpdf poppler-utils \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --system --create-home --uid 10001 --shell /usr/sbin/nologin integra
RUN mkdir -p /var/lib/integra-print && chown integra:integra /var/lib/integra-print
WORKDIR /opt/integra-print
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN chown -R integra:integra /opt/integra-print
USER integra
ENV STUDIO_TRANSPORT=file \
    STUDIO_HOST=127.0.0.1 \
    STUDIO_PORT=8088 \
    STUDIO_DATA=/tmp/integra-print \
    PYTHONPATH=/opt/integra-print \
    PYTHONDONTWRITEBYTECODE=1
EXPOSE 8088
CMD ["python3", "-m", "studio.web"]
