using Avalonia;
using Avalonia.Controls;
using Avalonia.Headless;
using Avalonia.Headless.XUnit;
using Avalonia.Input;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using Avalonia.Threading;
using Avalonia.VisualTree;
using Microsoft.AspNetCore.Builder;
using Microsoft.Extensions.DependencyInjection;
using StreamAssistant.Bridge.Desktop;
using StreamAssistant.Bridge.Devices;
using StreamAssistant.Bridge.Devices.Virtual;
using StreamAssistant.Bridge.Hosting;
using StreamAssistant.Bridge.Protocol;

[assembly: AvaloniaTestApplication(typeof(StreamAssistant.Bridge.Desktop.Tests.TestApp))]

namespace StreamAssistant.Bridge.Desktop.Tests;

public static class TestApp
{
    public static AppBuilder BuildAvaloniaApp() =>
        AppBuilder.Configure<App>().UseSkia().UseHeadless(new AvaloniaHeadlessPlatformOptions { UseHeadlessDrawing = false });
}

/// <summary>A bridge (not listening) with its own settings folder, plus the main window.</summary>
public sealed class DesktopFixture : IDisposable
{
    public DesktopFixture()
    {
        ConfigDir = Path.Combine(Path.GetTempPath(), "sab-desktop-" + Guid.NewGuid().ToString("N"));
        // SAB_TEST_LANGUAGE=en gives English screenshots for the documentation
        Texts.Current = English ? Texts.English : Texts.German;
        Bridge = BridgeHost.Build(["--config-dir", ConfigDir, "--mdns", "false", "--name", English ? "Office PC" : "Testrechner"]);
        Assert.True(BridgeHost.Prepare(Bridge, virtualDecks: true));
        Window = new MainWindow(Bridge.Services) { Width = 760, Height = 900 };
        Window.Show();
    }

    public static bool English => Environment.GetEnvironmentVariable("SAB_TEST_LANGUAGE") == "en";

    public string ConfigDir { get; }

    public WebApplication Bridge { get; }

    public MainWindow Window { get; }

    public VirtualDecks Decks => Bridge.Services.GetRequiredService<VirtualDecks>();

    public T Find<T>(string name) where T : Control =>
        Window.GetVisualDescendants().OfType<T>().First(c => c.Name == name);

    public static void Flush() => Dispatcher.UIThread.RunJobs();

    /// <summary>Saves what the window shows, for looking at it.</summary>
    public void Screenshot(string name)
    {
        Flush();
        var frame = Window.CaptureRenderedFrame();
        var dir = Path.Combine(AppContext.BaseDirectory, "screenshots");
        Directory.CreateDirectory(dir);
        frame?.Save(Path.Combine(dir, name + ".png"), new PngBitmapEncoderOptions());
    }

    public void Dispose()
    {
        Window.Close();
        ((IDisposable)Bridge).Dispose();
        try
        {
            Directory.Delete(ConfigDir, recursive: true);
        }
        catch (IOException)
        {
        }
    }
}

public sealed class WindowTests
{
    /// <summary>A key image as Home Assistant would send it (here PNG, the window decodes either).</summary>
    private static byte[] KeyImage(string text, string color)
    {
        var size = new PixelSize(144, 144);
        using var target = new RenderTargetBitmap(size);
        using (var context = target.CreateDrawingContext())
        {
            context.FillRectangle(new SolidColorBrush(Color.Parse(color)), new Rect(0, 0, 144, 144));
            var formatted = new FormattedText(text, System.Globalization.CultureInfo.InvariantCulture, FlowDirection.LeftToRight,
                Typeface.Default, 24, Brushes.White);
            context.DrawText(formatted, new Point((144 - formatted.Width) / 2, (144 - formatted.Height) / 2));
        }
        using var stream = new MemoryStream();
        target.Save(stream, new PngBitmapEncoderOptions());
        return stream.ToArray();
    }

    [AvaloniaFact]
    public void Empty_window_shows_status_code_and_hint()
    {
        using var app = new DesktopFixture();
        DesktopFixture.Flush();

        Assert.Contains(Texts.Current.NeverPaired, app.Window.StatusText);
        var pairing = app.Bridge.Services.GetRequiredService<PairingService>();
        Assert.Equal($"{pairing.Code[..3]} {pairing.Code[3..]}", app.Window.CodeText);
        Assert.NotNull(app.Find<TextBlock>("noDecks"));
        Assert.NotNull(app.Window.Icon);
        app.Screenshot("01-empty");
    }

    [AvaloniaFact]
    public void Adding_a_deck_through_the_form_offers_it_to_home_assistant_and_stores_it()
    {
        using var app = new DesktopFixture();
        var added = new List<string>();
        app.Bridge.Services.GetRequiredService<DeviceManager>().Added += d => added.Add(d.Info.Id);

        app.Find<Button>("openAddForm").RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));
        DesktopFixture.Flush();
        app.Find<TextBox>("deckName").Text = "Büro Monitor";
        app.Find<NumericUpDown>("deckCols").Value = 4;
        app.Find<NumericUpDown>("deckRows").Value = 2;
        app.Screenshot("02-add-form");
        app.Find<Button>("addDeck").RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));
        DesktopFixture.Flush();

        var deck = Assert.Single(app.Decks.Decks);
        Assert.Equal("Büro Monitor", deck.Info.Name);
        Assert.Equal((4, 2), (deck.Info.Capabilities.Keys!.Cols, deck.Info.Capabilities.Keys.Rows));
        Assert.Equal(144, deck.Info.Capabilities.Keys.ImageWidth);
        Assert.Equal([deck.Info.Id], added);
        Assert.Single(app.Window.DeckViews);
        Assert.Contains("Büro Monitor", File.ReadAllText(Path.Combine(app.ConfigDir, "bridge.json")));
    }

    [AvaloniaFact]
    public async Task Key_images_brightness_and_presses()
    {
        using var app = new DesktopFixture();
        var deck = app.Decks.Add(DesktopFixture.English ? "Kitchen" : "Küche", 5, 3);
        DesktopFixture.Flush();
        var view = Assert.Single(app.Window.DeckViews);

        string[] labels = DesktopFixture.English ? ["Light", "Blinds", "Scene", "Music", "Heating"] : ["Licht", "Rollo", "Szene", "Musik", "Heizung"];
        string[] colors = ["#f2b134", "#2b2b2b", "#2f6fb0", "#1e4d3a", "#8a3b2b"];
        for (var key = 0; key < 15; key++)
        {
            await deck.SetKeyImageAsync(key, "jpeg", KeyImage(labels[key % 5], colors[key % 5]), CancellationToken.None);
        }
        await deck.SetKeyColorAsync(14, "#000000", CancellationToken.None);
        DesktopFixture.Flush();
        Assert.NotNull(view.KeyImage(0));
        Assert.Null(view.KeyImage(14));
        app.Screenshot("03-deck");

        await deck.SetBrightnessAsync(30, CancellationToken.None);
        DesktopFixture.Flush();
        Assert.Equal(0.3, view.KeyOpacity, 3);
        await deck.SetBrightnessAsync(100, CancellationToken.None);
        DesktopFixture.Flush();

        var presses = new List<(int Key, bool Pressed)>();
        deck.Input += (_, input) =>
        {
            if (input is KeyInput key)
            {
                presses.Add((key.Key, key.Pressed));
            }
        };
        var key7 = app.Find<Border>("key7");
        var center = key7.TranslatePoint(new Point(key7.Bounds.Width / 2, key7.Bounds.Height / 2), app.Window)!.Value;
        app.Window.MouseDown(center, MouseButton.Left);
        DesktopFixture.Flush();
        app.Window.MouseUp(center, MouseButton.Left);
        DesktopFixture.Flush();
        Assert.Equal([(7, true), (7, false)], presses);
    }

    [AvaloniaFact]
    public void Removing_needs_a_second_click()
    {
        using var app = new DesktopFixture();
        app.Decks.Add("Weg damit", 3, 2);
        DesktopFixture.Flush();
        var view = Assert.Single(app.Window.DeckViews);
        var remove = view.GetVisualDescendants().OfType<Button>().First();

        remove.RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));
        DesktopFixture.Flush();
        Assert.Single(app.Decks.Decks);
        remove.RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));
        DesktopFixture.Flush();
        Assert.Empty(app.Decks.Decks);
        Assert.Empty(app.Window.DeckViews);
    }

    [AvaloniaFact]
    public void Decks_survive_a_restart()
    {
        string dir;
        string id;
        using (var first = new DesktopFixture())
        {
            id = first.Decks.Add("Bleibt", 2, 2).Info.Id;
            dir = first.ConfigDir;
            // Keep the folder: dispose the bridge without the fixture's cleanup
            ((IDisposable)first.Bridge).Dispose();
            var again = BridgeHost.Build(["--config-dir", dir, "--mdns", "false"]);
            Assert.True(BridgeHost.Prepare(again, virtualDecks: true));
            var decks = again.Services.GetRequiredService<VirtualDecks>().Decks;
            Assert.Equal(id, Assert.Single(decks).Info.Id);
            Assert.NotNull(again.Services.GetRequiredService<DeviceManager>().Get(id));
            ((IDisposable)again).Dispose();
        }
    }

    [AvaloniaFact]
    public async Task Dials_and_touch_strip()
    {
        using var app = new DesktopFixture();
        var deck = app.Decks.Add("Plus", 4, 2, dials: 4);
        DesktopFixture.Flush();
        var view = Assert.Single(app.Window.DeckViews);
        Assert.Equal(800, deck.Info.Capabilities.Touch!.Width);

        string[] labels = DesktopFixture.English ? ["Light", "Volume", "Blinds", "Heating"] : ["Licht", "Lautst.", "Rollo", "Heizung"];
        for (var key = 0; key < 8; key++)
        {
            await deck.SetKeyImageAsync(key, "jpeg", KeyImage(labels[key % 4], "#2b2b2b"), CancellationToken.None);
        }
        for (var dial = 0; dial < 4; dial++)
        {
            await deck.SetTouchImageAsync(dial * 200, 0, 200, 100, "jpeg", KeyImage(labels[dial], "#1e4d3a"), CancellationToken.None);
        }
        await deck.SetTouchImageAsync(0, 0, 200, 100, "jpeg", new byte[] { 1, 2, 3 }, CancellationToken.None); // broken: left empty
        DesktopFixture.Flush();
        Assert.Equal(3, view.TouchImageCount);
        app.Screenshot("05-dials");

        var inputs = new List<DeviceInput>();
        deck.Input += (_, input) => inputs.Add(input);
        app.Find<Button>("right1").RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));
        app.Find<Button>("left2").RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));

        Point Center(Control control) =>
            control.TranslatePoint(new Point(control.Bounds.Width / 2, control.Bounds.Height / 2), app.Window)!.Value;
        var knob = Center(app.Find<Avalonia.Controls.Shapes.Ellipse>("knob0"));
        app.Window.MouseDown(knob, MouseButton.Left);
        DesktopFixture.Flush();
        app.Window.MouseUp(knob, MouseButton.Left);
        DesktopFixture.Flush();
        app.Window.MouseWheel(knob, new Vector(0, -1));
        DesktopFixture.Flush();

        var strip = app.Find<Canvas>("strip");
        var left = strip.TranslatePoint(new Point(250, 50), app.Window)!.Value;
        var right = strip.TranslatePoint(new Point(750, 50), app.Window)!.Value;
        app.Window.MouseDown(left, MouseButton.Left);
        DesktopFixture.Flush();
        app.Window.MouseUp(left, MouseButton.Left);
        DesktopFixture.Flush();
        app.Window.MouseDown(left, MouseButton.Left);
        app.Window.MouseMove(right);
        app.Window.MouseUp(right, MouseButton.Left);
        DesktopFixture.Flush();

        Assert.Equal(new DialInput(1, 1), inputs[0]);
        Assert.Equal(new DialInput(2, -1), inputs[1]);
        Assert.Equal(new DialPressInput(0, true), inputs[2]);
        Assert.Equal(new DialPressInput(0, false), inputs[3]);
        Assert.Equal(new DialInput(0, 1), inputs[4]);
        var tap = Assert.IsType<TouchInput>(inputs[5]);
        Assert.Equal(TouchInput.Tap, tap.Kind);
        Assert.InRange(tap.X, 240, 260);
        var swipe = Assert.IsType<TouchInput>(inputs[6]);
        Assert.Equal(TouchInput.Swipe, swipe.Kind);
        Assert.InRange(swipe.X2!.Value, 740, 760);
    }
}

public sealed class TrayTests
{
    private static void Click(NativeMenuItem item) => ((INativeMenuItemExporterEventsImplBridge)item).RaiseClicked();

    [AvaloniaFact]
    public void Menu_opens_the_window_the_status_page_and_quits()
    {
        using var app = new DesktopFixture();
        var shown = 0;
        var quit = 0;
        var opened = new List<string>();
        using var tray = new Tray(app.Bridge.Services, () => shown++, () => quit++, opened.Add);

        Click(tray.OpenItem);
        Click(tray.StatusItem);
        Click(tray.QuitItem);

        Assert.Equal((1, 1), (shown, quit));
        Assert.Equal(["http://localhost:5390/"], opened);
        Assert.Equal(tray.StatusUrl, opened[0]);
        Assert.NotNull(tray.Icon.Icon);
        Assert.Equal(4, tray.Icon.Menu!.Items.Count);
        Assert.Equal([Texts.Current.TrayOpen, Texts.Current.TrayStatusPage, Texts.Current.TrayQuit],
            new[] { tray.OpenItem, tray.StatusItem, tray.QuitItem }.Select(i => i.Header));
    }

    [AvaloniaFact]
    public void Tooltip_follows_the_connection_state()
    {
        using var app = new DesktopFixture();
        using var tray = new Tray(app.Bridge.Services, () => { }, () => { });
        var server = app.Bridge.Services.GetRequiredService<BridgeServer>();

        Assert.StartsWith(server.Name, tray.ToolTip);
        Assert.EndsWith(Texts.Current.NeverPaired, tray.ToolTip);

        // Pairing changes the state; the tooltip follows on the UI thread
        var pairing = app.Bridge.Services.GetRequiredService<PairingService>();
        pairing.TryPair(pairing.Code, "Home Assistant", out _);
        DesktopFixture.Flush();
        Assert.EndsWith(Texts.Current.NotConnected, tray.ToolTip);
    }

    [AvaloniaFact]
    public void Closing_hides_only_when_the_user_closes_with_a_tray()
    {
        Assert.True(MainWindow.ShouldHide(true, WindowCloseReason.WindowClosing, programmatic: false));
        Assert.False(MainWindow.ShouldHide(false, WindowCloseReason.WindowClosing, programmatic: false));
        Assert.False(MainWindow.ShouldHide(true, WindowCloseReason.WindowClosing, programmatic: true));
        Assert.False(MainWindow.ShouldHide(true, WindowCloseReason.OSShutdown, programmatic: false));

        using var app = new DesktopFixture();
        app.Window.HideOnClose = true;
        app.Window.Hide();
        Assert.False(app.Window.IsVisible);
        app.Window.WindowState = WindowState.Minimized;
        app.Window.ShowFromTray();
        Assert.True(app.Window.IsVisible);
        Assert.Equal(WindowState.Normal, app.Window.WindowState);
        app.Window.ShowFromTray();
        Assert.True(app.Window.IsVisible);

        // Quitting from the tray closes it for real, although HideOnClose is set
        var closed = false;
        app.Window.Closed += (_, _) => closed = true;
        app.Window.Close();
        Assert.True(closed);
    }
}
