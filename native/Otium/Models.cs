using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Text.Json.Serialization;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Media;
using Microsoft.UI.Xaml.Media.Imaging;

namespace Otium;

public sealed partial class Row : INotifyPropertyChanged
{
    public string Title { get; set; } = "";
    [JsonPropertyName("note")] public string Hint { get; set; } = "";
    public string Shape { get; set; } = "tall";
    public string? More { get; set; }
    public bool Near { get; set; }                      // the same story: its series, its add-ons
    public List<Tile> Tiles { get; set; } = [];
    ObservableCollection<Tile>? live;
    [JsonIgnore] public ObservableCollection<Tile> Live => live ??= [.. Tiles];      // what is on the screen; it changes in place
    public void Take(Row r) { if (ReferenceEquals(r, this)) return; (Hint, More) = (r.Hint, r.More); Merge.Tiles(Live, r.Tiles); Tiles = [.. Live]; PropertyChanged?.Invoke(this, new(nameof(Hint))); }
    public event PropertyChangedEventHandler? PropertyChanged;
    public const double Around = 52;                    // its heading, and the room under it
    [JsonIgnore] public double Height => Tile.Tall(Shape) + (Tile.Bare(Shape) ? 0 : 50) + 22;
    [JsonIgnore] public long Born = Environment.TickCount64; [JsonIgnore] public bool Shown;
    [JsonIgnore] public Visibility MoreShown => More is null ? Visibility.Collapsed : Visibility.Visible;
    [JsonIgnore] public Visibility HintShown => Hint == "" ? Visibility.Collapsed : Visibility.Visible;
    public Row Ready(Action<Tile>? act = null) { foreach (var t in Tiles) { t.Shape = Shape; t.Do = act ?? t.Do; } return this; }
}

/// One thing on a shelf. The picture exists only while the tile is on screen.
public sealed partial class Tile : INotifyPropertyChanged
{
    public string? Id { get; set; }
    public string? Key { get; set; }
    public string Kind { get; set; } = "";
    public string Title { get; set; } = "";
    public string? Eyebrow { get; set; }
    public string? Meta { get; set; }
    public string? Why { get; set; }
    public string? Blurb { get; set; }
    public string? Poster { get; set; }
    public string? Wide { get; set; }
    public string? Back { get; set; }
    public string? Logo { get; set; }
    public string? Act { get; set; }
    public string? Sub { get; set; }
    public string? Url { get; set; }
    public string? Link { get; set; }
    public string? More { get; set; }
    public string? Hear { get; set; }
    public bool Mine { get; set; }
    public double Progress { get; set; }
    public int Next { get; set; }
    public int Rank { get; set; }
    public string? Full { get; set; }                   // the picture in its own size, for keeping
    public string? Tube { get; set; }
    public string? Stream { get; set; }
    public string? Saga { get; set; }                   // on the first evening: what all parts of one story share

    [JsonIgnore] public Action<Tile>? Do;               // what choosing it does, when that is not "open its page"
    [JsonIgnore] public bool Shown;                     // it has made its entrance
    [JsonIgnore] public string Shape = "tall";
    [JsonIgnore] public string? AddedUid;
    public static double Scale = 1;                     // small, medium or large covers, as chosen in Settings
    static double Sized(string s, double v) => s is "wide" or "video" or "square" or "tall" or "rank" ? Math.Round(v * Scale) : v;
    public static double Broad(string s) => Sized(s, s switch { "wide" or "video" => 288, "chip" => 208, "round" => 124, "shot" => 320, "thumb" => 96, "episode" => 248, "badge" => 84, _ => 156 });
    public static double Tall(string s) => Sized(s, s switch { "wide" or "video" => 162, "square" or "plate" => 156, "chip" => 92, "round" => 124, "shot" => 180, "thumb" => 54, "episode" => 140, "badge" => 84, _ => 234 });
    public static bool Bare(string s) => s is "chip" or "shot" or "thumb" or "sheet" or "plate";
    static double Aside => Math.Round(66 * Scale);      // the room for the number beside a cover
    [JsonIgnore] public double W => Broad(Shape) + (IsRank ? Aside : 0);
    [JsonIgnore] public double RankSize => 210 * Scale;
    [JsonIgnore] public double RankLine => 176 * Scale;
    [JsonIgnore] public Thickness RankSit => new(-4, 0, 0, -14 * Scale);
    [JsonIgnore] public double CoverW => Broad(Shape);
    [JsonIgnore] public double H => Tall(Shape);
    [JsonIgnore] public CornerRadius Corner => new(Shape == "round" ? 62 : Shape == "thumb" ? 6 : Shape == "episode" ? 10 : 8);
    [JsonIgnore] public TextAlignment Align => Shape is "round" ? TextAlignment.Center : TextAlignment.Left;
    [JsonIgnore] public Thickness Under => new(IsRank ? Aside : 0, 0, 0, 0);
    [JsonIgnore] public string Line2 => Sub ?? "";
    [JsonIgnore] public Visibility Lines => Bare(Shape) ? Visibility.Collapsed : Visibility.Visible;
    [JsonIgnore] public bool IsChip => Shape == "chip";
    [JsonIgnore] public bool IsRank => Shape == "rank";
    [JsonIgnore] public bool IsVideo => Shape == "video";
    [JsonIgnore] public bool IsNumber => Shape is "episode" or "round";
    [JsonIgnore] public string Place => Shape == "round" ? string.Concat(Title.Split(' ', StringSplitOptions.RemoveEmptyEntries).Where(w => char.IsLetter(w[0])).Select(w => w[0]).Take(2)) : (IsRank ? Rank : Next).ToString();       // people without a picture show their initials
    // A title without a picture gets a cover drawn from its name, always in the same colour.
    [JsonIgnore] public bool Drawn { get; private set; }
    [JsonIgnore] public bool Loose { get; private set; }     // a wide picture or a logo in a tall frame is shown whole at the top, with the name under it on its own colours
    [JsonIgnore] public Stretch Fit => Loose ? Stretch.Uniform : Stretch.UniformToFill;
    [JsonIgnore] public VerticalAlignment Sit => Loose ? VerticalAlignment.Top : VerticalAlignment.Center;
    [JsonIgnore] public Thickness Inset => Loose && Logotype ? new(14, 20, 14, 0) : new(0);
    [JsonIgnore] public Visibility SignShown => Loose ? Visibility.Collapsed : Visibility.Visible;
    [JsonIgnore] public int DrawnLines => Loose ? Math.Clamp((int)((H - high - 26) / DrawnSize), 1, 5) : 5;
    bool Logotype => Cover is { } c && (c.Contains("logo", StringComparison.OrdinalIgnoreCase) || c.Contains(".svg", StringComparison.OrdinalIgnoreCase));
    double high; Windows.UI.Color? tone;                    // how much of the frame the wide picture takes, and its colour
    void Loosen(bool on) { if (on == Loose) return; Loose = on; foreach (var n in (string[])[nameof(Loose), nameof(Fit), nameof(Sit), nameof(Inset), nameof(SignShown), nameof(DrawnLines), nameof(Worn), nameof(Paint)]) Changed(n); }
    [JsonIgnore] public string Letter => Title.FirstOrDefault(char.IsLetterOrDigit) is var c && c != 0 ? char.ToUpper(c).ToString() : "";
    [JsonIgnore] public double LetterSize => H * 1.05;
    [JsonIgnore] public double DrawnSize => Math.Round((Title.Split(' ').Max(w => w.Length) > 11 ? 21 : Title.Length > 34 ? 23 : 27) * (IsRank || Shape is "tall" or "square" ? Scale : 1));
    [JsonIgnore] public string Sign => Kind switch { "game" => "\uE7FC", "music" => "\uE8D6", "album" => "\uE93C", "book" or "manga" => "\uE82D", "tv" => "\uE7F4", "learning" => "\uE774", _ => "\uE8B2" };
    /// A drawn cover is pale on a light page and deep on a dark one. A logo keeps the dark behind it: most are made in white.
    [JsonIgnore] public ElementTheme Worn => Prefs.Light && !(Loose && Logotype) ? ElementTheme.Light : ElementTheme.Dark;
    [JsonIgnore] public Brush Paint
    {
        get
        {
            var pale = Worn == ElementTheme.Light;
            if (Loose && tone is { } t)
            {
                Windows.UI.Color Dim(double k) => pale ? Windows.UI.Color.FromArgb(255, (byte)(255 - (255 - t.R) * k), (byte)(255 - (255 - t.G) * k), (byte)(255 - (255 - t.B) * k)) : Windows.UI.Color.FromArgb(255, (byte)(t.R * k), (byte)(t.G * k), (byte)(t.B * k));
                return new LinearGradientBrush { StartPoint = new(0.1, 0), EndPoint = new(0.7, 1), GradientStops = { new() { Color = Dim(0.44), Offset = 0 }, new() { Color = Dim(0.15), Offset = 1 } } };
            }
            var n = 0u; foreach (var c in Title) n = n * 31 + c; double hue = n % 360, x = 1 - Math.Abs(hue / 60 % 2 - 1);
            var (r, g, b) = (int)(hue / 60) switch { 0 => (1d, x, 0d), 1 => (x, 1, 0), 2 => (0, 1, x), 3 => (0, x, 1), 4 => (x, 0, 1), _ => (1, 0, x) };
            Windows.UI.Color At(double low, double span) => Windows.UI.Color.FromArgb(255, (byte)(low + r * span), (byte)(low + g * span), (byte)(low + b * span));
            return new LinearGradientBrush { StartPoint = new(0.1, 0), EndPoint = new(0.7, 1), GradientStops = { new() { Color = pale ? At(212, 34) : At(46, 62), Offset = 0 }, new() { Color = pale ? At(188, 42) : At(18, 22), Offset = 1 } } };
        }
    }
    public void Draw() { if (Drawn || Bare(Shape) || Shape is "round" or "episode" or "badge" or "video" or "chip") return; Loosen(false); Drawn = true; Changed(nameof(Drawn)); }
    public void Lay(BitmapImage pic)
    {
        async void Opened(object o, RoutedEventArgs e)
        {
            pic.ImageOpened -= Opened; if (pic.PixelWidth <= pic.PixelHeight * 0.9 || Picture != pic) return;
            high = Logotype ? 20 + (CoverW - 28) * pic.PixelHeight / pic.PixelWidth : CoverW * pic.PixelHeight / pic.PixelWidth; Loosen(true);
            if (!Drawn) { Drawn = true; Changed(nameof(Drawn)); }
            if (pic.UriSource is { IsFile: true } file) { tone = await Art.Tint(file.LocalPath); Changed(nameof(Paint)); }
        }
        if (Shape is "tall" or "rank") pic.ImageOpened += Opened;
        Picture = pic; Loosen(false); if (Drawn) { Drawn = false; Changed(nameof(Drawn)); }
    }
    [JsonIgnore] public bool IsTitle => Do is null && More is null && Link is null && (Key ?? Id) is not null && Kind is ("movie" or "tv" or "anime" or "game" or "manga" or "book" or "music");
    [JsonIgnore] public bool CanAdd => Key is not null && !Mine && !loved && IsTitle;
    bool loved;
    [JsonIgnore] public bool Loved { get => loved; set { loved = value; Changed(nameof(Owned)); } }
    [JsonIgnore] public Visibility Owned => (Mine || loved) && Shape is not ("chip" or "badge") ? Visibility.Visible : Visibility.Collapsed;
    public void Own(bool on) { Mine = on; Changed(nameof(Owned)); }
    /// The same title with fresh facts. Its picture stays, unless it wears another one now.
    public void Take(Tile t)
    {
        if (ReferenceEquals(t, this)) return;
        (Id, Key, Mine, Sub, Progress, Next) = (t.Id, t.Key ?? Key, t.Mine, t.Sub, t.Progress, t.Next); (Eyebrow, Meta, Why, Act) = (t.Eyebrow, t.Meta, t.Why, t.Act); if (!Mine) AddedUid = null;
        foreach (var n in (string[])[nameof(Owned), nameof(Line2), nameof(BarWidth), nameof(BarShown)]) Changed(n);
        var was = Cover; (Poster, Wide, Back) = (t.Poster, t.Wide, t.Back); if (Holder is not null && !Art.Same(was, Cover)) Look.Swap(this);
    }
    [JsonIgnore] public double BarWidth => Math.Max(0, Math.Min(1, Progress)) * (CoverW - 16);
    [JsonIgnore] public Visibility BarShown => Progress > 0 && Shape != "chip" ? Visibility.Visible : Visibility.Collapsed;
    [JsonIgnore] public string? Cover => Shape is "wide" or "chip" or "thumb" or "episode" or "video" ? Wide ?? Back ?? Poster : Poster ?? Wide;

    [JsonIgnore] public object? Holder;                 // the element drawing this tile now
    bool chosen;
    [JsonIgnore] public bool Chosen { set { if (chosen != value) { chosen = value; Changed(nameof(Ring)); } } }
    [JsonIgnore] public Visibility Ring => chosen ? Visibility.Visible : Visibility.Collapsed;
    ImageSource? picture;
    [JsonIgnore] public ImageSource? Picture { get => picture; set { picture = value; Changed(nameof(Picture)); } }
    public event PropertyChangedEventHandler? PropertyChanged;
    void Changed(string n) => PropertyChanged?.Invoke(this, new(n));
}

public sealed class Count { public string Label { get; set; } = ""; public int N { get; set; } public string More { get; set; } = ""; }
public sealed class Choice { public string Value { get; set; } = ""; public string Label { get; set; } = ""; public bool On { get; set; } public string Url { get; set; } = ""; public string Text { get; set; } = ""; }
public sealed class Group { public string Key { get; set; } = ""; public string Title { get; set; } = ""; public string Value { get; set; } = ""; public List<Choice> Options { get; set; } = []; }

public sealed class Section { public List<Tile> Features { get; set; } = []; public List<Count> Counts { get; set; } = []; public List<Row> Rows { get; set; } = []; public bool Building { get; set; } public string? Error { get; set; } }
public sealed class AppState
{
    public string Name { get; set; } = ""; public List<string> Kinds { get; set; } = []; public string Img { get; set; } = ""; public string Version { get; set; } = "";
    public int Count { get; set; } public bool Fresh { get; set; } public bool Busy { get; set; } public bool Building { get; set; } public int Bad { get; set; } public int Todo { get; set; } public int News { get; set; } public bool Cloud { get; set; } public string Home { get; set; } = ""; public string Mended { get; set; } = "";
    public string Bio { get; set; } = ""; public string Pic { get; set; } = ""; public string Banner { get; set; } = "auto"; public LookData Look { get; set; } = new(); public List<HomeRow> Rows { get; set; } = [];
}
/// What was chosen in Settings. The engine keeps it and sees to it that every value is a good one.
public sealed class LookData
{
    public string Theme { get; set; } = "dark"; public string Accent { get; set; } = "#FFB454"; public string Page { get; set; } = "picture"; public string Covers { get; set; } = "medium"; public string Motion { get; set; } = "windows"; public string Links { get; set; } = "app";
    public string Start { get; set; } = "home"; public bool Turn { get; set; } = true; public bool Spoilers { get; set; } public bool Fun { get; set; } = true; public List<string> Rows { get; set; } = []; public List<string> Off { get; set; } = [];
}
public sealed class HomeRow { public string Key { get; set; } = ""; public string Label { get; set; } = ""; public string Kind { get; set; } = ""; }
public sealed class ListData
{
    public string Title { get; set; } = ""; [JsonPropertyName("note")] public string Hint { get; set; } = ""; public string Shape { get; set; } = "tall"; public List<Group> Groups { get; set; } = [];
    public bool Search { get; set; } public List<Tile> Tiles { get; set; } = []; public bool More { get; set; } public string? Error { get; set; }
}
public sealed class SearchData { public string Q { get; set; } = ""; public Tile? Best { get; set; } public List<Row> Rows { get; set; } = []; public bool More { get; set; } public List<string> Missing { get; set; } = []; public string? Error { get; set; } }
public sealed class Spot { public string Key { get; set; } = ""; public string Site { get; set; } = ""; public string Text { get; set; } = ""; public string State { get; set; } = ""; public string? Button { get; set; } public string? Url { get; set; } }
public sealed class TitleData
{
    public string? Id { get; set; } public string? Key { get; set; } public string Kind { get; set; } = ""; public string Title { get; set; } = ""; public string? Meta { get; set; } public string? Why { get; set; }
    public string? Tagline { get; set; } public string? Text { get; set; } public string? Poster { get; set; } public string? Back { get; set; } public string? Wide { get; set; } public string? Logo { get; set; }
    public string? Url { get; set; } public string? Hear { get; set; } public string? Trailer { get; set; } public string? Sub { get; set; } public string? Where { get; set; } public string? WhereLink { get; set; }
    public bool Mine { get; set; } public bool Manual { get; set; } public bool Favorite { get; set; } public double MyRating { get; set; } public string Status { get; set; } = ""; public string Notes { get; set; } = "";
    public string? From { get; set; } public string? Unit { get; set; } public int Done { get; set; } public int Total { get; set; } public int Next { get; set; } public double Progress { get; set; }
    public List<Choice> Statuses { get; set; } = []; public List<Choice> Ratings { get; set; } = []; public List<Choice> Dates { get; set; } = []; public List<Choice> Facts { get; set; } = [];
    public List<Tile> Cast { get; set; } = []; public List<Tile> Shots { get; set; } = []; public List<Row> Rows { get; set; } = []; public List<Spot> Places { get; set; } = [];
    public List<Choice> Scores { get; set; } = []; public List<Choice> Genres { get; set; } = []; public List<Choice> Needs { get; set; } = []; public string? NeedsTitle { get; set; } public string? Themes { get; set; } public string? Story { get; set; } public string? StoryTitle { get; set; } public string? Play { get; set; } public string? Find { get; set; }
    public string CastTitle { get; set; } = "Cast"; public List<Tile> Makers { get; set; } = []; public List<Tile> Badges { get; set; } = []; public List<Tile> Videos { get; set; } = []; public List<Tile> Reviews { get; set; } = []; public List<Tile> Posters { get; set; } = []; public string PostersTitle { get; set; } = "Posters";
    public List<Tile> Songs { get; set; } = []; public string? SongsTitle { get; set; } public List<Tile> Top { get; set; } = []; public string? TopTitle { get; set; } public bool HasEpisodes { get; set; } public bool HasFeats { get; set; }
    /// Part: one of the catalogues was away, so something may be missing.
    public string? Feedback { get; set; } public bool Part { get; set; } public bool Loading { get; set; } public bool Wait { get; set; } public string? Error { get; set; }

    /// Everything about you and this title. The rest of the page is about the title alone.
    public void Own(TitleData t)
    {
        (Id, Mine, Manual, Favorite, MyRating, Status, Notes) = (t.Id, t.Mine, t.Manual, t.Favorite, t.MyRating, t.Status, t.Notes);
        (From, Unit, Done, Total, Sub, Play, Feedback) = (t.From, t.Unit, t.Done, t.Total, t.Sub, t.Play, t.Feedback); (Ratings, Dates, Places) = (t.Ratings, t.Dates, t.Places);
    }
    /// Its cover and its big picture, should you have chosen others.
    public void Wear(TitleData t) { if (t.Poster is not null) Poster = t.Poster; if (t.Back is not null) Back = t.Back; }
    public TitleData Mine_() { var t = new TitleData(); t.Own(this); return t; }
    /// What the engine is about to answer, so the page can show it at the click. The real answer follows and has the last word.
    public void Guess(Ask a)
    {
        var fresh = !Mine; Mine = true; Feedback = null; if (fresh) { Manual = true; Status = a.Op switch { "add" => Kind == "music" ? "saved" : "planned", "step" => "in_progress", _ => "completed" }; }
        if (a.Op == "step") { Done = Math.Max(0, Done + (a.By ?? 1)); if (Total > 0) Done = Math.Min(Done, Total); Status = Total > 0 && Done >= Total ? "completed" : "in_progress"; }
        if (a.Favorite is { } f) Favorite = f; if (a.Status is { } s) Status = s;
        if (a.Rating is { } r) { MyRating = r; if (r > 0 && a.Status is null && Status is "planned" or "unknown" && Kind is not ("game" or "music")) Status = "completed"; }
        var one = Unit == "chapters" ? "Chapter" : "Episode"; Sub = Unit is null || Status is not ("in_progress" or "planned" or "paused") ? null : Total > 0 && Done >= Total ? "Up to date" : Total > 0 ? $"{one} {Done + 1} of {Total}" : $"{one} {Done + 1}";
    }
}
/// What a title could wear, by source, and what it wears now.
public sealed class CoverData
{
    public string? Id { get; set; } public string? Key { get; set; } public string Title { get; set; } = ""; public string Kind { get; set; } = ""; public string? Meta { get; set; } public string? Hint { get; set; } public string? Error { get; set; }
    public string? Poster { get; set; } public string? Back { get; set; } public string? UsualPoster { get; set; } public string? UsualBack { get; set; } public List<Row> Covers { get; set; } = []; public List<Row> Backs { get; set; } = [];
}
/// What you did in a game you have on Steam.
public sealed class FeatsData
{
    public int Done { get; set; } public int Total { get; set; } public int Average { get; set; } public int Hidden { get; set; } public bool Unsure { get; set; } public bool None { get; set; } public string? Note { get; set; } public string? Error { get; set; }
    public List<Choice> Facts { get; set; } = []; public List<Choice> Stats { get; set; } = []; public List<Feat> Feats { get; set; } = [];
}
public sealed class Feat { public string Title { get; set; } = ""; public string Text { get; set; } = ""; public string? Icon { get; set; } public bool Done { get; set; } public string When { get; set; } = ""; public double Share { get; set; } public double Part { get; set; } public string Steps { get; set; } = ""; }
/// The seasons of a series, or the volumes of a manga.
public sealed class EpisodeData { public List<Part> Parts { get; set; } = []; public string Source { get; set; } = ""; public bool Tall { get; set; } public int Rated { get; set; } public string? Error { get; set; } }
public sealed class Part { public string Label { get; set; } = ""; public int N { get; set; } public int Count { get; set; } public string? Poster { get; set; } public string? Year { get; set; } public string? Text { get; set; } public bool Extra { get; set; } public List<Episode> Eps { get; set; } = []; }
public sealed class Episode
{
    public int N { get; set; } public int At { get; set; } public string Title { get; set; } = ""; public string? Text { get; set; } public string? Still { get; set; } public string? Big { get; set; } public string? When { get; set; } public bool Out { get; set; }
    public double Mins { get; set; } public double Score { get; set; } public bool Last { get; set; } public string? By { get; set; } public string? Wrote { get; set; } public string? Url { get; set; } public List<Tile> Guests { get; set; } = [];
}
public sealed class UpdateData
{
    public string State { get; set; } = ""; public string Version { get; set; } = ""; public string Notes { get; set; } = ""; public double Done { get; set; } public double Size { get; set; } public string Problem { get; set; } = "";
    public bool Auto { get; set; } public string Channel { get; set; } = "stable"; public string Now { get; set; } = ""; public bool Fresh { get; set; } public List<string> News { get; set; } = []; public string Stuck { get; set; } = "";
}
public sealed class Figure { public string Label { get; set; } = ""; public double N { get; set; } public double Share { get; set; } [JsonPropertyName("note")] public string Hint { get; set; } = ""; public string Kind { get; set; } = ""; public int Done { get; set; } }
public sealed class ProfileData
{
    public string Name { get; set; } = ""; public string Bio { get; set; } = ""; public string Pic { get; set; } = ""; public string Banner { get; set; } = "auto"; public string Art { get; set; } = ""; public string Line { get; set; } = ""; public List<Figure> Stats { get; set; } = []; public List<Figure> Genres { get; set; } = []; public List<int> Hist { get; set; } = [];
    public double Average { get; set; } public int Rated { get; set; } public int Year { get; set; } public List<Figure> Goals { get; set; } = []; public List<Figure> Courses { get; set; } = []; public double Xp { get; set; }
    public List<Row> Rows { get; set; } = []; public List<Account> Accounts { get; set; } = []; public string Updated { get; set; } = ""; public int Total { get; set; } public string? Error { get; set; }
}
public sealed class Account
{
    public string Key { get; set; } = ""; public string Name { get; set; } = ""; public string Group { get; set; } = ""; public string Gives { get; set; } = ""; public string State { get; set; } = "todo"; public string Line { get; set; } = "";
    public string Problem { get; set; } = ""; public string Mode { get; set; } = ""; public string Ask { get; set; } = ""; public string Value { get; set; } = ""; public bool Secret { get; set; } public int Count { get; set; }
    public bool File { get; set; } public string Accept { get; set; } = ""; public List<Choice> Steps { get; set; } = []; public List<Choice> Options { get; set; } = []; public bool CanSend { get; set; } public bool Sends { get; set; }
    public bool SignIn { get; set; } public int Waiting { get; set; } public string Code { get; set; } = ""; public string CodeUrl { get; set; } = "";
    /// The page where the site gives you your file, and what of it has arrived while the Downloads folder is watched.
    /// Easy: one click is enough, or none. Found: what an app on this PC already knows, so nothing is typed.
    public bool Easy { get; set; } public string Found { get; set; } = ""; public string Fetch { get; set; } = ""; public bool Watching { get; set; } public List<string> Got { get; set; } = []; public List<string> Left { get; set; } = [];
}
/// Online sync: whether it is offered at all, who is signed in, and the PCs that share the library.
public sealed class CloudData
{
    public bool Offered { get; set; } public bool On { get; set; } public string Email { get; set; } = ""; public string Waiting { get; set; } = ""; public bool Busy { get; set; } public string Problem { get; set; } = ""; public int Rev { get; set; }
    public string When { get; set; } = ""; public List<Choice> Pcs { get; set; } = []; public string? Error { get; set; }
}
public sealed class AccountsData { public List<Account> Accounts { get; set; } = []; public string? Error { get; set; } }
/// The Lounge ("fun" in the settings): what can be played with, and what came of it so far.
public sealed class FunData
{
    public List<Choice> Kinds { get; set; } = []; public List<Choice> Moods { get; set; } = []; public List<Choice> Duel { get; set; } = []; public List<Choice> Guess { get; set; } = []; public bool Songs { get; set; }
    public int Best { get; set; } [JsonPropertyName("best_song")] public int BestSong { get; set; } public List<Tile> Winners { get; set; } = []; public List<string> Two { get; set; } = []; public string Scene { get; set; } = ""; public string Record { get; set; } = ""; public string? Error { get; set; }
}
/// Update my sites: what goes by itself, what goes in a file, and what you do by hand.
public sealed class OutboxData
{
    public List<Sender> Sends { get; set; } = []; public bool Trying { get; set; } public List<Parcel> Files { get; set; } = []; public List<Tile> Cards { get; set; } = []; public int Rate { get; set; } public int Watch { get; set; } public string Show { get; set; } = "";
    public string Letterboxd { get; set; } = ""; public string Imdb { get; set; } = ""; public bool HasLetterboxd { get; set; } public bool HasImdb { get; set; } public string? Error { get; set; }
}
public sealed class Sender { public string Key { get; set; } = ""; public string Name { get; set; } = ""; public string State { get; set; } = ""; public string Line { get; set; } = ""; public int Count { get; set; } public List<string> Titles { get; set; } = []; }
public sealed class Parcel { public string Kind { get; set; } = ""; public int Count { get; set; } public bool Made { get; set; } public int Inside { get; set; } public int Extra { get; set; } public string Name { get; set; } = ""; public string Path { get; set; } = ""; public string Url { get; set; } = ""; public List<Tile> Tiles { get; set; } = []; }
/// One draw of the shuffle, or the titles of one game of "This or that".
public sealed class SpinData { public List<Choice> Genres { get; set; } = []; public List<Tile> Tiles { get; set; } = []; public int At { get; set; } public Tile? Pick { get; set; } public int Count { get; set; } public string Shape { get; set; } = "tall"; public string Kind { get; set; } = ""; public string? Empty { get; set; } public string? Error { get; set; } }
public sealed class QuizData { public List<Round> Rounds { get; set; } = []; public string? Empty { get; set; } public string? Error { get; set; } }
public sealed class Round { public string? Picture { get; set; } public string? Hear { get; set; } public List<Tile> Answers { get; set; } = []; public int Right { get; set; } public Tile Tile { get; set; } = new(); }
/// One message: a game given away, an episode, a release day. `Picture` is a file, for the messages Windows shows.
public sealed class Notice
{
    public string Id { get; set; } = ""; public string Kind { get; set; } = ""; public string Medium { get; set; } = ""; public string Title { get; set; } = ""; public string Text { get; set; } = ""; public string? Poster { get; set; } public string? Wide { get; set; }
    public string When { get; set; } = ""; public bool Read { get; set; } public bool Over { get; set; } public string? Picture { get; set; } public bool Hero { get; set; }
}
public sealed class TellKind { public string Key { get; set; } = ""; public string Label { get; set; } = ""; public string About { get; set; } = ""; public bool On { get; set; } }
public sealed class TellData { public bool On { get; set; } public bool Closed { get; set; } public bool Night { get; set; } public int Late { get; set; } public int Early { get; set; } public int Cut { get; set; } public List<TellKind> Kinds { get; set; } = []; }
public sealed class NoticeData { public TellData Tell { get; set; } = new(); public List<Notice> Items { get; set; } = []; public string? Needs { get; set; } public int Unread { get; set; } public bool Looking { get; set; } public string? Error { get; set; } }
/// Where a message leads: a title in the library, one from a catalogue, an address, or a part of the app.
public sealed class NoticeWay { public string? Id { get; set; } public string? Key { get; set; } public string? Url { get; set; } public string? Go { get; set; } public string? Kind { get; set; } public string Title { get; set; } = ""; public string? Poster { get; set; } public string? Wide { get; set; } }
public sealed class NoticeAnswer { public bool Ok { get; set; } public List<Notice> Show { get; set; } = []; public int Unread { get; set; } public NoticeWay? To { get; set; } }
public sealed class UrlAnswer { public string? Url { get; set; } }
public sealed class Answer { public bool Ok { get; set; } public string? Error { get; set; } public string? Id { get; set; } public string? Uid { get; set; } public bool Already { get; set; } public bool Finished { get; set; } public bool Hidden { get; set; } public string? Code { get; set; } public string? Url { get; set; } public string? Path { get; set; } public int Best { get; set; } public bool Record { get; set; } }
/// Everything the app ever asks the engine to do. Only the fields that are set are sent.
public sealed class Ask
{
    public string? Op { get; set; } public string? Id { get; set; } public string? Key { get; set; } public string? Uid { get; set; } public int? By { get; set; } public string? Status { get; set; } public double? Rating { get; set; }
    public bool? Favorite { get; set; } public string? Notes { get; set; } public string? Service { get; set; } public string? Value { get; set; } public string? Path { get; set; } public bool? On { get; set; }
    public string? Name { get; set; } public List<string>? Kinds { get; set; } public List<string>? Keys { get; set; } public bool? Welcomed { get; set; } public string? Kind { get; set; } public int? N { get; set; }
    public string? Bio { get; set; } public string? Pic { get; set; } public string? Banner { get; set; } public string? Theme { get; set; } public string? Accent { get; set; } public string? Page { get; set; } public string? Covers { get; set; } public string? Motion { get; set; }
    public string? Links { get; set; } public string? Start { get; set; } public bool? Turn { get; set; } public bool? Spoilers { get; set; } public List<string>? Rows { get; set; } public List<string>? Off { get; set; } public bool? Fun { get; set; } public string? Game { get; set; }
}

[JsonSourceGenerationOptions(PropertyNamingPolicy = JsonKnownNamingPolicy.CamelCase, DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull)]
[JsonSerializable(typeof(Section)), JsonSerializable(typeof(AppState)), JsonSerializable(typeof(ListData)), JsonSerializable(typeof(SearchData)), JsonSerializable(typeof(TitleData)), JsonSerializable(typeof(ProfileData)),
 JsonSerializable(typeof(AccountsData)), JsonSerializable(typeof(CloudData)), JsonSerializable(typeof(UrlAnswer)), JsonSerializable(typeof(NoticeData)), JsonSerializable(typeof(NoticeAnswer)), JsonSerializable(typeof(EpisodeData)), JsonSerializable(typeof(FeatsData)), JsonSerializable(typeof(UpdateData)), JsonSerializable(typeof(CoverData)), JsonSerializable(typeof(FunData)), JsonSerializable(typeof(SpinData)), JsonSerializable(typeof(QuizData)), JsonSerializable(typeof(OutboxData)), JsonSerializable(typeof(Row)), JsonSerializable(typeof(Answer)), JsonSerializable(typeof(Ask))]
public sealed partial class Wire : JsonSerializerContext { }
