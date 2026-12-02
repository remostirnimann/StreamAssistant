using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.ApplicationLifetimes;
using Avalonia.Layout;
using Avalonia.Styling;
using Avalonia.Themes.Fluent;

namespace StreamAssistant.Bridge.Desktop;

public sealed class App : Application
{
    /// <summary>The running bridge's services; null when it could not start.</summary>
    public static IServiceProvider? Services { get; set; }

    public static string? StartupError { get; set; }

    /// <summary>Start with the window hidden in the tray (--minimized, for starting at login).</summary>
    public static bool StartMinimized { get; set; }

    /// <summary>
    /// Closing the window keeps the bridge running in the tray on Windows and macOS. Linux
    /// desktops do not all show tray icons, so there closing the window quits.
    /// </summary>
    public static bool HideToTray => OperatingSystem.IsWindows() || OperatingSystem.IsMacOS();


    /// <summary>The bridge's icon for the windows (scripts/make_brand.py draws it).</summary>
    public static WindowIcon Icon => new(typeof(App).Assembly.GetManifestResourceStream("bridge.png")!);

    public override void Initialize()
    {
        Styles.Add(new FluentTheme());
        RequestedThemeVariant = ThemeVariant.Default;
    }

    public override void OnFrameworkInitializationCompleted()
    {
        if (ApplicationLifetime is IClassicDesktopStyleApplicationLifetime desktop)
        {
            if (Services is null)
            {
                desktop.MainWindow = ErrorWindow(StartupError ?? "?");
            }
            else
            {
                var window = new MainWindow(Services) { HideOnClose = HideToTray };
                var tray = new Tray(Services, window.ShowFromTray, () =>
                {
                    window.Close();
                    desktop.Shutdown();
                });
                TrayIcon.SetIcons(this, [tray.Icon]);
                desktop.Exit += (_, _) => tray.Dispose();
                if (StartMinimized && HideToTray)
                {
                    // The lifetime would show its main window; this one appears from the tray
                    desktop.ShutdownMode = ShutdownMode.OnExplicitShutdown;
                }
                else
                {
                    desktop.MainWindow = window;
                }
            }
        }
        base.OnFrameworkInitializationCompleted();
    }

    private static Window ErrorWindow(string message) => new()
    {
        Title = "Stream Assistant Bridge",
        Icon = Icon,
        Width = 420,
        Height = 160,
        WindowStartupLocation = WindowStartupLocation.CenterScreen,
        Content = new TextBlock
        {
            Text = message,
            TextWrapping = Avalonia.Media.TextWrapping.Wrap,
            Margin = new Thickness(24),
            VerticalAlignment = VerticalAlignment.Center,
        },
    };
}
