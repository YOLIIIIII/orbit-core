# 多阶段构建：使用 Maven + JDK 17 打包，运行时仅保留精简 JRE 17
FROM maven:3.9.9-eclipse-temurin-17 AS builder
WORKDIR /build

COPY pom.xml .
RUN mvn -B dependency:go-offline

COPY src ./src
RUN mvn -B clean package -DskipTests

FROM eclipse-temurin:17-jre-jammy
WORKDIR /app

COPY --from=builder /build/target/orbit-server-*.jar /app/app.jar

# 默认显式配置 256MB 堆上限与 G1GC，方便容器环境下稳定复现
ENV JAVA_OPTS="-Xms256m -Xmx256m -XX:+UseG1GC -XX:+HeapDumpOnOutOfMemoryError"

EXPOSE 8080
ENTRYPOINT ["sh", "-c", "exec java $JAVA_OPTS -jar /app/app.jar"]
