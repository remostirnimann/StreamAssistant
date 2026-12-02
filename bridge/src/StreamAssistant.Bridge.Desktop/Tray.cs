using System.Diagnostics;
using System.Diagnostics.CodeAnalysis;
using Avalonia.Controls;
using Avalonia.Threading;
using Microsoft.Extensions.DependencyInjection;
using StreamAssistant.Bridge.Configuration;
using StreamAssistant.Bridge.Protocol;

namespace StreamAssistant.Bridge.Desktop;

/// <summary>
/// The bridge's icon in the notification area (menu bar on macOS): shows the connection
/// state, opens the window or the status page, and quits the bridge.
/// </summary>
public sealed class Tray : IDisposable
{
    private readonly BridgeServer _server;
    private readonly PairingService _pairing;
    private readonly Texts _texts = Texts.Current;
    private readonly Action<string> _openUrl;

    public Tray(IServiceProvider services, Action show, Action quit, Action<string>? openUrl = null)
    {
        _server = services.GetRequiredService<BridgeServer>();
        _pairing = services.GetRequiredService<PairingService>();
        var options = services.GetRequiredService<BridgeOptions>();
        _openUrl = openUrl ?? OpenInBrowser;
        StatusUrl = $"http://localhost:{options.Port}/";

        OpenItem = new NativeMenuItem(_texts.TrayOpen);
        OpenItem.Click += (_, _) => show();
        StatusItem = new NativeMenuItem(_texts.TrayStatusPage);
        StatusItem.Click += (_, _) => _openUrl(StatusUrl);
        QuitItem = new NativeMenuItem(_texts.TrayQuit);
        QuitItem.Click += (_, _) => quit();
        Icon = new TrayIcon
        {
            Icon = App.Icon,
            Menu = new NativeMenu { Items = { OpenItem, StatusItem, new NativeMenuItemSeparator(), QuitItem } },
        };
        Icon.Clicked += (_, _) => show();

        _server.ClientChanged += OnStateChanged;
        _pairing.Changed += OnStateChanged;
        UpdateToolTip();
    }

    public TrayIcon Icon { get; }

    public NativeMenuItem OpenItem { get; }

    public NativeMenuItem StatusItem { get; }

    public NativeMenuItem QuitItem { get; }

    /// <summary>The bridge's status page; it shows the pairing code to this computer.</summary>
    public string StatusUrl { get; }

    public string ToolTip => Icon.ToolTipText ?? "";

    private void OnStateChanged() => Dispatcher.UIThread.Post(UpdateToolTip);

    private void UpdateToolTip() =>
        Icon.ToolTipText = $"{_server.Name} · {_texts.HomeAssistant}: {MainWindow.ConnectionState(_texts, _server, _pairing)}";

    [ExcludeFromCodeCoverage(Justification = "Starts the system's browser")]
    private static void OpenInBrowser(string url) =>
        Process.Start(new ProcessStartInfo(url) { UseShellExecute = true })?.Dispose();

    public void Dispose()
    {
        _server.ClientChanged -= OnStateChanged;
        _pairing.Changed -= OnStateChanged;
        Icon.Dispose();
    }
}
