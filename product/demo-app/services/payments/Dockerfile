# syntax=docker/dockerfile:1
# Payments service image: ASP.NET Core .NET 10 minimal API payment stub.
# Build context: product/demo-app/services
FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /src
COPY Directory.Build.props ./
COPY payments/Payments.csproj payments/
COPY payments/packages.lock.json payments/
RUN dotnet restore payments/Payments.csproj --locked-mode
COPY payments/Program.cs payments/Program.cs
RUN dotnet publish payments/Payments.csproj -c Release -o /app/publish --no-restore /p:UseAppHost=false

FROM mcr.microsoft.com/dotnet/aspnet:10.0 AS runtime
WORKDIR /app
COPY --from=build /app/publish ./
ENV ASPNETCORE_URLS=http://0.0.0.0:5003
EXPOSE 5003
USER app
ENTRYPOINT ["dotnet", "Payments.dll"]
