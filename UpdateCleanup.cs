using System.IO;
using System.Security.Cryptography;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace RG2.Desktop;

// Run after local UI startup, never during a download, setup, preview or rollback.
internal static class UpdateCleanup
{
    internal const string Inventory = "TwistForge.resources.json";
    private static bool Plain(string path)
    {
        for (string? p = Path.GetFullPath(path); p != null; p = Path.GetDirectoryName(p))
            if ((File.GetAttributes(p) & FileAttributes.ReparsePoint) != 0) return false;
        return true;
    }

    private static void Try(Action job)
    {
        try { job(); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException or JsonException or NotSupportedException)
        {
            // A locked installer can be retried on the next launch.
            System.Diagnostics.Trace.WriteLine("Update cleanup skipped: " + e.GetType().Name);
        }
    }

    internal static void AfterStartup(string profile, string version)
    {
        if (!ReleaseVersion.TryParse(version, out var current, false)) return;
        string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        string app = Path.Combine(local, "Programs", "RG2 Desktop");
        if (string.IsNullOrEmpty(local) ||
            !string.Equals(profile, Path.Combine(local, "RG2 Desktop"), StringComparison.OrdinalIgnoreCase) ||
            !string.Equals(app, Path.TrimEndingDirectorySeparator(AppContext.BaseDirectory), StringComparison.OrdinalIgnoreCase)) return;
        Try(() =>
        {
            var marker = Path.Combine(app, "RG2.install.ini");
            if (!Plain(marker) || !Plain(profile)) return;
            var lines = File.ReadAllLines(marker);
            if (!lines.Contains("AppId=8A0E0E87-2DC8-4E66-857F-E5881EAA379E") || !lines.Contains("Version=" + current)) return;
            PruneDownloads(profile, current);
            ReconcileResources(app, profile, current);
        });
    }

    internal static void PruneDownloads(string profile, ReleaseVersion installed) => Try(() =>
    {
        string cache = Path.Combine(profile, "Updates");
        if (!Directory.Exists(cache) || !Plain(cache)) return;
        foreach (var dir in Directory.GetDirectories(cache))
        {
            string tag = Path.GetFileName(dir);
            if (!ReleaseVersion.TryParse(tag, out var candidate, false) || candidate.CompareTo(installed) > 0) continue;
            Try(() =>
            {
                if (!Plain(dir)) return;
                var pattern = @"\A(?:TwistForge|RG2)-Desktop-" + Regex.Escape(tag) + @"-Setup-x64\.exe(?:\.[0-9a-f]{32}\.part)?\z";
                foreach (string file in Directory.GetFiles(dir))
                    if (Regex.IsMatch(Path.GetFileName(file), pattern))
                        Try(() => { if (Plain(file)) File.Delete(file); });
                if (!Directory.EnumerateFileSystemEntries(dir).Any()) Directory.Delete(dir, false);
            });
        }
    });

    private sealed record Manifest(string Version, Dictionary<string,string> Files);
    private static Manifest? Read(string file)
    {
        if (!File.Exists(file) || !Plain(file) || new FileInfo(file).Length > 4_000_000) return null;
        var m = JsonSerializer.Deserialize<Manifest>(File.ReadAllText(file));
        if (m?.Files == null || !ReleaseVersion.TryParse(m.Version, out _, false) ||
            !m.Files.ContainsKey("index.html") || !m.Files.ContainsKey("catalog.json")) return null;
        var normalized = new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        foreach (var (relative, hash) in m.Files)
        {
            if (hash == null || !Regex.IsMatch(hash, @"\A[0-9A-Fa-f]{64}\z") ||
                relative.Contains('\\') || relative.Contains(':') || relative.Split('/').Any(s =>
                    s.Length == 0 || s.EndsWith('.') || s.EndsWith(' ') || s.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0)
                || !normalized.TryAdd(relative, hash)) return null;
        }
        return new Manifest(m.Version, normalized);
    }

    // Only retire files from an earlier known inventory. Never purge the data tree.
    internal static void ReconcileResources(string app, string profile, ReleaseVersion installed) => Try(() =>
    {
        var data = Path.Combine(app, "data");
        var seen = Path.Combine(profile, Inventory);
        var now = Read(Path.Combine(app, Inventory));
        if (now == null || now.Version != installed.ToString() || !Plain(data) || !Plain(profile)) return;
        var old = Read(seen);
        if (old != null)
        {
            if (!ReleaseVersion.TryParse(old.Version, out var prior, false) || prior.CompareTo(installed) >= 0) return;
            foreach (var (name, hash) in old.Files)
            {
                if (now.Files.ContainsKey(name)) continue;
                string path = Path.GetFullPath(Path.Combine(data, name));
                if (!path.StartsWith(data + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase)
                    || !File.Exists(path) || !Plain(path)) continue;
                using (var stream = File.OpenRead(path))
                    if (!Convert.ToHexString(SHA256.HashData(stream)).Equals(hash, StringComparison.OrdinalIgnoreCase)) continue;
                File.Delete(path);
            }
        }
        if (File.Exists(seen) && !Plain(seen)) return;
        string tmp = seen + "." + Guid.NewGuid().ToString("N") + ".tmp";
        using (var stream = new FileStream(tmp, FileMode.CreateNew, FileAccess.Write))
            JsonSerializer.Serialize(stream, now);
        File.Move(tmp, seen, overwrite: true);
    });
}
