# syntax=docker/dockerfile:1
# Orders API image: ASP.NET Core .NET 10 minimal API backed by SQLite.
# Build context: product/demo-app/services
FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /src
COPY Directory.Build.props ./
COPY orders-api/OrdersApi.csproj orders-api/
COPY orders-api/packages.lock.json orders-api/
RUN dotnet restore orders-api/OrdersApi.csproj --locked-mode
COPY orders-api/Program.cs orders-api/Program.cs
COPY orders-api/LegacyReporting.cs orders-api/LegacyReporting.cs
RUN dotnet publish orders-api/OrdersApi.csproj -c Release -o /app/publish --no-restore /p:UseAppHost=false

FROM mcr.microsoft.com/dotnet/aspnet:10.0 AS runtime
WORKDIR /app
COPY --from=build /app/publish ./
ENV ASPNETCORE_URLS=http://0.0.0.0:5002 \
    PAYMENTS_URL=http://payments:5003 \
    ORDERS_DB_PATH=/data/pds-orders.db
RUN mkdir -p /data \
    && chown app:app /data
EXPOSE 5002
USER app
ENTRYPOINT ["dotnet", "OrdersApi.dll"]
