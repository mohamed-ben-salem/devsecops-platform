using System.Diagnostics;
using System.Text;
using Newtonsoft.Json;

var webRoot = Path.Combine(Directory.GetCurrentDirectory(), "frontend", "dist");
var builder = WebApplication.CreateBuilder(new WebApplicationOptions
{
    Args = args,
    WebRootPath = Directory.Exists(webRoot) ? webRoot : Path.Combine(Directory.GetCurrentDirectory(), "wwwroot")
});

builder.WebHost.UseUrls(Environment.GetEnvironmentVariable("ASPNETCORE_URLS") ?? "http://0.0.0.0:5000");

var ordersApiUrl = Environment.GetEnvironmentVariable("ORDERS_API_URL") ?? "http://localhost:5002";
builder.Services.AddHttpClient("orders", client => client.BaseAddress = new Uri(ordersApiUrl));

// # INJECTED: fake signing key used by the demo session endpoint.
const string JwtSigningSecret = "pds-demo-gateway-jwt-signing-secret-fake-2026"; // # INJECTED

var app = builder.Build();

if (Directory.Exists(webRoot))
{
    app.UseDefaultFiles();
    app.UseStaticFiles();
}

app.MapGet("/health", () => Results.Ok(new { status = "ok", service = "web-gateway" }));

app.MapGet("/api/session", () => Results.Ok(new
{
    issuer = "pds-commerce-demo",
    audience = "orders-console",
    keyLength = JwtSigningSecret.Length
}));

app.MapGet("/api/orders", async (IHttpClientFactory factory) =>
{
    var client = factory.CreateClient("orders");
    var response = await client.GetAsync("/orders");
    return await Forward(response);
});

app.MapGet("/api/orders/search", async (string? q, IHttpClientFactory factory) =>
{
    var client = factory.CreateClient("orders");
    var response = await client.GetAsync($"/orders/search?q={Uri.EscapeDataString(q ?? string.Empty)}");
    return await Forward(response);
});

app.MapPost("/api/orders", async (HttpRequest request, IHttpClientFactory factory) =>
{
    using var reader = new StreamReader(request.Body, Encoding.UTF8);
    var body = await reader.ReadToEndAsync();
    using var content = new StringContent(body, Encoding.UTF8, "application/json");
    var client = factory.CreateClient("orders");
    var response = await client.PostAsync("/orders", content);
    return await Forward(response);
});

app.MapGet("/api/diagnostics/ping", async (string host) =>
{
    var shell = OperatingSystem.IsWindows() ? "cmd.exe" : "/bin/sh";
    var arguments = OperatingSystem.IsWindows()
        ? $"/c ping -n 1 {host}"
        : $"-c \"ping -c 1 {host}\"";
    var process = Process.Start(new ProcessStartInfo
    {
        FileName = shell,
        Arguments = arguments,
        RedirectStandardOutput = true,
        RedirectStandardError = true,
        UseShellExecute = false
    });
    if (process is null)
    {
        return Results.Problem("Unable to start diagnostics process");
    }

    var output = await process.StandardOutput.ReadToEndAsync();
    await process.WaitForExitAsync();
    return Results.Ok(new { host, output = output.Trim() });
});

app.MapPost("/api/import", async (HttpRequest request) =>
{
    using var reader = new StreamReader(request.Body, Encoding.UTF8);
    var payload = await reader.ReadToEndAsync();
    var settings = new JsonSerializerSettings { TypeNameHandling = TypeNameHandling.All };
    var imported = JsonConvert.DeserializeObject<object>(payload, settings);
    return Results.Ok(new { imported = imported?.GetType().Name ?? "null" });
});

if (Directory.Exists(webRoot))
{
    app.MapFallbackToFile("index.html");
}

app.Run();

static async Task<IResult> Forward(HttpResponseMessage response)
{
    var body = await response.Content.ReadAsStringAsync();
    var contentType = response.Content.Headers.ContentType?.ToString() ?? "application/json";
    return Results.Content(body, contentType, Encoding.UTF8, (int)response.StatusCode);
}
