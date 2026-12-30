# syntax=docker/dockerfile:1
# Web gateway image: React + Ant Design SPA served by an ASP.NET Core .NET 10 minimal API.
# Build context: product/demo-app/services
FROM node:22-alpine AS frontend
WORKDIR /src/frontend
COPY web-gateway/frontend/package.json web-gateway/frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web-gateway/frontend/index.html web-gateway/frontend/vite.config.js ./
COPY web-gateway/frontend/src ./src
RUN npm run build

FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /src
COPY Directory.Build.props ./
COPY web-gateway/WebGateway.csproj web-gateway/
COPY web-gateway/packages.lock.json web-gateway/
RUN dotnet restore web-gateway/WebGateway.csproj --locked-mode
COPY web-gateway/Program.cs web-gateway/Program.cs
COPY --from=frontend /src/frontend/dist web-gateway/frontend/dist
RUN dotnet publish web-gateway/WebGateway.csproj -c Release -o /app/publish --no-restore /p:UseAppHost=false

FROM mcr.microsoft.com/dotnet/aspnet:10.0 AS runtime
WORKDIR /app
COPY --from=build /app/publish ./
ENV ASPNETCORE_URLS=http://0.0.0.0:5000 \
    ORDERS_API_URL=http://orders-api:5002
EXPOSE 5000
# INJECTED: DOCK-01 - runtime container runs as root
USER root
ENTRYPOINT ["dotnet", "WebGateway.dll"]
