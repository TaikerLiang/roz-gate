# A candidate's image (#479): one task's prepared image (#464's, named by
# BASE and checked by id before and after the build) with `claude` added and
# nothing else changed. Built with no network (`docker build --network none
# --platform linux/amd64`): the context holds the vendor's linux-x64 binary,
# downloaded on the host and checked against the vendor's release manifest.
#
#   context: claude-linux-x64  (Claude Code 2.1.346,
#            sha256 b76dfbed1b73751a5485bb8d44ea15325854909ac82010a77143b6210c220d06)
ARG BASE
FROM ${BASE}
COPY --chmod=0755 claude-linux-x64 /usr/local/bin/claude
