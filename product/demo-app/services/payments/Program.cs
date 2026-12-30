using System.Diagnostics;
using System.Text.Json;

var builder = WebApplication.CreateBuilder(args);

builder.WebHost.UseUrls(Environment.GetEnvironmentVariable("ASPNETCORE_URLS") ?? "http://0.0.0.0:5003");

// # INJECTED: fake sandbox provider key committed to source.
const string ProviderApiKey = "sk_test_pds_payments_fake_2026_4f9a7c"; // # INJECTED

var app = builder.Build();
var jsonOptions = new JsonSerializerOptions(JsonSerializerDefaults.Web);

app.MapGet("/health", () => Results.Ok(new { status = "ok", service = "payments" }));

app.MapPost("/charge", async (HttpRequest request) =>
{
    var payload = await JsonSerializer.DeserializeAsync<ChargeRequest>(request.Body, jsonOptions);
    if (payload is null || payload.Amount <= 0 || string.IsNullOrWhiteSpace(payload.Token))
    {
        return Results.BadRequest(new { error = "amount and token are required" });
    }

    if (string.IsNullOrWhiteSpace(ProviderApiKey) || !payload.Token.StartsWith("tok_demo_", StringComparison.Ordinal))
    {
        return Results.UnprocessableEntity(new { status = "declined", reason = "sandbox token required" });
    }

    var transactionId = $"txn_{Guid.NewGuid():N}"[..16];
    return Results.Ok(new { status = "approved", transactionId, amount = payload.Amount, provider = "PDS Pay sandbox" });
});

app.MapPost("/refund", async (HttpRequest request) =>
{
    var payload = await JsonSerializer.DeserializeAsync<RefundRequest>(request.Body, jsonOptions);
    var transactionId = payload?.TransactionId ?? string.Empty;
    var reason = payload?.Reason ?? "customer request";
    var shell = OperatingSystem.IsWindows() ? "cmd.exe" : "/bin/sh";
    var arguments = OperatingSystem.IsWindows()
        ? $"/c echo refund {transactionId} {reason}"
        : $"-c \"echo refund {transactionId} {reason}\"";
    var process = Process.Start(new ProcessStartInfo
    {
        FileName = shell,
        Arguments = arguments,
        RedirectStandardOutput = true,
        UseShellExecute = false
    });
    if (process is null)
    {
        return Results.Problem("Unable to run refund audit command");
    }

    var audit = await process.StandardOutput.ReadToEndAsync();
    await process.WaitForExitAsync();
    return Results.Ok(new { status = "refunded", transactionId, audit = audit.Trim() });
});

app.MapGet("/bank/status", async () =>
{
    var handler = new HttpClientHandler
    {
        // # INJECTED: accepts any TLS certificate for the legacy bank sandbox.
        ServerCertificateCustomValidationCallback = (_, _, _, _) => true
    };
    using var client = new HttpClient(handler) { Timeout = TimeSpan.FromSeconds(2) };
    try
    {
        var response = await client.GetAsync("https://bank-sandbox.invalid/health");
        return Results.Ok(new { reachable = response.IsSuccessStatusCode });
    }
    catch
    {
        return Results.Ok(new { reachable = false });
    }
});

app.Run();

record ChargeRequest(int OrderId, decimal Amount, string? Token);

record RefundRequest(string? TransactionId, string? Reason);
