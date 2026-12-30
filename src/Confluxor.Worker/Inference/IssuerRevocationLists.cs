using System.Formats.Asn1;
using System.Net.Security;
using System.Numerics;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;

namespace Confluxor.Worker.Inference;

/// <summary>
/// Answers revocation where the platform leaves it unknown, as macOS does for issuers without OCSP. Every other
/// platform refusal stands. A missing, stale, foreign or unreadable list refuses the connection before its request.
/// </summary>
internal static class IssuerRevocationLists
{
    internal const int MaximumBytes = 8 * 1024 * 1024;
    private const int MaximumAddresses = 4;
    private static readonly TimeSpan Limit = TimeSpan.FromSeconds(5);
    private static readonly Asn1Tag First = new(TagClass.ContextSpecific, 0, true);

    internal static void Apply(SslClientAuthenticationOptions options, Func<Uri, CancellationToken, byte[]>? download = null) =>
        options.RemoteCertificateValidationCallback = (_, _, chain, errors) => errors == SslPolicyErrors.None ||
            errors == SslPolicyErrors.RemoteCertificateChainErrors && chain is not null &&
            OnlyRevocationUnknown(chain) && Current(chain, download ?? Download);

    private static bool OnlyRevocationUnknown(X509Chain chain) => chain.ChainStatus.Length != 0 && chain.ChainStatus.All(entry =>
        entry.Status != X509ChainStatusFlags.NoError &&
        (entry.Status & ~(X509ChainStatusFlags.RevocationStatusUnknown | X509ChainStatusFlags.OfflineRevocation)) == 0);

    private static bool Current(X509Chain refused, Func<Uri, CancellationToken, byte[]> download)
    {
        using var limit = new CancellationTokenSource(Limit);
        // Everything except revocation must hold by itself, under the same policy.
        using var chain = new X509Chain { ChainPolicy = refused.ChainPolicy.Clone() };
        chain.ChainPolicy.RevocationMode = X509RevocationMode.NoCheck;
        if (refused.ChainElements.Count == 0 || !chain.Build(refused.ChainElements[0].Certificate) || chain.ChainElements.Count < 2)
            return false;
        for (var i = 0; i < chain.ChainElements.Count - 1; i++)
            if (!NotRevoked(chain.ChainElements[i].Certificate, chain.ChainElements[i + 1].Certificate, download, limit.Token))
                return false;
        return true;
    }

    private static bool NotRevoked(X509Certificate2 certificate, X509Certificate2 issuer,
        Func<Uri, CancellationToken, byte[]> download, CancellationToken token)
    {
        try
        {
            foreach (var address in Addresses(certificate))
            {
                byte[] list;
                try { list = download(address, token); }
                catch (Exception error) when (error is HttpRequestException or IOException or OperationCanceledException) { continue; }
                return Covers(list, address, certificate, issuer, DateTimeOffset.UtcNow);
            }
        }
        catch (Exception error) when (error is AsnContentException or CryptographicException) { }
        return false;
    }

    /// <summary>The plain HTTP addresses the certificate names for its issuer's own complete list.</summary>
    private static List<Uri> Addresses(X509Certificate2 certificate)
    {
        List<Uri> found = [];
        if (certificate.Extensions.SingleOrDefault(e => e.Oid?.Value == "2.5.29.31") is not { } extension) return found;
        var points = Whole(extension.RawData);
        while (points.HasData)
        {
            var point = points.ReadSequence();
            if (!point.HasData || point.PeekTag() != First) continue;
            var names = Names(point.ReadSequence(First));
            if (point.HasData) continue; // Limited reasons, or a list signed by someone else.
            foreach (var name in names)
                if (found.Count < MaximumAddresses && Uri.TryCreate(name, UriKind.Absolute, out var address) &&
                    address is { Scheme: "http", IsDefaultPort: true, HostNameType: UriHostNameType.Dns, UserInfo.Length: 0, Fragment.Length: 0 })
                    found.Add(address);
        }
        return found;
    }

    private static List<string> Names(AsnReader point)
    {
        List<string> names = [];
        if (point.PeekTag() != First) return names;
        var general = point.ReadSequence(First);
        while (general.HasData)
        {
            var uri = new Asn1Tag(TagClass.ContextSpecific, 6);
            if (general.PeekTag() == uri) names.Add(general.ReadCharacterString(UniversalTagNumber.IA5String, uri));
            else general.ReadEncodedValue();
        }
        return names;
    }

    /// <summary>Whether this list is the issuer's own, current, applies to the certificate and does not name it.</summary>
    internal static bool Covers(byte[] der, Uri address, X509Certificate2 certificate, X509Certificate2 issuer, DateTimeOffset now)
    {
        var outer = Whole(der);
        var signed = outer.PeekEncodedValue();
        var list = outer.ReadSequence();
        var algorithm = outer.ReadEncodedValue();
        var signature = outer.ReadBitString(out var unused);
        outer.ThrowIfNotEmpty();
        if (unused != 0 || !Signed(signed.Span, algorithm, signature, issuer)) return false;

        if (list.ReadInteger() != 1 || !list.ReadEncodedValue().Span.SequenceEqual(algorithm.Span)) return false;
        var name = list.ReadEncodedValue().Span;
        if (!name.SequenceEqual(issuer.SubjectName.RawData) || !name.SequenceEqual(certificate.IssuerName.RawData)) return false;
        if (Time(list) > now || Time(list) <= now) return false;

        if (list.HasData && list.PeekTag().HasSameClassAndValue(Asn1Tag.Sequence))
        {
            var serial = new BigInteger(certificate.SerialNumberBytes.Span, isBigEndian: true);
            var entries = list.ReadSequence();
            while (entries.HasData)
            {
                var entry = entries.ReadSequence();
                if (entry.ReadInteger() == serial) return false;
                Time(entry);
                if (entry.HasData && Extensions(entry.ReadSequence()).Any(e => e.Critical)) return false;
            }
        }
        if (!list.HasData) return false;
        var extensions = Extensions(list.ReadSequence(First).ReadSequence());
        list.ThrowIfNotEmpty();
        foreach (var (id, critical, value) in extensions)
            if (id == "2.5.29.28" ? !InScope(value, address, certificate) : critical || id == "2.5.29.27") return false;
        return true;
    }

    private static bool Signed(ReadOnlySpan<byte> data, ReadOnlyMemory<byte> algorithm, byte[] signature, X509Certificate2 issuer)
    {
        if (issuer.Extensions.OfType<X509KeyUsageExtension>().SingleOrDefault() is { } usage &&
            !usage.KeyUsages.HasFlag(X509KeyUsageFlags.CrlSign)) return false;
        var id = new AsnReader(algorithm, AsnEncodingRules.DER).ReadSequence().ReadObjectIdentifier();
        HashAlgorithmName? hash = id switch
        {
            "1.2.840.113549.1.1.11" or "1.2.840.10045.4.3.2" => HashAlgorithmName.SHA256,
            "1.2.840.113549.1.1.12" or "1.2.840.10045.4.3.3" => HashAlgorithmName.SHA384,
            "1.2.840.113549.1.1.13" or "1.2.840.10045.4.3.4" => HashAlgorithmName.SHA512,
            _ => null
        };
        if (hash is not { } digest) return false;
        if (id.StartsWith("1.2.840.10045.", StringComparison.Ordinal))
        {
            using var ecdsa = issuer.GetECDsaPublicKey();
            return ecdsa?.VerifyData(data, signature, digest, DSASignatureFormat.Rfc3279DerSequence) == true;
        }
        using var rsa = issuer.GetRSAPublicKey();
        return rsa?.VerifyData(data, signature, digest, RSASignaturePadding.Pkcs1) == true;
    }

    /// <summary>A partitioned list must name the address it came from and include this kind of certificate.</summary>
    private static bool InScope(byte[] value, Uri address, X509Certificate2 certificate)
    {
        var scope = Whole(value);
        if (scope.HasData && scope.PeekTag() == First &&
            !Names(scope.ReadSequence(First)).Any(name => Uri.TryCreate(name, UriKind.Absolute, out var named) && named == address)) return false;
        var authority = certificate.Extensions.OfType<X509BasicConstraintsExtension>().SingleOrDefault()?.CertificateAuthority == true;
        while (scope.HasData)
        {
            var tag = scope.PeekTag();
            if (tag.TagClass != TagClass.ContextSpecific || tag.TagValue is not (1 or 2) ||
                scope.ReadBoolean(tag) && authority != (tag.TagValue == 2)) return false;
        }
        return true;
    }

    private static List<(string Id, bool Critical, byte[] Value)> Extensions(AsnReader reader)
    {
        List<(string, bool, byte[])> found = [];
        while (reader.HasData)
        {
            var extension = reader.ReadSequence();
            var id = extension.ReadObjectIdentifier();
            var critical = extension.PeekTag().HasSameClassAndValue(Asn1Tag.Boolean) && extension.ReadBoolean();
            found.Add((id, critical, extension.ReadOctetString()));
            extension.ThrowIfNotEmpty();
        }
        return found;
    }

    private static DateTimeOffset Time(AsnReader reader) => reader.PeekTag().HasSameClassAndValue(Asn1Tag.UtcTime)
        ? reader.ReadUtcTime() : reader.ReadGeneralizedTime();

    private static AsnReader Whole(byte[] der)
    {
        var reader = new AsnReader(der, AsnEncodingRules.DER);
        var content = reader.ReadSequence();
        reader.ThrowIfNotEmpty();
        return content;
    }

    /// <summary>The list is public and signed by its issuer, so plain HTTP is enough. No proxy, redirect or stored copy.</summary>
    internal static byte[] Download(Uri address, CancellationToken token)
    {
        using var client = new HttpClient(new SocketsHttpHandler
        {
            AllowAutoRedirect = false, UseProxy = false, UseCookies = false, MaxResponseHeadersLength = 16, ActivityHeadersPropagator = null
        }) { MaxResponseContentBufferSize = MaximumBytes, Timeout = Timeout.InfiniteTimeSpan };
        using var request = new HttpRequestMessage(HttpMethod.Get, address);
        using var response = client.Send(request, token);
        if (response.StatusCode != System.Net.HttpStatusCode.OK) throw new HttpRequestException("The revocation list is unavailable.");
        return response.Content.ReadAsByteArrayAsync(token).GetAwaiter().GetResult();
    }
}
