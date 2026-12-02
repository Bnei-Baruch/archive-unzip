FROM    python:3.12-alpine3.22

LABEL   maintainer="edoshor@gmail.com"

ARG     TARGETARCH
ARG     PANDOC_VERSION=3.14

RUN apk --no-cache add \
    build-base \
    fontconfig \
    jpeg-dev \
    libjpeg \
    libpq-dev \
    libreoffice \
    libxml2-dev \
    libxslt-dev \
    linux-headers \
    msttcorefonts-installer \
    openssl \
    pcre2-dev \
    poppler-utils \
    tesseract-ocr \
    tesseract-ocr-data-eng \
    tesseract-ocr-data-heb \
    tesseract-ocr-data-rus \
    tidyhtml-dev \
    zlib-dev && \
    update-ms-fonts && \
    fc-cache -f

RUN wget -qO- https://github.com/jgm/pandoc/releases/download/${PANDOC_VERSION}/pandoc-${PANDOC_VERSION}-linux-${TARGETARCH:-amd64}.tar.gz | \
    tar xz --strip-components 1 -C /usr/local/ && \
    pandoc --version | head -1

COPY --from=mwader/static-ffmpeg:4.4.1 /ffmpeg /usr/local/bin/
COPY --from=mwader/static-ffmpeg:4.4.1 /ffprobe /usr/local/bin/

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
COPY ./misc/wait-for /wait-for

#RUN addgroup -S deploy && adduser -H -S deploy -G deploy -u 1088 && \
#    chown -R deploy:deploy /app

VOLUME /assets

ENV     FLASK_ENV=production
ENV     UWSGI_WSGI_FILE=wsgi.py
ENV     UWSGI_CALLABLE=app
ENV     UWSGI_SOCKET=0.0.0.0:5000
ENV     UWSGI_VACUUM=true
ENV     UWSGI_MASTER=true
ENV     UWSGI_PROCESSES=2
ENV     UWSGI_THREADS=4
ENV     UWSGI_DIE_ON_TERM=true
ENV     UWSGI_HTTP_AUTO_CHUNKED=true
ENV     UWSGI_HTTP_KEEPALIVE=true
ENV     UWSGI_LAZY_APPS=false
ENV     UWSGI_WSGI_ENV_BEHAVIOR=holy

#ENV     SOFFICE_BIN=/usr/bin/soffice
ENV     BASE_DIR=/assets
ENV     FFMPEG_BIN=/usr/local/bin/ffmpeg
ENV     LINKER_URL=https://cdn.kabbalahmedia.info/

EXPOSE  5000

#USER deploy:deploy

CMD ["uwsgi", "--show-config"]
