using System.Net.Security;
using System.Security.Cryptography.X509Certificates;
using Confluxor.CredentialGuard;

// Trial only. Opens public OpenAI addresses with the guard's own transport. No account, token or request body is used.
Console.WriteLine($"{System.Runtime.InteropServices.RuntimeInformation.OSDescription}; .NET {Environment.Version}");
foreach (var address in new[] { GuardRevocation.Description, GuardNewSignIn.Keys, GuardModelCheck.Address })
{
    await Ask("guard transport, unchanged     ", address, _ => { });
    await Ask("same, with the reason printed  ", address, handler => handler.SslOptions.RemoteCertificateValidationCallback = Explain);
    await Ask("control: no revocation check   ", address, handler => handler.SslOptions.CertificateChainPolicy!.RevocationMode = X509RevocationMode.NoCheck);
}

static bool Explain(object sender, X509Certificate? certificate, X509Chain? chain, SslPolicyErrors errors)
{
    Console.WriteLine($"  errors: {errors}; chain: {string.Join(", ", chain?.ChainStatus.Select(status => status.Status) ?? [])}; issuer: {certificate?.Issuer}");
    return errors == SslPolicyErrors.None; // The same decision as without this callback.
}

static async Task Ask(string name, Uri address, Action<SocketsHttpHandler> change)
{
    var handler = GuardRenewal.Transport();
    change(handler);
    using var client = new HttpClient(handler) { Timeout = TimeSpan.FromSeconds(20) };
    string result;
    try { using var response = await client.GetAsync(address); result = $"connected, HTTP {(int)response.StatusCode}"; }
    catch (HttpRequestException error) { result = $"refused ({error.HttpRequestError}) {error.InnerException?.Message ?? error.Message}"; }
    catch (Exception error) { result = "no result: " + error.GetType().Name; }
    Console.WriteLine($"RESULT {name} {address}: {result}");
}
