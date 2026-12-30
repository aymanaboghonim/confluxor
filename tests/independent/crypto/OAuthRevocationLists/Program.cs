// ChatGPT sign-in, refresh and reauthorization over real TLS on this computer, with no trust or revocation settings.
// "OpenAI", its certificate authorities, their revocation lists and every credential are made up.
using System.Formats.Asn1;
using System.Net;
using System.Net.Security;
using System.Net.Sockets;
using System.Security.Authentication;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using System.Text.Json;
using Confluxor.Worker.Inference;
using Microsoft.AspNetCore.WebUtilities;

if (OperatingSystem.IsWindows()) throw new PlatformNotSupportedException();
const UnixFileMode Private = UnixFileMode.UserRead | UnixFileMode.UserWrite;
const string Host = "urn:uuid:00000000-0000-4000-8000-000000000001", Client = "oaiapp_synthetic";
const string Scopes = "chatgpt.tokens.use.direct email offline_access openid profile resource.invoke";
var passed = 0;
var listRequests = 0;
var now = DateTimeOffset.UtcNow;
var route = new NativeInferenceRoute("synthetic", NativeInferenceRoute.ChatGpt, "fixture-model", "registered-oauth", 65536, 8192, 30);
using var issuerKey = RSA.Create(2048);

foreach (var elliptic in new[] { false, true })
{
    var kind = elliptic ? "ECDSA" : "RSA";
    using var pki = new Pki(elliptic, now);

    // The defect: with no stored answer the platform leaves revocation unknown, and the transport refuses.
    Check($"{kind}: the plain platform transport still refuses the issuer", await Plain(pki) == HttpRequestError.SecureConnectionError);

    var signedIn = await SignIn(pki, "provider-login", pki.Lists());
    Check($"{kind}: a first sign-in completes without any pinned trust input", signedIn is { Exit: 0, Requests: 2, Kept: false });
    var again = await SignIn(pki, "provider-reauthorize", pki.Lists(), Prior(now.AddHours(1)));
    Check($"{kind}: an existing registration is reauthorized under the same client", again is { Exit: 0, Requests: 2, Kept: false, SameClient: true });
    var renewed = await SignIn(pki, "provider-refresh", pki.Lists(), Prior(now.AddSeconds(30)));
    Check($"{kind}: a refresh completes without any pinned trust input", renewed is { Exit: 0, Requests: 1, Kept: false, SameClient: true });
}

using (var pki = new Pki(true, now))
{
    var root = new Uri(Pki.RootList);
    var ca = new Uri(Pki.CaList);
    Dictionary<string, byte[]> With(Uri address, byte[] list) => new(pki.Lists()) { [address.AbsoluteUri] = list };

    // Without the opt-in the earlier transport stands and no list is asked for, in sign-in, reauthorization or refresh.
    var off = ChatGptOAuthTransport.Configure(Settings(null), (_, _) => throw new InvalidOperationException("Asked while off."));
    Check("without the setting the certificate decision stays the platform's", new[] { ChatGptRegistration.TokenEndpoint,
        ChatGptRegistration.KeysEndpoint, ChatGptRegistration.ModelsEndpoint }.All(endpoint =>
        ((SocketsHttpHandler)off(endpoint)).SslOptions.RemoteCertificateValidationCallback is null));
    foreach (var (action, held) in new[] { ("provider-login", default(ChatGptRegistration.Session)),
        ("provider-reauthorize", Prior(now.AddHours(1))), ("provider-refresh", Prior(now.AddSeconds(30))) })
    {
        listRequests = 0;
        var disabled = await SignIn(pki, action, pki.Lists(), held, download: false);
        Check($"a disabled {action} is refused and makes no list request",
            disabled is { Exit: 1, Requests: 0 } && disabled.Kept == (held is not null) && listRequests == 0);
    }
    foreach (var value in new[] { "", "1", "true", "Enabled", "enabled " })
        Check($"the setting value '{value}' is rejected", Rejected(Settings(value)));
    Check("the setting cannot be combined with a pinned profile", Rejected(Settings("enabled", "/synthetic/root.der")));

    // Each refusal happens before the authorization code leaves, and the saved credential stays byte for byte.
    await Refused("a revoked server certificate", pki, With(ca, pki.List(pki.Ca, revoked: pki.Leaf)));
    await Refused("a revoked intermediate certificate", pki, With(root, pki.List(pki.Root, revoked: pki.Ca)));
    await Refused("an expired list", pki, With(ca, pki.List(pki.Ca, from: now.AddDays(-3), until: now.AddDays(-1))));
    await Refused("a list from the future", pki, With(ca, pki.List(pki.Ca, from: now.AddDays(1), until: now.AddDays(2))));
    await Refused("a list from another issuer", pki, With(ca, pki.List(pki.Root)));
    await Refused("a list signed by another key under the same name", pki, With(ca, pki.List(pki.Impostor)));
    var tampered = pki.List(pki.Ca); tampered[^1] ^= 1;
    await Refused("a changed list", pki, With(ca, tampered));
    await Refused("an unreadable list", pki, With(ca, "not a list"u8.ToArray()));
    await Refused("an empty answer", pki, With(ca, []));
    await Refused("no available list", pki, []);
    await Refused("a missing list for the intermediate", pki, new() { [ca.AbsoluteUri] = pki.List(pki.Ca) });
    await Refused("a wrong hostname", pki, pki.Lists(), leaf: pki.WrongHost);
    await Refused("an expired server certificate", pki, pki.Lists(), leaf: pki.Expired);
    await Refused("a certificate that names no list", pki, pki.Lists(), leaf: pki.Unlisted);
    await Refused("a certificate not meant for servers", pki, pki.Lists(), leaf: pki.ClientOnly);
    await Refused("an unknown root", pki, pki.Lists(), trust: false);

    Dictionary<string, byte[]> anywhere = new(pki.Lists());
    foreach (var address in Pki.OtherAddresses) anywhere[new Uri(address).AbsoluteUri] = pki.List(pki.Ca);
    await Refused("a list at another scheme, port or numeric address", pki, anywhere, leaf: pki.Elsewhere);
    var clock = System.Diagnostics.Stopwatch.StartNew();
    await Refused("a list server that never answers", pki, pki.Lists(), hang: true);
    Check("the wait for lists ends by itself", clock.Elapsed < TimeSpan.FromSeconds(9));

    // Sign-in uses two connections. Lists that vanish between them end it with the code already used.
    var vanished = await SignIn(pki, "provider-reauthorize", pki.Lists(), Prior(now.AddHours(1)), downloads: 2);
    Check("lists that vanish after the exchange keep the credential", vanished is { Exit: 1, Requests: 1, Kept: true } &&
        vanished.Error.Contains("at SigningKeys: verified TLS connection failed", StringComparison.Ordinal));

    // A refresh that cannot verify the server never sends the refresh token.
    var stale = await SignIn(pki, "provider-refresh", [], Prior(now.AddSeconds(30)));
    Check("a refresh without a list sends nothing and keeps the credential",
        stale is { Exit: 1, Requests: 0, Kept: true, Pending: true } && stale.Error.Contains("at TokenRefresh: verified TLS connection failed", StringComparison.Ordinal));

    // After the connection is verified, the earlier OAuth checks are unchanged.
    var failed = await SignIn(pki, "provider-reauthorize", pki.Lists(), Prior(now.AddHours(1)), exchange: HttpStatusCode.BadRequest);
    Check("a failed exchange keeps the credential", failed is { Exit: 1, Requests: 1, Kept: true } && failed.Error.Contains("endpoint HTTP 400", StringComparison.Ordinal));
    var foreign = await SignIn(pki, "provider-reauthorize", pki.Lists(), Prior(now.AddHours(1)), foreignState: true);
    Check("a foreign callback state sends nothing and keeps the credential", foreign is { Exit: 1, Requests: 0, Kept: true });

    // Partitioned lists, as large public issuers publish them.
    bool Covers(byte[] list, X509Certificate2? certificate = null, X509Certificate2? issuer = null) =>
        IssuerRevocationLists.Covers(list, ca, certificate ?? pki.Leaf, issuer ?? pki.Ca, now);
    Check("a partition that names its own address is accepted", Covers(pki.Custom(Pki.Scope(ca.AbsoluteUri, users: true))));
    Check("a partition for another address is refused", !Covers(pki.Custom(Pki.Scope("http://lists.example.test/other.crl"))));
    Check("a partition for authorities does not cover a server", !Covers(pki.Custom(Pki.Scope(ca.AbsoluteUri, authorities: true))));
    Check("a partition with limited reasons is refused", !Covers(pki.Custom(Pki.Scope(ca.AbsoluteUri, reasons: true))));
    Check("an indirect list is refused", !Covers(pki.Custom(Pki.Scope(ca.AbsoluteUri, indirect: true))));
    Check("a delta list is refused", !Covers(pki.Custom(("2.5.29.27", true, [2, 1, 1]))));
    Check("an unknown critical extension is refused", !Covers(pki.Custom(("1.2.3.4", true, [5, 0]))));
    Check("an unknown ordinary extension is ignored", Covers(pki.Custom(("1.2.3.4", false, [5, 0]))));
    Check("a critical entry extension is refused", !Covers(pki.Custom(Pki.Scope(ca.AbsoluteUri), criticalEntry: true)));
    Check("a list under another name is refused", !Covers(pki.List(pki.Ca, name: "CN=Another name")));
    Check("a list with two different algorithms is refused", !Covers(pki.Custom(Pki.Scope(ca.AbsoluteUri), mixed: true)));
    Check("a list without an end date is refused", Throws(() => Covers(pki.Custom(Pki.Scope(ca.AbsoluteUri), endless: true))));
    Check("a serial with its high bit set is found", pki.Leaf.SerialNumberBytes.Span[^16] >= 0x80 && !Covers(pki.List(pki.Ca, revoked: pki.Leaf)));
    Check("an issuer that may not sign lists is refused", !Covers(pki.List(pki.NoListSigner), pki.UnderNoListSigner, pki.NoListSigner));
}

// The real download, against a plain HTTP server on this computer.
Check("a list is downloaded", (await Downloaded("HTTP/1.1 200 OK\r\nContent-Length: 3\r\n\r\nabc"))?.Length == 3);
using (var other = new TcpListener(IPAddress.Loopback, 0))
{
    // A second server that would give a list, so only following the redirect could succeed.
    other.Start();
    var target = $"http://127.0.0.1:{((IPEndPoint)other.LocalEndpoint).Port}/b.crl";
    Check("a redirect is not followed",
        await Downloaded($"HTTP/1.1 302 Found\r\nLocation: {target}\r\nContent-Length: 0\r\n\r\n") is null && !other.Pending());
}
Check("a missing file is refused", await Downloaded("HTTP/1.1 404 Not Found\r\nContent-Length: 3\r\n\r\nabc") is null);
Check("a list over the limit is refused", await Downloaded($"HTTP/1.1 200 OK\r\nContent-Length: {IssuerRevocationLists.MaximumBytes + 1}\r\n\r\n" +
    new string('a', IssuerRevocationLists.MaximumBytes + 1)) is null);
var watch = System.Diagnostics.Stopwatch.StartNew();
Check("a server that never finishes is cut off", await Downloaded("HTTP/1.1 200 OK\r\nContent-Length: 3\r\n\r\na", hold: true) is null && watch.Elapsed < TimeSpan.FromSeconds(5));

Console.WriteLine($"ChatGPT OAuth revocation lists: {passed} passed, 0 failed, 0 skipped.");
return;

void Check(string name, bool condition)
{
    if (!condition) throw new Exception("FAIL " + name);
    passed++;
    Console.WriteLine("PASS " + name);
}

static bool Rejected(Func<string, string?> setting)
{
    try { ChatGptOAuthTransport.Configure(setting); return false; }
    catch (InvalidOperationException error) { return error.Message.StartsWith("OAuth list download", StringComparison.Ordinal); }
}

static bool Throws(Action action)
{
    try { action(); return false; }
    catch (AsnContentException) { return true; }
}

ChatGptRegistration.Session Prior(DateTimeOffset expires) => new(route.Id, route.Model, Host, Client, "synthetic-user",
    "synthetic-old-access", "synthetic-old-refresh", expires, Scopes.Split(' '));

static Func<string, string?> Settings(string? download, string? anchor = null) => name =>
    name == "CONFLUXOR_CHATGPT_OAUTH_CRL_DOWNLOAD" ? download :
    name == "CONFLUXOR_CHATGPT_OAUTH_TRUST_ANCHOR_DER" ? anchor : null;

async Task Refused(string name, Pki pki, Dictionary<string, byte[]> lists, X509Certificate2? leaf = null, bool trust = true, bool hang = false)
{
    var outcome = await SignIn(pki, "provider-reauthorize", lists, Prior(now.AddHours(1)), leaf, trust, hang: hang);
    Check(name + " is refused before the exchange", outcome is { Exit: 1, Requests: 0, Kept: true } &&
        outcome.Error.Contains("at TokenExchange: verified TLS connection failed", StringComparison.Ordinal));
}

async Task<HttpRequestError?> Plain(Pki pki)
{
    await using var server = new Issuer(pki, pki.Leaf, _ => (HttpStatusCode.OK, "{}"));
    using var client = new HttpClient(server.Reach(NativeInferenceRoute.Transport(ChatGptRegistration.KeysEndpoint), trust: true));
    try { using var response = await client.GetAsync(ChatGptRegistration.KeysEndpoint); return null; }
    catch (HttpRequestException error) { return error.HttpRequestError; }
}

async Task<Outcome> SignIn(Pki pki, string action, Dictionary<string, byte[]> lists, ChatGptRegistration.Session? prior = null,
    X509Certificate2? leaf = null, bool trust = true, HttpStatusCode exchange = HttpStatusCode.OK, bool foreignState = false,
    bool hang = false, int downloads = int.MaxValue, bool download = true)
{
    var custody = Environment.GetEnvironmentVariable("CONFLUXOR_ENGINEERING_CUSTODY") ?? AppContext.BaseDirectory;
    var folder = Path.Combine(Path.GetFullPath(custody), "oauth-lists-" + Guid.NewGuid().ToString("N"));
    Directory.CreateDirectory(folder, Private | UnixFileMode.UserExecute);
    var screen = Console.Error;
    var output = Console.Out;
    using var error = new StringWriter();
    try
    {
        var store = new ChatGptCredentialStore(folder, route);
        if (prior is not null)
        {
            var host = Path.Combine(folder, "host.json");
            File.WriteAllText(host, JsonSerializer.Serialize(Host));
            File.SetUnixFileMode(host, Private);
            store.Replace(prior);
        }
        byte[]? Saved() => Directory.GetFiles(folder, route.CredentialVariable + ".json").SingleOrDefault() is { } file ? File.ReadAllBytes(file) : null;
        var before = Saved();
        string? nonce = null;
        await using var server = new Issuer(pki, leaf ?? pki.Leaf, target => target.StartsWith("GET", StringComparison.Ordinal)
            ? (HttpStatusCode.OK, Keys()) : (exchange, Tokens(nonce)));
        // Only the trusted root and the network address differ from the shipped default.
        var transport = ChatGptOAuthTransport.Configure(Settings(download ? "enabled" : null), (address, token) =>
        {
            listRequests++;
            if (hang) { token.WaitHandle.WaitOne(TimeSpan.FromSeconds(15)); throw new OperationCanceledException(token); }
            return downloads-- > 0 && lists.TryGetValue(address.AbsoluteUri, out var list) ? list : throw new HttpRequestException("No list.");
        });
        Console.SetError(error);
        Console.SetOut(TextWriter.Null);
        var exit = await ChatGptCredentialStore.Run(action, folder, route.Id, route.Model,
            endpoint => server.Reach((SocketsHttpHandler)transport(endpoint), trust), async (authorize, token) =>
            {
                var query = QueryHelpers.ParseQuery(authorize.Query);
                nonce = query["nonce"].ToString();
                if (query["client_id"] != (prior is null ? "dynamic_agent_client" : Client)) throw new Exception("Another client was requested.");
                using var browser = new HttpClient(new SocketsHttpHandler { UseProxy = false });
                using var response = await browser.GetAsync(QueryHelpers.AddQueryString(query["redirect_uri"].ToString(), new Dictionary<string, string?>
                {
                    ["code"] = "synthetic-code", ["client_id"] = Client, ["state"] = foreignState ? "foreign" : query["state"].ToString()
                }), token);
                if (!response.IsSuccessStatusCode) throw new OperationCanceledException();
            });
        var after = Saved();
        return new(exit, error.ToString(), server.Requests, before is not null && after is not null && before.AsSpan().SequenceEqual(after),
            store.ReadSession()?.IssuedClientId == Client,
            Directory.GetFiles(folder, "*.refresh-pending").Length == 1);
    }
    finally
    {
        Console.SetError(screen);
        Console.SetOut(output);
        Directory.Delete(folder, true);
    }
}

string Keys()
{
    var key = issuerKey.ExportParameters(false);
    return JsonSerializer.Serialize(new { keys = new[] { new { kid = "k", kty = "RSA", alg = "RS256", use = "sig",
        n = WebEncoders.Base64UrlEncode(key.Modulus!), e = WebEncoders.Base64UrlEncode(key.Exponent!) } } });
}

string Tokens(string? nonce)
{
    static string Part(object value) => WebEncoders.Base64UrlEncode(JsonSerializer.SerializeToUtf8Bytes(value));
    var seconds = DateTimeOffset.UtcNow.ToUnixTimeSeconds();
    var input = Part(new { alg = "RS256", kid = "k" }) + "." + Part(new { iss = ChatGptRegistration.Issuer, aud = Client,
        sub = "synthetic-user", nonce, iat = seconds - 2, exp = seconds + 300 });
    var signature = issuerKey.SignData(Encoding.ASCII.GetBytes(input), HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
    return JsonSerializer.Serialize(new { access_token = "synthetic-access", refresh_token = "synthetic-refresh", token_type = "Bearer",
        expires_in = 3600, scope = Scopes, id_token = input + "." + WebEncoders.Base64UrlEncode(signature) });
}

static async Task<byte[]?> Downloaded(string answer, bool hold = false)
{
    using var listener = new TcpListener(IPAddress.Loopback, 0);
    listener.Start();
    using var done = new CancellationTokenSource();
    var serving = Task.Run(async () =>
    {
        using var peer = await listener.AcceptTcpClientAsync();
        var stream = peer.GetStream();
        _ = await stream.ReadAsync(new byte[4096]);
        try { await stream.WriteAsync(Encoding.ASCII.GetBytes(answer)); }
        catch (IOException) { return; } // The client gave up first.
        if (hold) try { await Task.Delay(Timeout.Infinite, done.Token); } catch (OperationCanceledException) { }
    });
    using var limit = new CancellationTokenSource(TimeSpan.FromSeconds(1));
    try { return await Task.Run(() => IssuerRevocationLists.Download(new($"http://127.0.0.1:{((IPEndPoint)listener.LocalEndpoint).Port}/a.crl"), limit.Token)); }
    catch (Exception error) when (error is HttpRequestException or IOException or OperationCanceledException) { return null; }
    finally { done.Cancel(); await serving; }
}

internal sealed record Outcome(int Exit, string Error, int Requests, bool Kept, bool SameClient, bool Pending);

/// <summary>A TLS server that answers one JSON document per connection and counts the requests it could read.</summary>
internal sealed class Issuer : IAsyncDisposable
{
    private readonly Pki pki;
    private readonly TcpListener listener = new(IPAddress.Loopback, 0);
    private readonly Task serving;
    private int requests;
    internal int Requests => Volatile.Read(ref requests);

    internal Issuer(Pki pki, X509Certificate2 leaf, Func<string, (HttpStatusCode, string)> answer)
    {
        this.pki = pki;
        listener.Start();
        var context = SslStreamCertificateContext.Create(leaf, [pki.Ca], offline: true);
        serving = Task.Run(async () =>
        {
            while (true)
            {
                TcpClient peer;
                try { peer = await listener.AcceptTcpClientAsync(); }
                catch (Exception error) when (error is SocketException or InvalidOperationException) { return; }
                using (peer)
                    try
                    {
                        await using var stream = new SslStream(peer.GetStream());
                        await stream.AuthenticateAsServerAsync(new SslServerAuthenticationOptions { ServerCertificateContext = context });
                        using var reader = new StreamReader(stream, Encoding.ASCII);
                        if (await reader.ReadLineAsync() is not { } first) continue;
                        Interlocked.Increment(ref requests);
                        var length = 0;
                        while (await reader.ReadLineAsync() is { Length: > 0 } line)
                            if (line.StartsWith("Content-Length:", StringComparison.OrdinalIgnoreCase)) length = int.Parse(line[15..]);
                        if (length != 0) await reader.ReadBlockAsync(new char[length]);
                        var (status, body) = answer(first);
                        await stream.WriteAsync(Encoding.UTF8.GetBytes($"HTTP/1.1 {(int)status} x\r\nContent-Type: application/json\r\n" +
                            $"Content-Length: {Encoding.UTF8.GetByteCount(body)}\r\nConnection: close\r\n\r\n{body}"));
                        await stream.ShutdownAsync();
                    }
                    catch (Exception error) when (error is IOException or AuthenticationException) { }
            }
        });
    }

    internal SocketsHttpHandler Reach(SocketsHttpHandler handler, bool trust)
    {
        if (trust)
        {
            handler.SslOptions.CertificateChainPolicy!.TrustMode = X509ChainTrustMode.CustomRootTrust;
            handler.SslOptions.CertificateChainPolicy.CustomTrustStore.Add(pki.Root);
        }
        handler.ConnectCallback = async (_, token) =>
        {
            var socket = new Socket(SocketType.Stream, ProtocolType.Tcp);
            await socket.ConnectAsync(listener.LocalEndpoint, token);
            return new NetworkStream(socket, ownsSocket: true);
        };
        return handler;
    }

    public async ValueTask DisposeAsync() { listener.Stop(); await serving; }
}

/// <summary>A made-up root, intermediate and server certificates whose issuers publish only revocation lists.</summary>
internal sealed class Pki : IDisposable
{
    internal const string RootList = "http://lists.example.test/root.crl", CaList = "http://lists.example.test/ca.crl";
    internal static readonly string[] OtherAddresses =
        ["https://lists.example.test/ca.crl", "http://lists.example.test:8080/ca.crl", "http://127.0.0.1/ca.crl", "ldap://lists.example.test/ca"];
    private readonly bool elliptic;
    private readonly DateTimeOffset now;
    private readonly List<IDisposable> owned = [];
    internal X509Certificate2 Root { get; }
    internal X509Certificate2 Ca { get; }
    internal X509Certificate2 Impostor { get; }
    internal X509Certificate2 NoListSigner { get; }
    internal X509Certificate2 Leaf { get; }
    internal X509Certificate2 WrongHost { get; }
    internal X509Certificate2 Expired { get; }
    internal X509Certificate2 Unlisted { get; }
    internal X509Certificate2 Elsewhere { get; }
    internal X509Certificate2 ClientOnly { get; }
    internal X509Certificate2 UnderNoListSigner { get; }

    internal Pki(bool elliptic, DateTimeOffset now)
    {
        (this.elliptic, this.now) = (elliptic, now);
        Root = Issue("Synthetic root", null, authority: true);
        Ca = Issue("Synthetic intermediate", Root, [RootList], authority: true);
        Impostor = Issue("Synthetic intermediate", null, authority: true);
        NoListSigner = Issue("Synthetic intermediate without lists", Root, [RootList], authority: true, signsLists: false);
        Leaf = Issue("leaf", Ca, [CaList]);
        WrongHost = Issue("wrong", Ca, [CaList], name: "unrelated.invalid");
        Expired = Issue("expired", Ca, [CaList], ended: true);
        Unlisted = Issue("unlisted", Ca, null);
        Elsewhere = Issue("elsewhere", Ca, OtherAddresses);
        ClientOnly = Issue("client", Ca, [CaList], usage: "1.3.6.1.5.5.7.3.2");
        UnderNoListSigner = Issue("other", NoListSigner, [CaList]);
    }

    internal Dictionary<string, byte[]> Lists() => new() { [CaList] = List(Ca), [RootList] = List(Root) };

    private X509Certificate2 Issue(string subject, X509Certificate2? issuer, string[]? lists = null, bool authority = false, bool signsLists = true,
        string name = "auth.openai.com", string usage = "1.3.6.1.5.5.7.3.1", bool ended = false)
    {
        AsymmetricAlgorithm key = elliptic ? ECDsa.Create(ECCurve.NamedCurves.nistP256) : RSA.Create(2048);
        owned.Add(key);
        var request = key is ECDsa ec ? new CertificateRequest("CN=" + subject, ec, HashAlgorithmName.SHA256)
            : new CertificateRequest("CN=" + subject, (RSA)key, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
        request.CertificateExtensions.Add(new X509BasicConstraintsExtension(authority, false, 0, true));
        request.CertificateExtensions.Add(new X509SubjectKeyIdentifierExtension(request.PublicKey, false));
        request.CertificateExtensions.Add(new X509KeyUsageExtension(authority
            ? X509KeyUsageFlags.KeyCertSign | (signsLists ? X509KeyUsageFlags.CrlSign : 0) : X509KeyUsageFlags.DigitalSignature, true));
        if (!authority)
        {
            var names = new SubjectAlternativeNameBuilder();
            names.AddDnsName(name);
            request.CertificateExtensions.Add(names.Build());
            request.CertificateExtensions.Add(new X509EnhancedKeyUsageExtension([new Oid(usage)], false));
        }
        if (lists is not null) request.CertificateExtensions.Add(CertificateRevocationListBuilder.BuildCrlDistributionPointExtension(lists));
        var from = now.AddDays(-10);
        var until = ended ? now.AddDays(-1) : now.AddDays(authority ? 20 : 10);
        X509Certificate2 certificate;
        if (issuer is null) certificate = request.CreateSelfSigned(from, until);
        else
        {
            var serial = RandomNumberGenerator.GetBytes(16);
            serial[0] |= 0x80; // Needs a leading zero in its encoding.
            using var bare = request.Create(issuer.SubjectName, Signer(issuer), from, until, serial);
            certificate = key is ECDsa own ? bare.CopyWithPrivateKey(own) : bare.CopyWithPrivateKey((RSA)key);
        }
        owned.Add(certificate);
        return certificate;
    }

    private X509SignatureGenerator Signer(X509Certificate2 issuer)
    {
        AsymmetricAlgorithm key = elliptic ? issuer.GetECDsaPrivateKey()! : issuer.GetRSAPrivateKey()!;
        owned.Add(key);
        return key is ECDsa ec ? X509SignatureGenerator.CreateForECDsa(ec) : X509SignatureGenerator.CreateForRSA((RSA)key, RSASignaturePadding.Pkcs1);
    }

    internal byte[] List(X509Certificate2 issuer, X509Certificate2? revoked = null, DateTimeOffset? from = null,
        DateTimeOffset? until = null, string? name = null)
    {
        var builder = new CertificateRevocationListBuilder();
        builder.AddEntry([1, 2, 3], now.AddDays(-2));
        if (revoked is not null) builder.AddEntry(revoked, now.AddDays(-2), X509RevocationReason.KeyCompromise);
        return builder.Build(name is null ? issuer.SubjectName : new X500DistinguishedName(name), Signer(issuer), 1, until ?? now.AddDays(3), HashAlgorithmName.SHA256,
            X509AuthorityKeyIdentifierExtension.CreateFromCertificate(issuer, true, false), from ?? now.AddHours(-1));
    }

    /// <summary>A list of the intermediate with one extension that the platform builder cannot write.</summary>
    internal byte[] Custom((string Id, bool Critical, byte[] Value) extension, bool criticalEntry = false, bool endless = false, bool mixed = false)
    {
        var signer = Signer(Ca);
        var algorithm = signer.GetSignatureAlgorithmIdentifier(HashAlgorithmName.SHA256);
        var list = new AsnWriter(AsnEncodingRules.DER);
        using (list.PushSequence())
        {
            list.WriteInteger(1);
            list.WriteEncodedValue(mixed ? signer.GetSignatureAlgorithmIdentifier(HashAlgorithmName.SHA384) : algorithm);
            list.WriteEncodedValue(Ca.SubjectName.RawData);
            list.WriteUtcTime(now.AddHours(-1));
            if (!endless) list.WriteUtcTime(now.AddDays(3));
            using (list.PushSequence())
            using (list.PushSequence())
            {
                list.WriteInteger(7);
                list.WriteUtcTime(now.AddDays(-2));
                if (criticalEntry) using (list.PushSequence()) Extension(list, ("2.5.29.29", true, [0x30, 0]));
            }
            using (list.PushSequence(new Asn1Tag(TagClass.ContextSpecific, 0)))
            using (list.PushSequence()) Extension(list, extension);
        }
        var signed = list.Encode();
        var outer = new AsnWriter(AsnEncodingRules.DER);
        using (outer.PushSequence())
        {
            outer.WriteEncodedValue(signed);
            outer.WriteEncodedValue(algorithm);
            outer.WriteBitString(signer.SignData(signed, HashAlgorithmName.SHA256));
        }
        return outer.Encode();
    }

    private static void Extension(AsnWriter writer, (string Id, bool Critical, byte[] Value) extension)
    {
        using (writer.PushSequence())
        {
            writer.WriteObjectIdentifier(extension.Id);
            if (extension.Critical) writer.WriteBoolean(true);
            writer.WriteOctetString(extension.Value);
        }
    }

    internal static (string, bool, byte[]) Scope(string address, bool users = false, bool authorities = false, bool reasons = false, bool indirect = false)
    {
        var writer = new AsnWriter(AsnEncodingRules.DER);
        var first = new Asn1Tag(TagClass.ContextSpecific, 0);
        using (writer.PushSequence())
        {
            using (writer.PushSequence(first))
            using (writer.PushSequence(first))
                writer.WriteCharacterString(UniversalTagNumber.IA5String, address, new Asn1Tag(TagClass.ContextSpecific, 6));
            if (users) writer.WriteBoolean(true, new Asn1Tag(TagClass.ContextSpecific, 1));
            if (authorities) writer.WriteBoolean(true, new Asn1Tag(TagClass.ContextSpecific, 2));
            if (reasons) writer.WriteBitString([0x40], 6, new Asn1Tag(TagClass.ContextSpecific, 3));
            if (indirect) writer.WriteBoolean(true, new Asn1Tag(TagClass.ContextSpecific, 4));
        }
        return ("2.5.29.28", true, writer.Encode());
    }

    public void Dispose() { foreach (var item in owned) item.Dispose(); }
}
