using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Windows;

namespace RG2.Desktop;

public partial class App : Application
{
    // Inno Setup uses the same mutex to protect upgrades and uninstall.
    private Mutex? applicationMutex;

    protected override void OnStartup(StartupEventArgs e)
    {
        string name = @"Local\RG2.Desktop.8A0E0E87-2DC8-4E66-857F-E5881EAA379E";
        string? isolated = Environment.GetEnvironmentVariable("RG2_DESKTOP_DATA_DIRECTORY");
#if COURSE_PREVIEW
        if (string.IsNullOrWhiteSpace(isolated))
        {
            isolated = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "TwistForge", "Course Lab");
            Environment.SetEnvironmentVariable("RG2_DESKTOP_DATA_DIRECTORY", isolated);
        }
#endif
        if (!string.IsNullOrWhiteSpace(isolated) && Path.IsPathFullyQualified(isolated))
            name += "." + Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(Path.GetFullPath(isolated).ToUpperInvariant())))[..16];
        applicationMutex = new Mutex(false, name, out bool created);
        if (!created)
        {
            MessageBox.Show("TwistForge уже запущен. Открой его окно на панели задач.", "TwistForge", MessageBoxButton.OK, MessageBoxImage.Information);
            Shutdown();
            return;
        }
        base.OnStartup(e);
    }

    protected override void OnExit(ExitEventArgs e)
    {
        applicationMutex?.Dispose();
        base.OnExit(e);
    }
}
