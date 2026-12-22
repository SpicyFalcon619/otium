using System.ComponentModel;
using System.Text.Json.Serialization;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Media;

namespace Otium;

public sealed partial class Row
{
    public string Title { get; set; } = "";
    [JsonPropertyName("note")] public string Hint { get; set; } = "";
    public string Shape { get; set; } = "tall";
    public string? More { get; set; }
    public bool Near { get; set; }                      // the same story: its series, its add-ons
    public List<Tile> Tiles { get; set; } = [];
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

    [JsonIgnore] public Action<Tile>? Do;               // what choosing it does, when that is not "open its page"
    [JsonIgnore] public bool Shown;                     // it has made its entrance
    [JsonIgnore] public string Shape = "tall";
    [JsonIgnore] public string? AddedUid;
    public static double Broad(string s) => s switch { "wide" or "video" => 288, "chip" => 208, "round" => 124, "shot" => 320, "thumb" => 96, "episode" => 248, "badge" => 84, _ => 156 };
    public static double Tall(string s) => s switch { "wide" or "video" => 162, "square" => 156, "chip" => 92, "round" => 124, "shot" => 180, "thumb" => 54, "episode" => 140, "badge" => 84, _ => 234 };
    public static bool Bare(string s) => s is "chip" or "shot" or "thumb" or "sheet";
    [JsonIgnore] public double W => Broad(Shape) + (IsRank ? 66 : 0);
    [JsonIgnore] public double CoverW => Broad(Shape);
    [JsonIgnore] public double H => Tall(Shape);
    [JsonIgnore] public CornerRadius Corner => new(Shape == "round" ? 62 : Shape == "thumb" ? 6 : Shape == "episode" ? 10 : 8);
    [JsonIgnore] public TextAlignment Align => Shape is "round" ? TextAlignment.Center : TextAlignment.Left;
    [JsonIgnore] public Thickness Under => new(IsRank ? 66 : 0, 0, 0, 0);
    [JsonIgnore] public string Line2 => Sub ?? "";
    [JsonIgnore] public Visibility Lines => Bare(Shape) ? Visibility.Collapsed : Visibility.Visible;
    [JsonIgnore] public bool IsChip => Shape == "chip";
    [JsonIgnore] public bool IsRank => Shape == "rank";
    [JsonIgnore] public bool IsVideo => Shape == "video";
    [JsonIgnore] public bool IsNumber => Shape is "episode" or "round";
    [JsonIgnore] public string Place => Shape == "round" ? string.Concat(Title.Split(' ', StringSplitOptions.RemoveEmptyEntries).Where(w => char.IsLetter(w[0])).Select(w => w[0]).Take(2)) : (IsRank ? Rank : Next).ToString();       // people without a picture show their initials
    [JsonIgnore] public Visibility Name => Bare(Shape) || Shape is "round" or "episode" or "badge" or "video" ? Visibility.Collapsed : Visibility.Visible;
    [JsonIgnore] public bool IsTitle => Do is null && More is null && Link is null && (Key ?? Id) is not null && Kind is ("movie" or "tv" or "anime" or "game" or "manga" or "book" or "music");
    [JsonIgnore] public bool CanAdd => Key is not null && !Mine && !loved && IsTitle;
    bool loved;
    [JsonIgnore] public bool Loved { get => loved; set { loved = value; Changed(nameof(Owned)); } }
    [JsonIgnore] public Visibility Owned => (Mine || loved) && Shape is not ("chip" or "badge") ? Visibility.Visible : Visibility.Collapsed;
    public void Own(bool on) { Mine = on; Changed(nameof(Owned)); }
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
    public int Count { get; set; } public bool Fresh { get; set; } public bool Busy { get; set; } public bool Building { get; set; } public int Bad { get; set; }
}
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
    public List<Choice> Scores { get; set; } = []; public List<Choice> Genres { get; set; } = []; public List<Choice> Needs { get; set; } = []; public string? NeedsTitle { get; set; } public string? Themes { get; set; } public string? Story { get; set; } public string? Play { get; set; }
    public string CastTitle { get; set; } = "Cast"; public List<Tile> Makers { get; set; } = []; public List<Tile> Badges { get; set; } = []; public List<Tile> Videos { get; set; } = []; public List<Tile> Reviews { get; set; } = []; public List<Tile> Posters { get; set; } = []; public string PostersTitle { get; set; } = "Posters";
    public List<Tile> Songs { get; set; } = []; public string? SongsTitle { get; set; } public List<Tile> Top { get; set; } = []; public string? TopTitle { get; set; } public bool HasEpisodes { get; set; }
    public string? Feedback { get; set; } public bool Loading { get; set; } public bool Wait { get; set; } public string? Error { get; set; }
}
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
    public bool Auto { get; set; } public string Channel { get; set; } = "stable"; public string Now { get; set; } = ""; public bool Fresh { get; set; } public List<string> News { get; set; } = [];
}
public sealed class Figure { public string Label { get; set; } = ""; public double N { get; set; } public double Share { get; set; } [JsonPropertyName("note")] public string Hint { get; set; } = ""; public string Kind { get; set; } = ""; public int Done { get; set; } }
public sealed class ProfileData
{
    public string Name { get; set; } = ""; public string Line { get; set; } = ""; public List<Figure> Stats { get; set; } = []; public List<Figure> Genres { get; set; } = []; public List<int> Hist { get; set; } = [];
    public double Average { get; set; } public int Rated { get; set; } public int Year { get; set; } public List<Figure> Goals { get; set; } = []; public List<Figure> Courses { get; set; } = []; public double Xp { get; set; }
    public List<Row> Rows { get; set; } = []; public List<Account> Accounts { get; set; } = []; public string Updated { get; set; } = ""; public int Total { get; set; } public string? Error { get; set; }
}
public sealed class Account
{
    public string Key { get; set; } = ""; public string Name { get; set; } = ""; public string Group { get; set; } = ""; public string Gives { get; set; } = ""; public string State { get; set; } = "todo"; public string Line { get; set; } = "";
    public string Problem { get; set; } = ""; public string Mode { get; set; } = ""; public string Ask { get; set; } = ""; public string Value { get; set; } = ""; public bool Secret { get; set; } public int Count { get; set; }
    public bool File { get; set; } public string Accept { get; set; } = ""; public List<Choice> Steps { get; set; } = []; public List<Choice> Options { get; set; } = []; public bool CanSend { get; set; } public bool Sends { get; set; }
    public bool SignIn { get; set; } public int Waiting { get; set; } public string Code { get; set; } = ""; public string CodeUrl { get; set; } = "";
}
public sealed class AccountsData { public List<Account> Accounts { get; set; } = []; public string? Error { get; set; } }
public sealed class UrlAnswer { public string? Url { get; set; } }
public sealed class Answer { public bool Ok { get; set; } public string? Error { get; set; } public string? Id { get; set; } public string? Uid { get; set; } public bool Already { get; set; } public bool Finished { get; set; } public bool Hidden { get; set; } public string? Code { get; set; } public string? Url { get; set; } }
/// Everything the app ever asks the engine to do. Only the fields that are set are sent.
public sealed class Ask
{
    public string? Op { get; set; } public string? Id { get; set; } public string? Key { get; set; } public string? Uid { get; set; } public int? By { get; set; } public string? Status { get; set; } public double? Rating { get; set; }
    public bool? Favorite { get; set; } public string? Notes { get; set; } public string? Service { get; set; } public string? Value { get; set; } public string? Path { get; set; } public bool? On { get; set; }
    public string? Name { get; set; } public List<string>? Kinds { get; set; } public List<string>? Keys { get; set; } public bool? Welcomed { get; set; } public string? Kind { get; set; } public int? N { get; set; }
}

[JsonSourceGenerationOptions(PropertyNamingPolicy = JsonKnownNamingPolicy.CamelCase, DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull)]
[JsonSerializable(typeof(Section)), JsonSerializable(typeof(AppState)), JsonSerializable(typeof(ListData)), JsonSerializable(typeof(SearchData)), JsonSerializable(typeof(TitleData)), JsonSerializable(typeof(ProfileData)),
 JsonSerializable(typeof(AccountsData)), JsonSerializable(typeof(UrlAnswer)), JsonSerializable(typeof(EpisodeData)), JsonSerializable(typeof(UpdateData)), JsonSerializable(typeof(Row)), JsonSerializable(typeof(Answer)), JsonSerializable(typeof(Ask))]
public sealed partial class Wire : JsonSerializerContext { }
