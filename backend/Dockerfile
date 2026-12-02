# Klasik Docker derleyicisiyle de çalışır (BuildKit / buildx gerekmez).

# ---- Derleme aşaması ----
FROM maven:3.9-eclipse-temurin-21 AS build
WORKDIR /build
COPY pom.xml ./
# Bağımlılıklar ayrı katmanda indirilir; yalnızca pom.xml değişince yeniden indirilir.
# Maven Central'in geçici hatalarına (502/503) karşı en fazla 3 kez denenir.
RUN n=0; until mvn -q -B dependency:go-offline; do \
        n=$((n + 1)); [ "$n" -ge 3 ] && exit 1; echo "Maven indirmesi yeniden deneniyor ($n/3)..."; sleep 10; \
    done
COPY src ./src
RUN mvn -q -B -DskipTests package \
    && cp target/tayers-backend.jar app.jar

# ---- Çalışma aşaması ----
FROM eclipse-temurin:21-jre
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 tayers
WORKDIR /app
COPY --from=build /build/app.jar app.jar
USER tayers
EXPOSE 8080
ENTRYPOINT ["java", "-XX:MaxRAMPercentage=75", "-jar", "/app/app.jar"]
