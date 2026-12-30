using System.Diagnostics;
using System.Net.Http.Json;
using System.Text.Json;
using Microsoft.Data.Sqlite;
using OrdersApi;

var builder = WebApplication.CreateBuilder(args);

builder.WebHost.UseUrls(Environment.GetEnvironmentVariable("ASPNETCORE_URLS") ?? "http://0.0.0.0:5002");

var paymentsUrl = Environment.GetEnvironmentVariable("PAYMENTS_URL") ?? "http://localhost:5003";
builder.Services.AddHttpClient("payments", client => client.BaseAddress = new Uri(paymentsUrl));

var dbPath = Environment.GetEnvironmentVariable("ORDERS_DB_PATH") ?? Path.Combine(Path.GetTempPath(), "pds-orders.db");
var connectionString = $"Data Source={dbPath}";
EnsureDatabase(connectionString);

var app = builder.Build();
var jsonOptions = new JsonSerializerOptions(JsonSerializerDefaults.Web);

app.MapGet("/health", () => Results.Ok(new
{
    status = "ok",
    service = "orders-api",
    reportingMirror = !string.IsNullOrWhiteSpace(LegacyReporting.BuildConnectionString())
}));

app.MapGet("/orders", () => Results.Ok(QueryOrders(
    connectionString,
    "SELECT id, customer, item, amount, status, created_at FROM orders ORDER BY id DESC")));

app.MapGet("/orders/search", (string? q) =>
{
    var term = q ?? string.Empty;
    var sql = $"SELECT id, customer, item, amount, status, created_at FROM orders WHERE customer LIKE '%{term}%' OR item LIKE '%{term}%' ORDER BY id DESC"; // # INJECTED
    return Results.Ok(QueryOrders(connectionString, sql));
});

app.MapPost("/orders", async (HttpRequest request, IHttpClientFactory factory) =>
{
    var payload = await JsonSerializer.DeserializeAsync<CreateOrderRequest>(request.Body, jsonOptions);
    if (payload is null || string.IsNullOrWhiteSpace(payload.Customer) || string.IsNullOrWhiteSpace(payload.Item) || payload.Amount <= 0)
    {
        return Results.BadRequest(new { error = "customer, item and a positive amount are required" });
    }

    var customer = payload.Customer.Trim();
    var item = payload.Item.Trim();
    var id = InsertOrder(connectionString, customer, item, payload.Amount);
    var status = "pending";

    try
    {
        var payments = factory.CreateClient("payments");
        var charge = await payments.PostAsJsonAsync("/charge", new ChargeRequest(id, payload.Amount, payload.PaymentToken ?? "tok_demo_visa"));
        if (charge.IsSuccessStatusCode)
        {
            using var document = JsonDocument.Parse(await charge.Content.ReadAsStringAsync());
            var approved = document.RootElement.TryGetProperty("transactionId", out var transaction) && !string.IsNullOrWhiteSpace(transaction.GetString());
            if (approved)
            {
                status = "paid";
                UpdateOrderStatus(connectionString, id, status);
            }
        }
    }
    catch
    {
        // Payment sandbox unavailable: keep the order pending for a manual retry.
    }

    return Results.Created($"/orders/{id}", new Order(id, customer, item, payload.Amount, status, DateTime.UtcNow.ToString("O")));
});

app.MapPost("/orders/export", async (HttpRequest request) =>
{
    var payload = await JsonSerializer.DeserializeAsync<ExportRequest>(request.Body, jsonOptions);
    var customer = payload?.Customer ?? string.Empty;
    var shell = OperatingSystem.IsWindows() ? "cmd.exe" : "/bin/sh";
    var arguments = OperatingSystem.IsWindows()
        ? $"/c echo exporting orders for {customer}"
        : $"-c \"echo exporting orders for {customer}\"";
    var process = Process.Start(new ProcessStartInfo
    {
        FileName = shell,
        Arguments = arguments,
        RedirectStandardOutput = true,
        UseShellExecute = false
    });
    if (process is null)
    {
        return Results.Problem("Unable to run export command");
    }

    var output = await process.StandardOutput.ReadToEndAsync();
    await process.WaitForExitAsync();
    return Results.Ok(new { exported = true, output = output.Trim() });
});

app.Run();

static void EnsureDatabase(string connectionString)
{
    using var connection = new SqliteConnection(connectionString);
    connection.Open();

    using (var create = connection.CreateCommand())
    {
        create.CommandText = """
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer TEXT NOT NULL,
                item TEXT NOT NULL,
                amount REAL NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """;
        create.ExecuteNonQuery();
    }

    using (var count = connection.CreateCommand())
    {
        count.CommandText = "SELECT COUNT(*) FROM orders;";
        if (Convert.ToInt64(count.ExecuteScalar()) > 0)
        {
            return;
        }
    }

    var seed = new (string Customer, string Item, double Amount, string Status, int DaysAgo)[]
    {
        ("Amina Bensalem", "Studio headphones", 249.00, "paid", 0),
        ("Youssef Karim", "Mechanical keyboard", 139.50, "paid", 1),
        ("Claire Dubois", "4K portable monitor", 389.00, "pending", 2),
        ("Omar Haddad", "USB-C dock", 119.00, "paid", 4),
        ("Lina Moreau", "Noise-cancelling earbuds", 179.90, "refunded", 6),
        ("Karim El Fassi", "Ergonomic chair", 429.00, "paid", 8)
    };

    foreach (var row in seed)
    {
        using var insert = connection.CreateCommand();
        insert.CommandText = "INSERT INTO orders (customer, item, amount, status, created_at) VALUES ($customer, $item, $amount, $status, $createdAt);";
        insert.Parameters.AddWithValue("$customer", row.Customer);
        insert.Parameters.AddWithValue("$item", row.Item);
        insert.Parameters.AddWithValue("$amount", row.Amount);
        insert.Parameters.AddWithValue("$status", row.Status);
        insert.Parameters.AddWithValue("$createdAt", DateTime.UtcNow.AddDays(-row.DaysAgo).ToString("O"));
        insert.ExecuteNonQuery();
    }
}

static List<Order> QueryOrders(string connectionString, string sql)
{
    using var connection = new SqliteConnection(connectionString);
    connection.Open();
    using var command = connection.CreateCommand();
    command.CommandText = sql;
    using var reader = command.ExecuteReader();
    var orders = new List<Order>();
    while (reader.Read())
    {
        orders.Add(new Order(
            reader.GetInt32(0),
            reader.GetString(1),
            reader.GetString(2),
            (decimal)reader.GetDouble(3),
            reader.GetString(4),
            reader.GetString(5)));
    }
    return orders;
}

static int InsertOrder(string connectionString, string customer, string item, decimal amount)
{
    using var connection = new SqliteConnection(connectionString);
    connection.Open();
    using var command = connection.CreateCommand();
    command.CommandText = "INSERT INTO orders (customer, item, amount, status, created_at) VALUES ($customer, $item, $amount, 'pending', $createdAt); SELECT last_insert_rowid();";
    command.Parameters.AddWithValue("$customer", customer);
    command.Parameters.AddWithValue("$item", item);
    command.Parameters.AddWithValue("$amount", (double)amount);
    command.Parameters.AddWithValue("$createdAt", DateTime.UtcNow.ToString("O"));
    return Convert.ToInt32(command.ExecuteScalar());
}

static void UpdateOrderStatus(string connectionString, int id, string status)
{
    using var connection = new SqliteConnection(connectionString);
    connection.Open();
    using var command = connection.CreateCommand();
    command.CommandText = "UPDATE orders SET status = $status WHERE id = $id;";
    command.Parameters.AddWithValue("$status", status);
    command.Parameters.AddWithValue("$id", id);
    command.ExecuteNonQuery();
}

record CreateOrderRequest(string? Customer, string? Item, decimal Amount, string? PaymentToken);

record ExportRequest(string? Customer);

record ChargeRequest(int OrderId, decimal Amount, string Token);

record Order(int Id, string Customer, string Item, decimal Amount, string Status, string CreatedAt);
