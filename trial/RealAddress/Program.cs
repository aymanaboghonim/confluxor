// Trial only, not for the product: opens OpenAI's public sign-in description, without an account or credential,
// through the earlier and the new default transport, and prints what the platform says about the certificate.
using System.Net.Security;
using System.Runtime.InteropServices;
using System.Security.Cryptography.X509Certificates;
using Confluxor.Worker.Inference;

if (args is ["service"])
{
    // Reads the setting exactly as the product does, from this process's own environment.
    Console.WriteLine($"setting in this process: {Environment.GetEnvironmentVariable("CONFLUXOR_CHATGPT_OAUTH_CRL_DOWNLOAD") ?? "(absent)"}");
    var list = ChatGptRegistration.ModelsEndpoint;
    using var client = new HttpClient(ChatGptOAuthTransport.Configure(Environment.GetEnvironmentVariable)(list));
    try { using var response = await client.GetAsync(list); Console.WriteLine($"RESULT model list: HTTP {(int)response.StatusCode}"); }
    catch (HttpRequestException error) { Console.WriteLine($"RESULT model list: refused ({error.HttpRequestError})"); }
    return;
}

var address = new Uri(ChatGptRegistration.Issuer + "/.well-known/openid-configuration");
Console.WriteLine($"{RuntimeInformation.OSDescription} {RuntimeInformation.OSArchitecture} .NET {Environment.Version} " +
    $"NetworkFramework={Environment.GetEnvironmentVariable("DOTNET_SYSTEM_NET_SECURITY_USENETWORKFRAMEWORK") ?? "unset"}");
await Try("earlier transport", NativeInferenceRoute.Transport(address), describe: true);
var online = NativeInferenceRoute.Transport(address);
online.SslOptions.CertificateChainPolicy!.RevocationMode = X509RevocationMode.Online;
await Try("earlier transport, online revocation", online);
await Try("setting off", (SocketsHttpHandler)ChatGptOAuthTransport.Configure(_ => null)(address));
await Try("new transport", (SocketsHttpHandler)ChatGptOAuthTransport.Configure(name => name == "CONFLUXOR_CHATGPT_OAUTH_CRL_DOWNLOAD" ? "enabled" : null)(address));

// The model list uses another certificate authority. Without an account, any HTTP answer means the connection was accepted.
var models = ChatGptRegistration.ModelsEndpoint;
await Try("earlier transport, model list", NativeInferenceRoute.Transport(models), describe: true, target: models);
await Try("new transport, model list", (SocketsHttpHandler)ChatGptOAuthTransport.Configure(name => name == "CONFLUXOR_CHATGPT_OAUTH_CRL_DOWNLOAD" ? "enabled" : null)(models), target: models);

async Task Try(string name, SocketsHttpHandler handler, bool describe = false, Uri? target = null)
{
    var decide = handler.SslOptions.RemoteCertificateValidationCallback;
    handler.SslOptions.RemoteCertificateValidationCallback = (sender, certificate, chain, errors) =>
    {
        Console.WriteLine($"  {name}: platform errors {errors}; {string.Join(", ", chain!.ChainStatus.Select(s => s.Status))}");
        if (describe)
            foreach (var element in chain.ChainElements)
            {
                var c = element.Certificate;
                Console.WriteLine($"    {c.Subject} | issuer {c.Issuer} | until {c.NotAfter:u} | {string.Join(",", element.ChainElementStatus.Select(s => s.Status))}");
                foreach (var e in c.Extensions.Where(e => e.Oid?.Value is "2.5.29.31" or "1.3.6.1.5.5.7.1.1"))
                    Console.WriteLine($"      {e.Oid!.Value}: {System.Text.RegularExpressions.Regex.Replace(System.Text.Encoding.Latin1.GetString(e.RawData), "[^ -~]+", " ")}");
            }
        return decide?.Invoke(sender, certificate, chain, errors) ?? errors == SslPolicyErrors.None;
    };
    using var client = new HttpClient(handler) { Timeout = TimeSpan.FromSeconds(20) };
    try
    {
        using var response = await client.GetAsync(target ?? address);
        Console.WriteLine($"RESULT {name}: HTTP {(int)response.StatusCode}");
    }
    catch (Exception error) when (error is HttpRequestException or OperationCanceledException)
    {
        Console.WriteLine($"RESULT {name}: refused ({(error as HttpRequestException)?.HttpRequestError.ToString() ?? "timeout"}) {error.InnerException?.Message}");
    }
}
