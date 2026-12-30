using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using Confluxor.Worker.Transport;

namespace Confluxor.Worker.Inference;

internal static class ChatGptOAuthTransport
{
    private const string Prefix = "CONFLUXOR_CHATGPT_OAUTH_";
    private static readonly Uri Discovery = new(ChatGptRegistration.Issuer + "/.well-known/openid-configuration");

    internal static Func<Uri, HttpMessageHandler> Configure(Func<string, string?> setting,
        Func<Uri, CancellationToken, byte[]>? revocationLists = null)
    {
        var root = setting(Prefix + "TRUST_ANCHOR_DER");
        var rootHash = setting(Prefix + "TRUST_ANCHOR_SHA256");
        var crl = setting(Prefix + "CRL_BUNDLE_PEM");
        var crlHash = setting(Prefix + "CRL_BUNDLE_SHA256");
        var download = setting(Prefix + "CRL_DOWNLOAD");
        if (download is not null &&
            (download != "enabled" || root is not null || rootHash is not null || crl is not null || crlHash is not null))
            throw new InvalidOperationException("OAuth list download accepts only 'enabled', without a pinned trust profile.");
        if (root is null && rootHash is null && crl is null && crlHash is null)
            return download is null ? NativeInferenceRoute.Transport : endpoint =>
            {
                var platform = NativeInferenceRoute.Transport(endpoint);
                IssuerRevocationLists.Apply(platform.SslOptions, revocationLists);
                return platform;
            };

        var rootBytes = ReadPinned(root, rootHash, 32 * 1024);
        var crlBytes = ReadPinned(crl, crlHash, 8 * 1024 * 1024);
        using var certificate = X509CertificateLoader.LoadCertificate(rootBytes);
        if (!certificate.SubjectName.RawData.AsSpan().SequenceEqual(certificate.IssuerName.RawData) ||
            certificate.Extensions.OfType<X509BasicConstraintsExtension>().SingleOrDefault()?.CertificateAuthority != true ||
            certificate.Extensions.OfType<X509KeyUsageExtension>().SingleOrDefault()?.KeyUsages
                .HasFlag(X509KeyUsageFlags.KeyCertSign) != true)
            throw new InvalidOperationException("The OAuth trust anchor must be the pinned root certificate.");
        var hybrid = HybridCurlTransport.RequireConfigured();
        hybrid.RequireRevocationSupport();
        return endpoint =>
        {
            if (endpoint != ChatGptRegistration.TokenEndpoint && endpoint != ChatGptRegistration.KeysEndpoint &&
                endpoint != Discovery && endpoint != ChatGptRegistration.ModelsEndpoint)
                throw new InvalidOperationException("The request is outside the approved OAuth endpoints.");
            var maximumResponse = endpoint == ChatGptRegistration.ModelsEndpoint
                ? ChatGptRegistration.ModelCatalogMaximumBytes : ChatGptRegistration.OAuthDocumentMaximumBytes;
            return hybrid.HandlerWithRevocation(uri => uri == endpoint, rootBytes, crlBytes, maximumResponse);
        };
    }

    internal static byte[] ReadPinned(string? path, string? hash, int maximumBytes)
    {
        if (path is null || !Path.IsPathFullyQualified(path) || Path.GetFullPath(path) != path ||
            hash is not { Length: 64 } || !hash.All(char.IsAsciiHexDigit))
            throw new InvalidOperationException("OAuth trust inputs require exact paths and SHA-256 pins.");
        for (var directory = new DirectoryInfo(Path.GetDirectoryName(path)!); directory is not null; directory = directory.Parent)
            if (!directory.Exists || (directory.Attributes & FileAttributes.ReparsePoint) != 0)
                throw new InvalidOperationException("The OAuth trust path is not canonical.");
        if ((File.GetAttributes(path) & (FileAttributes.ReparsePoint | FileAttributes.Directory | FileAttributes.Device)) != 0)
            throw new InvalidOperationException("The OAuth trust input must be a regular file.");
        using var input = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read);
        if (input.Length <= 0 || input.Length > maximumBytes)
            throw new InvalidOperationException("The OAuth trust input is missing or exceeds its limit.");
        var data = new byte[(int)input.Length];
        input.ReadExactly(data);
        if (input.ReadByte() != -1 || !CryptographicOperations.FixedTimeEquals(SHA256.HashData(data), Convert.FromHexString(hash)))
            throw new InvalidOperationException("The OAuth trust input does not match its pin.");
        return data;
    }
}
