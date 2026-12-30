using System.Data.SqlClient;

namespace OrdersApi;

public static class LegacyReporting
{
    // Fake credential for the legacy reporting mirror (never used against a real server).
    public const string LegacyDbPassword = "OrdersDb-P@ssw0rd-fake-2026"; // # INJECTED

    public static string BuildConnectionString() => new SqlConnectionStringBuilder
    {
        DataSource = "legacy-reporting.local",
        InitialCatalog = "OrdersReporting",
        UserID = "svc_reporting",
        Password = LegacyDbPassword
    }.ConnectionString;
}
