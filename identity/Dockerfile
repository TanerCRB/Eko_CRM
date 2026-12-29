# syntax=docker/dockerfile:1
# Both bases are pinned by version tag and index digest (EKO-2-01 B-02), as proxy/Dockerfile
# does: a moved upstream tag cannot change which base images one commit builds from. A base
# change updates both the tag and the digest, and for Keycloak also the theme review record
# (identity/theme-review.md) and the U-02 back-channel logout observation: re-run
# test_u02_back_channel_logout_with_a_rotated_out_refresh_token against the new base, re-record
# its result and U02_OBSERVED_BASE in backend/tests/runtime/test_eko201_keycloak_login.py and the
# evidence (docs/evidence/EKO-2-01/README.md, R13), or the static check
# backend/tests/static/test_eko206_u02_observed_base.py fails. The Maven plugins the build runs
# are pinned by version: the dependency plugin, called below by goal prefix, in provider/pom.xml
# (B-04), and the lifecycle plugins by the pinned builder's default bindings. This fixes the
# inputs by version, not a byte-identical image: artifacts are still downloaded at build time.
FROM maven:3.9.14-eclipse-temurin-21@sha256:98819eb3745bd2007c3f1a19b59085c1fa3929aecb7dbfa431dfcf5a4f18ce3c AS provider-build
WORKDIR /workspace
COPY provider/pom.xml pom.xml
RUN mvn -q dependency:go-offline
COPY provider/src src
# The provider behavior test executes in this Maven stage against the pinned Keycloak 26.8.1
# provided dependencies resolved by Maven (the official image is JRE-only and its class layers
# are not a supported interface; see the accepted Architect correction of 2026-11-06). A
# non-zero exit of the test fails this RUN, and therefore the image build.
RUN mvn -q package && mvn -q dependency:build-classpath -Dmdep.outputFile=target/classpath.txt && java -cp "target/classes:target/test-classes:$(cat target/classpath.txt)" org.eko_crm.keycloak.events.FilteringJpaEventStoreProviderTest

FROM quay.io/keycloak/keycloak:26.8.1@sha256:3f3c5f8e03c614774b4bd9173b88391fefa4153bfc010d8012d59ad825377332
COPY --chown=keycloak:keycloak --chmod=644 --from=provider-build /workspace/target/eko112-event-store-1.0.0.jar /opt/keycloak/providers/
# The one login theme (ADR-0003 and ADR-0004 addenda of 2026-11-12), copied before the build so
# one build produces the whole image. Owned by root with no group or other write: the runtime
# user (uid 1000, group 0) can read it but never change it. 755 because one mode covers the
# directories too; theme content is what the ADR-0003 addenda allow (theme.properties, templates,
# one Polish message file, CSS and PNG images; no script, SVG or font), nothing is executed.
COPY --chown=root:root --chmod=755 themes/eko-crm /opt/keycloak/themes/eko-crm
# Timestamp normalization per the official container guide (reproducible builds): the build's
# provider last-modified tracking configuration then does not depend on the building machine's
# clock. The provider is in place before the build, which selects the same-ID custom factory.
RUN touch -d "@0" /opt/keycloak/providers/eko112-event-store-1.0.0.jar && /opt/keycloak/bin/kc.sh build --spi-events-store--provider=jpa
# The boot-token carrier mount path (ADR-0004-C33, addendum 2026-11-10), seeded byte-for-byte
# as proxy/Dockerfile seeds it (dir 755 owner 1000:1000, one 644 placeholder): whichever of
# the two containers first attaches the empty named volume leaves the directory owned by
# uid/gid 1000 — this image's own user — so the entrypoint wrapper in compose.yaml can
# rotate the token at every container start. The base image's USER is keycloak (uid 1000),
# so the /etc write runs under root and the user is restored after it.
USER root
RUN mkdir -p /etc/eko/keycloak-boot && chown 1000:1000 /etc/eko/keycloak-boot && chmod 755 /etc/eko/keycloak-boot && printf '%s\n' 'seed placeholder: the boot token lives at /etc/eko/keycloak-boot/token, rotated by the Keycloak entrypoint wrapper' > /etc/eko/keycloak-boot/.seed && chown 1000:1000 /etc/eko/keycloak-boot/.seed && chmod 644 /etc/eko/keycloak-boot/.seed
USER keycloak
