# The evaluator's image (#479): `codex` for the Client, the Supervisor and the
# Judge, and `egress.py`, the allow-list proxy, which runs from this image too.
# Built with no network (`docker build --network none`): the context holds the
# release tarball, downloaded and checked on the host beforehand.
#
#   context: codex-aarch64-unknown-linux-musl.tar.gz  (openai/codex, rust-v0.46.0)
#            egress.py
FROM python:3.12-slim-bookworm@sha256:98cf8a2fa29362c1e5e12f3dd2f8c664a983f97a1cb73b6f068ce8c10ff80fc2
ARG CODEX_SHA256=9b65f923c0541fbef92c100917f15998619dd318700b11105c175324ae40a6ed
COPY codex-aarch64-unknown-linux-musl.tar.gz /tmp/codex.tar.gz
RUN echo "${CODEX_SHA256}  /tmp/codex.tar.gz" | sha256sum -c - \
    && tar -xzf /tmp/codex.tar.gz -C /usr/local/bin \
    && mv /usr/local/bin/codex-aarch64-unknown-linux-musl /usr/local/bin/codex \
    && rm /tmp/codex.tar.gz \
    && useradd --uid 1000 --create-home evaluator \
    && install -d -o 1000 -g 1000 /work
COPY egress.py /opt/spec479/egress.py
USER 1000:1000
WORKDIR /work
